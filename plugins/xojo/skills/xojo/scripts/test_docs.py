#!/usr/bin/env python3
"""Tests for docs.py (stdlib only, Python 3.9+).

What they pin:

- prune_stale deletes only pages an earlier build recorded and the current
  one no longer produces: current pages and files build never wrote
  survive, and subdirectories emptied by the pruning are removed
- prune_stale never unlinks a directory that merely ends in .md, and
  compares membership casefolded, so a case-only docname change never
  deletes the live page on a case-insensitive filesystem
- run_build prunes only from a complete build: a stale page goes when
  every inventory page was converted, and survives when sources are
  missing or the inventory yields no pages at all (the mass-deletion
  gates)
- a repeat run_build is a no-op until the mirror changes, an output file
  goes missing, or --force is given
- an incomplete or interrupted build is never current, even when the
  mirror returns to the state of the last complete build, and it keeps
  the record of earlier pages so a later build can prune them
- enumerations and their values reach members.tsv from every layout the
  documentation uses, with their numbers and deprecations, and each path
  lands on an anchor
- constants, delegates, and members under linked headings reach
  members.tsv with the right name, kind, and flags
- every overload has a row, a broken signature comes from the summary
  table, and the correction files rename and re-sign rows and say so
- names that only the list of deprecations has are indexed from it
- a damaged archive raises ArchiveError, and a sync never touches the
  download folder of another one that is still running
- the sample projects are replaced only by a complete, safe archive: an
  unreachable host, an interrupted download, or a hostile archive keeps
  the earlier copy, and an unchanged archive is not downloaded again
- a failure of the samples never changes the result of sync
- the numeric argument validators reject nan, inf, and finite values
  large enough to overflow settimeout exactly like inf, while keeping
  their zero semantics apart (pos_float rejects 0, nonneg_float takes it)

Run:  python3 test_docs.py
"""
import argparse
import contextlib
import http.server
import io
import os
import pathlib
import shutil
import tarfile
import tempfile
import threading
import unittest
import zipfile
import zlib
from unittest import mock

import archive
import convert
import docs
from helptext import nonneg_float


class PruneStaleTests(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)

    def seed(self, relative):
        path = self.dir / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
        return path

    def test_stale_pages_go_and_everything_else_survives(self):
        page = self.seed("api/listbox.md")
        stale = self.seed("api/deprecated/window.md")
        top = self.seed("404.md")
        mine = self.seed("api/mine.md")
        junk = self.seed("api/.DS_Store")

        pruned = docs.prune_stale(
            self.dir,
            {"api/listbox.md", "api/deprecated/window.md", "404.md", "api/gone.md"},
            {"api/listbox.md"},
        )

        self.assertEqual(pruned, 2)
        self.assertFalse(stale.exists())
        self.assertFalse(top.exists())
        for path in (page, mine, junk):
            self.assertTrue(path.exists())

    def test_emptied_directories_are_removed(self):
        self.seed("api/current.md")
        self.seed("api/deprecated/old/window.md")

        pruned = docs.prune_stale(
            self.dir, {"api/deprecated/old/window.md"}, {"api/current.md"}
        )

        self.assertEqual(pruned, 1)
        # deprecated/ held nothing but the emptied old/, so both go.
        self.assertFalse((self.dir / "api/deprecated").exists())
        self.assertTrue((self.dir / "api").is_dir())

    def test_directory_named_like_a_page_is_not_unlinked(self):
        # A hostile docname like "api/foo.md/bar" makes a directory named
        # foo.md; unlinking it would raise.
        inside = self.seed("api/foo.md/keep.txt")

        self.assertEqual(docs.prune_stale(self.dir, {"api/foo.md"}, set()), 0)
        self.assertTrue(inside.exists())

    def test_membership_is_compared_casefolded(self):
        # On APFS an upstream case change leaves the file at its old case;
        # an exact comparison would delete the just-written page. On a
        # case-sensitive filesystem the file is merely retained as stale.
        on_disk = self.seed("api/Listbox.md")

        pruned = docs.prune_stale(self.dir, {"api/Listbox.md"}, {"api/listbox.md"})

        self.assertEqual(pruned, 0)
        self.assertTrue(on_disk.exists())


class RunBuildFixture(unittest.TestCase):
    """A small mirror to run run_build on.

    It has a real objects.inv (four header lines, then zlib-compressed
    std:doc records, the shape parse_inventory_labels reads) and the
    matching _sources/*.rst.txt files.
    """

    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.source = self.dir / "mirror"
        self.dest = self.dir / "references"
        (self.source / "_sources").mkdir(parents=True)
        # The repo's own data files must not leak rows into the fixture.
        for name in ("OVERRIDES", "CORRECTIONS", "SIGNATURES", "ADDITIONS"):
            patcher = mock.patch.object(docs, name, self.dir / f"no-{name}.tsv")
            patcher.start()
            self.addCleanup(patcher.stop)

    def write_inventory(self, docnames):
        header = (
            b"# Sphinx inventory version 2\n"
            b"# Project: Test\n"
            b"# Version: 1\n"
            b"# The remainder of this file is compressed using zlib.\n"
        )
        records = "".join(
            f"{name} std:doc -1 {name}.html -\n" for name in docnames
        )
        (self.source / "objects.inv").write_bytes(
            header + zlib.compress(records.encode("utf-8"))
        )

    def write_source(self, docname, text=None):
        path = self.source / "_sources" / f"{docname}.rst.txt"
        path.parent.mkdir(parents=True, exist_ok=True)
        title = docname.rsplit("/", 1)[-1]
        path.write_text(
            text or f"{title}\n{'=' * len(title)}\n\nA page.\n", encoding="utf-8"
        )

    def build(self, force=False):
        args = argparse.Namespace(
            source=str(self.source), dest=str(self.dest), include_all=False, force=force
        )
        self.out = io.StringIO()
        with contextlib.redirect_stdout(self.out), \
                contextlib.redirect_stderr(self.out):
            return docs.run_build(args)


class RunBuildPruneGateTests(RunBuildFixture):
    """The mass-deletion gates, end to end through run_build.

    Each test pre-seeds dest with a stale page an earlier build recorded
    and the inventory no longer lists.
    """

    DOCNAMES = ("api/listbox", "api/window")

    def seed_stale(self, relative="api/old.md"):
        path = self.dest / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("stale\n", encoding="utf-8")
        files = set(docs.read_build_state(self.dest).get("files", ()))
        docs.write_build_state(self.dest, files | {relative})
        return path

    def assert_not_current(self):
        self.assertEqual(docs.read_build_state(self.dest)["inputs"], "")

    def test_complete_build_prunes_the_stale_page(self):
        self.write_inventory(self.DOCNAMES)
        for docname in self.DOCNAMES:
            self.write_source(docname)
        stale = self.seed_stale()

        self.assertEqual(self.build(), 0)

        self.assertFalse(stale.exists())
        for docname in self.DOCNAMES:
            self.assertTrue((self.dest / f"{docname}.md").is_file())

    def test_missing_source_disables_pruning(self):
        self.write_inventory(self.DOCNAMES)
        self.write_source("api/listbox")  # api/window is absent
        stale = self.seed_stale()

        self.assertEqual(self.build(), 0)

        self.assertTrue(stale.exists())
        self.assertTrue((self.dest / "api/listbox.md").is_file())
        self.assert_not_current()

        # The record of the stale page outlives the incomplete build.
        self.write_source("api/window")
        self.assertEqual(self.build(), 0)
        self.assertFalse(stale.exists())

    def test_hollow_inventory_disables_pruning(self):
        # Valid zlib, zero parseable pages: absent stays empty too, so only
        # the not-pages gate stands between this and deleting everything.
        self.write_inventory(())
        stale = self.seed_stale()
        other = self.seed_stale("api/listbox.md")

        self.assertEqual(self.build(), 0)

        self.assertTrue(stale.exists())
        self.assertTrue(other.exists())
        # An incomplete build is not recorded, so the next run is not a no-op.
        self.assert_not_current()

    def test_repeat_build_is_a_no_op_until_the_mirror_changes(self):
        self.write_inventory(self.DOCNAMES)
        for docname in self.DOCNAMES:
            self.write_source(docname)

        self.assertEqual(self.build(), 0)
        self.assertIn("Done.", self.out.getvalue())
        self.assertTrue((self.dest / docs.BUILD_STATE_NAME).is_file())

        self.assertEqual(self.build(), 0)
        self.assertIn("nothing to do", self.out.getvalue())

        self.assertEqual(self.build(force=True), 0)
        self.assertIn("Done.", self.out.getvalue())

        # A page the next sync rewrites changes the digest.
        page = self.source / "_sources" / "api" / "listbox.rst.txt"
        page.write_text(page.read_text(encoding="utf-8") + "More.\n", encoding="utf-8")
        self.assertEqual(self.build(), 0)
        self.assertIn("Done.", self.out.getvalue())

    def build_complete(self):
        self.write_inventory(self.DOCNAMES)
        for docname in self.DOCNAMES:
            self.write_source(docname)
        self.assertEqual(self.build(), 0)

    def test_a_tampered_state_file_cannot_delete_outside_dest(self):
        self.build_complete()
        outside = self.dir / "outside.md"
        outside.write_text("mine\n", encoding="utf-8")
        other = self.dest / "notes.txt"
        other.write_text("mine\n", encoding="utf-8")
        docs.write_build_state(
            self.dest, {"../outside.md", "api/../../outside.md", str(outside), "notes.txt"}
        )

        self.assertEqual(self.build(), 0)

        self.assertTrue(outside.exists())
        self.assertTrue(other.exists())

    def test_a_malformed_state_file_is_ignored(self):
        for text in ("[]", "null", '{"files": 3}', '{"files": [1, null]}', "{"):
            with self.subTest(text):
                self.build_complete()
                (self.dest / docs.BUILD_STATE_NAME).write_text(text, encoding="utf-8")
                self.assertEqual(self.build(), 0)
                self.assertIn("Done.", self.out.getvalue())

    def test_output_from_before_the_page_list_is_pruned_only_in_the_default_folder(self):
        for default, survives in ((self.dest, False), (self.dir / "elsewhere", True)):
            with self.subTest(survives=survives):
                self.build_complete()
                (self.dest / docs.BUILD_STATE_NAME).unlink()
                old = self.dest / "api/old.md"
                old.write_text("old\n", encoding="utf-8")
                with mock.patch.object(docs, "DEFAULT_REFERENCES", default):
                    self.assertEqual(self.build(), 0)
                self.assertEqual(old.exists(), survives)

    def test_a_page_cut_off_mid_character_is_rewritten(self):
        self.build_complete()
        page = self.dest / "api/listbox.md"
        good = page.read_bytes()
        page.write_bytes(good + b"\xc2")
        self.assertEqual(self.build(force=True), 0)
        self.assertEqual(page.read_bytes(), good)

    def test_missing_output_is_rebuilt(self):
        self.build_complete()
        for name in ("classes.tsv", "members.tsv", "api/listbox.md"):
            with self.subTest(name):
                (self.dest / name).unlink()
                self.assertEqual(self.build(), 0)
                self.assertTrue((self.dest / name).is_file())

    def test_a_restored_mirror_is_rebuilt_after_an_incomplete_build(self):
        self.build_complete()
        index = (self.dest / "classes.tsv").read_text(encoding="utf-8")
        page = self.source / "_sources/api/window.rst.txt"
        aside = self.dir / "window.rst.txt"
        page.rename(aside)
        self.assertEqual(self.build(), 0)
        self.assertNotEqual((self.dest / "classes.tsv").read_text(encoding="utf-8"), index)

        aside.rename(page)  # keeps the mtime, so the digest matches again
        self.assertEqual(self.build(), 0)

        self.assertEqual((self.dest / "classes.tsv").read_text(encoding="utf-8"), index)

    def test_an_interrupted_build_is_not_current(self):
        self.build_complete()
        with mock.patch.object(docs, "tsv", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.build(force=True)
        self.assert_not_current()

        self.assertEqual(self.build(), 0)
        self.assertIn("Done.", self.out.getvalue())


ENUMERATIONS = """\
Crypto
======

:doc:`Enumerations</getting_started/enumerations>`
--------------------------------------------------

.. _crypto.rsasignmodes:

.. rst-class:: forsearch

Crypto.RSASignModes

RSASignModes
************

  The sign modes.

  .. csv-table::
    :header: "Enum", "Signing Scheme"

    "PKCS1v15_SHA256", "PKCS"
    "None (Default)", "Nothing"

The following RSASignModes are **deprecated** and thus should not be used:

  .. csv-table::
    :header: "Enum", "Description"

    "SHA2_256", "SHA256"

.. _crypto.warnings:

Crypto.Warnings

Warnings
********

  .. csv-table::
    :header: "Integer Value", "Enum", "Description"

    "1", "Old", "%Name is deprecated."

.. _crypto.linestyles

Crypto.LineStyles

LineStyles
**********

  .. csv-table::
    :header: "Name"

    Solid = 0

.. _crypto.directions:

Crypto.Directions

Directions
**********

  .. csv-table::
  :header: "Enum"

  "East"

.. _crypto.landscape:

Crypto.Landscape

**Landscape** As Boolean

  A property with no heading above it.

Notes
-----

.. csv-table::
  :header: "Name"

  "NotAValue"
"""

HEADLESS = """\
Report
======

Enumerations
------------

.. _report.alignment:

Alignment

.. csv-table::
   :header: "Enum", "Value"

   "Left", "0"
"""


CLASS = """\
Class

=======
Gadget
=======

:doc:`Shared Properties</getting_started/properties>`
-----------------------------------------------------

.. csv-table::
   :header: "Name", "Type", "Read-Only"

   :ref:`Count<gadget.count>`, Integer, ✓

:doc:`Properties</getting_started/properties>`
----------------------------------------------

.. csv-table::
   :header: "Name", "Type", "Read-Only"

   :ref:`Back<gadget.Back>`, Double, ✓
   :ref:`Legend<gadget.back>`, String,
   :ref:`TagAt<gadget.tagat>`, String,
   :ref:`Reset<gadget.reset>`, String, ✓

Methods
-------

.. csv-table::
   :header: "Name", "Parameters", "Returns"

   :ref:`Reset<gadget.reset_method>`, "", ""

:doc:`Constants</getting_started/constants>`
--------------------------------------------

.. csv-table::
   :header: "Value", "Class Constant"

   "7", "MaxSize"

.. csv-table::
   :header: "Value", "Class Constant"

   "1", "MinSize"

Property descriptions
---------------------

.. _gadget.count:

Gadget.Count

.. rst-class:: forsearch

For iOS:

**Count** As Integer

  How many.

  .. csv-table::
     :header: "Class Constant", "Description"

     "NoLimit", "No limit."
     "MinSize", "The smallest."
     ":doc:`Other</api/other>`.Elsewhere", "Not a constant of this class."

.. _gadget.legend:

Gadget.Legend

**Title** As String

.. _gadget.back:

Gadget.Border

**Back** As Double

.. _gadget.tagat:

Widget.Tag

**Tag** As String

.. _gadget.reset:

Gadget.Reset

**Reset** As String

.. _gadget.unlabelled:

**Unlabelled** As String

Delegate descriptions
---------------------

.. _gadget.callback:

Gadget.Callback

**Callback**\\(value As Variant)

Notes
-----

.. csv-table::
   :header: "Constants"

   "GADGET_BLOB"
"""


class EnumerationTests(RunBuildFixture):
    def rows(self, sources=None):
        sources = sources or {"api/crypto": ENUMERATIONS, "api/deprecated/report": HEADLESS}
        self.write_inventory(sources)
        for docname, text in sources.items():
            self.write_source(docname, text)
        self.assertEqual(self.build(), 0)
        lines = (self.dest / "members.tsv").read_text(encoding="utf-8").splitlines()
        return {row[0]: row[1:] for row in (line.split("\t") for line in lines[1:])}

    def test_enumerations_and_values_are_indexed(self):
        rows = self.rows()
        found = {name: (row[0], row[1], row[2]) for name, row in rows.items()}
        self.assertEqual(found, {
            "Crypto.RSASignModes": ("enumeration", "", ""),
            "Crypto.RSASignModes.PKCS1v15_SHA256": ("enum value", "", ""),
            "Crypto.RSASignModes.None": ("enum value", "", ""),
            "Crypto.RSASignModes.SHA2_256": ("enum value", "", "deprecated"),
            "Crypto.Warnings": ("enumeration", "", ""),
            "Crypto.Warnings.Old": ("enum value", "= 1", ""),
            "Crypto.LineStyles": ("enumeration", "", ""),
            "Crypto.LineStyles.Solid": ("enum value", "= 0", ""),
            "Crypto.Directions": ("enumeration", "", ""),
            "Crypto.Directions.East": ("enum value", "", ""),
            "Crypto.Landscape": ("property", "As Boolean", ""),
            "Report.Alignment": ("enumeration", "", "deprecated"),
            "Report.Alignment.Left": ("enum value", "= 0", "deprecated"),
        })

    def test_members_constants_and_delegates_are_indexed(self):
        found = {name: tuple(row[:3]) for name, row in self.rows({"api/gadget": CLASS}).items()}
        self.assertEqual(found, {
            "Gadget.Count": ("property", "As Integer", "shared,read-only"),
            "Gadget.Legend": ("property", "As String", ""),
            "Gadget.Back": ("property", "As Double", "read-only"),
            "Gadget.Reset": ("property", "As String", "read-only"),
            "Gadget.TagAt": ("property", "As String", ""),
            "Gadget.MinSize": ("constant", "= 1", ""),
            "Gadget.Unlabelled": ("property", "As String", ""),
            "Gadget.Callback": ("delegate", "(value As Variant)", ""),
            "Gadget.MaxSize": ("constant", "= 7", ""),
            "Gadget.NoLimit": ("constant", "", ""),
            "Gadget.GADGET_BLOB": ("constant", "", ""),
        })

    def test_every_path_lands_on_an_anchor(self):
        sources = {"api/crypto": ENUMERATIONS, "api/deprecated/report": HEADLESS, "api/gadget": CLASS}
        for name, row in self.rows(sources).items():
            with self.subTest(name):
                file, _, anchor = row[-1].partition("#")
                page = (self.dest / file).read_text(encoding="utf-8")
                self.assertEqual(page.count(f'<a id="{anchor}"></a>'), 1)


OVERLOADS = """\
Class

=====
Store
=====

Methods
-------

.. csv-table::
   :header: "Name", "Parameters", "Returns"

   :ref:`Value<store.value>`, "key As String", "Variant"
   "", "key As String, Assigns value As Variant", ""
   :ref:`Find<store.find>`, "", "Integer"

Method descriptions
-------------------

.. _store.value:

Store.Value

**Value**  value As Variant

.. _store.find:

Store.Find

**Find** As `Integer`

**Find**\\(start As :Doc:`Integer</api/integer>`) As ref:`Integer<integer>`

  Finds it.

.. _store.wrong:

Store.Wrong

**Wrong**\\(x As Integer)
"""

DEPRECATIONS = """\
============
Deprecations
============

2019 release 2
**************

.. csv-table::
   :header: "Item", "Status"

   "Store.Find","Deprecated"
   "Store.Lost","Deprecated"
   "Store.Gone (use Find)","Removed"
   "macOS 10.9","Deprecated"
"""


class RowTests(RunBuildFixture):
    def test_overloads_corrections_and_listed_deprecations(self):
        names = self.dir / "names.tsv"
        names.write_text("documented\tactual\tnote\nStore.Wrong\tStore.Right\t\n", encoding="utf-8")
        signatures = self.dir / "signatures.tsv"
        signatures.write_text(
            "name\tdocumented\tactual\nStore.Wrong\t(x As Integer)\t(x As Integer) As String\n", encoding="utf-8"
        )
        sources = {
            "api/store": OVERLOADS,
            "resources/deprecations": DEPRECATIONS,
            "topics/build_automation/ide_scripting/commands": OVERLOADS.replace("Store.", "").replace("store.", "ide."),
        }
        self.write_inventory(sources)
        for docname, text in sources.items():
            self.write_source(docname, text)
        with mock.patch.object(docs, "CORRECTIONS", names), mock.patch.object(docs, "SIGNATURES", signatures):
            self.assertEqual(self.build(), 0)
        lines = (self.dest / "members.tsv").read_text(encoding="utf-8").splitlines()[1:]
        rows = [line.split("\t") for line in lines]
        found = [(r[0], r[1], r[2], r[3], r[4]) for r in rows if r[0].startswith("Store")]
        self.assertEqual(found, [
            ("Store.Value", "method", "(key As String) As Variant", "", ""),
            ("Store.Value", "method", "(key As String, Assigns value As Variant)", "", ""),
            ("Store.Find", "method", "As Integer", "", ""),
            ("Store.Find", "method", "(start As Integer) As Integer", "", ""),
            ("Store.Right", "method", "(x As Integer) As String", "", ""),
            ("Store.Lost", "", "", "deprecated", "2019r2"),
            ("Store.Gone", "", "", "removed", "2019r2"),
        ])
        note = next(r[6] for r in rows if r[0] == "Store.Right")
        self.assertIn("(x As Integer)", note)
        self.assertIn("The documentation calls this Store.Wrong.", note)
        self.assertEqual({r[1] for r in rows if r[0] == "Find"}, {"ide script method"})


class DeprecationTests(unittest.TestCase):
    def test_singular_and_plural_notices(self):
        for subject in ("This item was", "These items were"):
            with self.subTest(subject):
                text = (subject + " deprecated in version 2026r4. Please use "
                        ":ref:`WebMenuItem.AddMenu<webmenuitem.addmenu>` as a replacement.")
                self.assertTrue(convert.DEPRECATION.search(text))
                self.assertEqual(convert.deprecation(text), ("2026r4", "WebMenuItem.AddMenu"))


class ArchiveDownloadTests(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)

    def test_a_damaged_archive_is_an_archive_error(self):
        good = self.dir / "good.tgz"
        with tarfile.open(good, "w:gz") as tar:
            member = tarfile.TarInfo("_sources/api/listbox.rst.txt")
            member.size = 200_000
            tar.addfile(member, io.BytesIO(os.urandom(member.size)))
        data = good.read_bytes()
        for name, content in (("cut", data[: len(data) // 2]), ("page", b"<html>error</html>"), ("empty", b"")):
            with self.subTest(name):
                path = self.dir / name
                path.write_bytes(content)
                with self.assertRaises(archive.ArchiveError):
                    archive.extract(path, self.dir / "staged", "https://example.com")

    def test_sync_leaves_another_running_download_alone(self):
        root = self.dir / "mirror"
        root.mkdir()
        running = self.dir / "mirror.1.download"
        dead = [self.dir / "mirror.2.download", self.dir / "mirror.download"]
        for folder in (running, *dead):
            folder.mkdir()
        for folder in dead:
            os.utime(folder, (1, 1))
        used = []

        def fake_download(session, url, dest, **kw):
            used.append(dest.parent)
            self.assertTrue(dest.parent.is_dir())
            return None

        args = argparse.Namespace(force_archive=False, archive_release=None, timeout=1.0)
        with mock.patch.object(archive, "find_newest", return_value=archive.Release(2026, 4)), \
                mock.patch.object(archive, "download", side_effect=fake_download), \
                contextlib.redirect_stdout(io.StringIO()):
            docs.import_archive(mock.Mock(), root, docs.Manifest(root / docs.MANIFEST_NAME), args)
        self.assertTrue(running.is_dir())
        self.assertNotIn(running, used)
        for folder in (*dead, *used):
            self.assertFalse(folder.exists(), folder)


class SampleServer(http.server.BaseHTTPRequestHandler):
    """Serves one archive. `mode` picks how a download goes wrong."""

    body, etag, mode, requests = b"", '"one"', "", []

    def do_GET(self):
        self.requests.append(self.headers.get("If-None-Match"))
        if self.headers.get("If-None-Match") == self.etag:
            self.send_response(304)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("ETag", self.etag)
        half = self.body[: len(self.body) // 2]
        if self.mode == "chunked":  # as GitHub sends it
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            self.wfile.write(b"%x\r\n%s\r\n" % (len(half), half))
        else:
            self.send_header("Content-Length", str(len(self.body)))
            self.end_headers()
            self.wfile.write(half if self.mode == "length" else self.body)

    def log_message(self, *args):
        pass


class SampleProjectTests(unittest.TestCase):
    TOP = "XojoProjectFormatReference-main/"

    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.root = self.dir / "assets" / "samples"
        self.handler = type("Handler", (SampleServer,), {"requests": []})
        self.server = http.server.HTTPServer(("127.0.0.1", 0), self.handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        url = f"http://127.0.0.1:{self.server.server_port}/main.zip"
        for patcher in (mock.patch.object(docs, "SAMPLES_URL", url),
                        mock.patch.object(archive.time, "sleep")):
            patcher.start()
            self.addCleanup(patcher.stop)

    def serve(self, files, etag, mode=""):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as zf:
            for name, text in files.items():
                zf.writestr(name, text)
        self.handler.body = data.getvalue()
        self.handler.etag, self.handler.mode = etag, mode

    def files(self, text="one"):
        return {self.TOP + "LICENSE": "MIT", self.TOP + "Web/App.xojo_project": text}

    def sync(self, force=False):
        """Run sync_samples and return its warning, if any."""
        err = io.StringIO()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
            docs.sync_samples(self.root, 5.0, force)
        # Nothing but the samples folder is ever left behind.
        self.assertLessEqual({p.name for p in self.dir.iterdir()}, {"assets"})
        self.assertLessEqual({p.name for p in self.root.parent.iterdir()}, {"samples"})
        return err.getvalue()

    def first_sync(self):
        self.serve(self.files(), '"one"')
        self.assertEqual(self.sync(), "")
        self.assert_first_copy()

    def assert_first_copy(self):
        self.assertEqual((self.root / "LICENSE").read_text(encoding="utf-8"), "MIT")
        self.assertEqual((self.root / "Web/App.xojo_project").read_text(encoding="utf-8"), "one")

    def test_an_unchanged_archive_is_not_downloaded_again(self):
        self.first_sync()
        self.handler.body = b"never read"
        self.assertEqual(self.sync(), "")
        self.assertEqual(self.handler.requests, [None, '"one"'])
        self.assert_first_copy()

    def test_force_downloads_an_unchanged_archive(self):
        self.first_sync()
        self.sync(force=True)
        self.assertEqual(self.handler.requests, [None, None])

    def test_a_new_archive_replaces_the_whole_folder(self):
        self.first_sync()
        files = self.files("two")
        files[self.TOP + "New.md"] = "new"
        del files[self.TOP + "Web/App.xojo_project"]
        files[self.TOP + "iOS/App.xojo_project"] = "two"
        self.serve(files, '"two"')
        self.assertEqual(self.sync(), "")
        self.assertTrue((self.root / "New.md").is_file())
        self.assertFalse((self.root / "Web").exists())

    def test_an_unreachable_host_keeps_the_copy(self):
        self.first_sync()
        with mock.patch.object(docs, "SAMPLES_URL", "http://127.0.0.1:1/main.zip"):
            self.assertIn("Kept the earlier copy", self.sync())
            self.assert_first_copy()
            shutil.rmtree(self.root)
            self.assertIn("There is no local copy", self.sync())

    def test_an_interrupted_download_keeps_the_copy(self):
        self.first_sync()
        for mode in ("chunked", "length"):
            with self.subTest(mode):
                self.serve(self.files("two"), '"two"', mode)
                self.assertIn("Kept the earlier copy", self.sync())
                self.assert_first_copy()
        # The failed archive's ETag was not recorded.
        self.serve(self.files("two"), '"two"')
        self.assertEqual(self.sync(), "")
        self.assertEqual((self.root / "Web/App.xojo_project").read_text(encoding="utf-8"), "two")

    def test_an_incomplete_archive_keeps_the_copy(self):
        self.first_sync()
        for name, files in (
            ("empty", {}),
            ("no license", {self.TOP + "App.xojo_project": "x"}),
            ("no project", {self.TOP + "LICENSE": "x"}),
            ("two folders", dict(self.files(), **{"other/a": "x"})),
        ):
            with self.subTest(name):
                self.serve(files, '"bad"')
                self.assertIn("Kept the earlier copy", self.sync())
                self.assert_first_copy()

    def test_a_hostile_path_is_refused(self):
        self.first_sync()
        for name in ("../evil", self.TOP + "../../evil", "/evil", self.TOP + "..\\evil"):
            with self.subTest(name):
                self.serve(dict(self.files("two"), **{name: "x"}), '"bad"')
                self.assertIn("unsafe path", self.sync())
                self.assert_first_copy()

    def test_an_oversized_archive_is_refused(self):
        self.first_sync()
        self.serve(self.files("two"), '"bad"')
        with mock.patch.object(docs, "SAMPLES_MAX_BYTES", 3):
            self.assertIn("too large", self.sync())
        self.assert_first_copy()

    def test_a_link_is_never_created_or_followed(self):
        for target in ("../..", str(self.dir)):
            with self.subTest(target):
                link = zipfile.ZipInfo(self.TOP + "link")
                link.create_system = 3
                link.external_attr = 0o120777 << 16
                self.serve({**self.files(), link: target}, '"%s"' % target)
                self.assertEqual(self.sync(), "")
                self.assertFalse((self.root / "link").is_symlink())
                self.assertEqual((self.root / "link").read_text(encoding="utf-8"), target)
                # A file below the link would be written through it.
                self.serve({link: target, **self.files(), self.TOP + "link/outside": "x"}, '"bad"')
                self.assertIn("warning", self.sync())  # also checks self.dir

    def test_a_failed_swap_restores_the_copy(self):
        self.first_sync()
        self.serve(self.files("two"), '"two"')
        real = pathlib.Path.rename

        def rename(path, target):
            if path.parent.name == "staged":
                raise OSError("in use")
            return real(path, target)

        with mock.patch.object(pathlib.Path, "rename", rename):
            self.assertIn("in use", self.sync())
        self.assert_first_copy()

    def test_sync_reports_only_the_documentation(self):
        self.serve({}, '"bad"')
        for dest, status, synced in (
            (docs.DEFAULT_ASSETS, 0, True),
            (docs.DEFAULT_ASSETS, 1, True),
            (docs.DEFAULT_ASSETS, 130, False),
            (self.dir / "elsewhere", 0, False),
        ):
            with self.subTest(dest=dest, status=status):
                self.handler.requests.clear()
                args = argparse.Namespace(dest=dest, timeout=5.0, force_archive=False)
                with mock.patch.object(docs, "sync_documentation", return_value=status), \
                        mock.patch.object(docs, "DEFAULT_SAMPLES", self.root), \
                        contextlib.redirect_stdout(io.StringIO()), \
                        contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(docs.run_sync(args), status)
                self.assertEqual(bool(self.handler.requests), synced)


class ValidatorTests(unittest.TestCase):
    def reject(self, validator, value):
        with self.assertRaises(argparse.ArgumentTypeError):
            validator(value)

    def test_both_reject_non_finite_oversized_and_junk(self):
        for value in ("nan", "inf", "-inf", "-1", "abc", "9999999999"):
            for validator in (docs.pos_float, nonneg_float):
                with self.subTest(validator=validator.__name__, value=value):
                    self.reject(validator, value)

    def test_zero_separates_the_two(self):
        self.reject(docs.pos_float, "0")
        self.assertEqual(nonneg_float("0"), 0.0)

    def test_ordinary_values_parse(self):
        self.assertEqual(docs.pos_float("1.5"), 1.5)
        self.assertEqual(nonneg_float("1.5"), 1.5)


if __name__ == "__main__":
    unittest.main(verbosity=1)

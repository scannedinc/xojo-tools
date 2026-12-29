#!/usr/bin/env python3
"""Tests for mbsdocs.py (stdlib only, Python 3.9+).

What they pin:

- the download listing parser picks the largest release number, whatever
  the order of the links, and ignores other archives in the listing
- release numbers map to version labels (263 -> 26.3)
- page basenames classify into the families the build converts or skips
- archive validation rejects a zip without the documentation folder
- sync-state.json is rewritten on every successful check, so the weekly
  sync gate in SKILL.md sees a fresh file even when nothing changed; a
  rejected download also stamps it when an older archive still serves
- sync keeps a usable newer local archive, replaces an unusable one, and
  never re-downloads a pinned release that is already on disk
- a failed download leaves no file behind, a rejected one never replaces
  a good archive, and a disk error is
  reported rather than raised
- a full build of a small synthetic archive writes every page family, the
  indexes, and the build state, and a repeat build is a no-op until the
  archive changes, an output file goes missing, or --force is given
- prune deletes only pages an earlier build recorded, compares names
  casefolded, and ignores a malformed or tampered build-state.json
- an interrupted build is never current, and keeps the record of earlier
  pages so a later build can prune them
- a class page whose only "ItemTitle" is inside a member name stays a
  class page, and constant rows cite the page they were read from

Run:  python3 test_mbsdocs.py
"""
import argparse
import contextlib
import io
import json
import multiprocessing
import os
import pathlib
import re
import shutil
import tempfile
import unittest
import zipfile
from unittest import mock

import mbsdocs
from test_mbsconvert import CLASS_PAGE, CONSTGROUP_PAGE, CONST_PAGE, FOOT, HEAD, HEADER_TABLE, PROPERTY_PAGE

LISTING = """
<a href="MBS-Xojo-Plugins-docs261.zip">MBS-Xojo-Plugins-docs261.zip</a>
<a href="MBS-Xojo-Plugins-examples263.zip">MBS-Xojo-Plugins-examples263.zip</a>
<a href="MBS-Xojo-Plugins-docs263.zip">MBS-Xojo-Plugins-docs263.zip</a>
<a href="MBS-Xojo-Plugins-docs262.zip">MBS-Xojo-Plugins-docs262.zip</a>
<a href="MBS-Xojo-Plugins263.zip">MBS-Xojo-Plugins263.zip</a>
"""

METHOD_PAGE = HEAD + """
<p>Back to <A href="class-abaccountmbs.html">ABAccountMBS</a> class.  </p>
<div class="M">
<p class=ItemTitle><b><a href="class-abaccountmbs.html">ABAccountMBS</a>.<A name="c1">Constructor</A></b> &nbsp; <b style="color: #8B0000"> Private </b></p>
""" + HEADER_TABLE.format(type="method") + """
The private constructor.<BR>
</div>
""" + FOOT

DELEGATE_PAGE = HEAD + """
<p>Back to <A href="class-abaccountmbs.html">ABAccountMBS</a> class.  </p>
<div class="M">
<p class=ItemTitle><b><a href="class-abaccountmbs.html">ABAccountMBS</a>.<A name="d1"><A href="delegate-abaccountmbs-donembs.html">DoneMBS</A>(ok as boolean)</A></b></p>
""" + HEADER_TABLE.format(type="delegate") + """
Called when done.<BR>
</div>
""" + FOOT

GLOBAL_PAGE = HEAD + """
<div class="WLM">
<p class=ItemTitle><b><A name="a1">AbortMBS</A></b></p>
<table cellpadding=3 width="100%" class=FunctionHeaderTable>
<tr><td class=grau>Type</td><td class=grau>Topic</td><td class=grau>Plugin</td><td class=grau>Version</td>
<td class=grau>macOS</td><td class=grau>Windows</td><td class=grau>Linux</td><td class=grau>iOS</td><td class=grau>Targets</td></tr>
<tr><td class=grau>global method</td><td class=grau><A href="topic-addressbook.html">Addressbook</A></td>
<td class=grau><a href="plugins-mbsmaccocoaplugin.html">MBS MacCocoa Plugin</a></td><td class=grau>8.1</td>
<td class=grau>&#9989; Yes</td><td class=grau>&#9989; Yes</td><td class=grau>&#9989; Yes</td><td class=grau>&#9989; Yes</td><td class=grau>All</td></tr>
</table>
The abort function causes abnormal program termination to occur.<BR>
</div>
""" + FOOT

TOPIC_PAGE = HEAD + """
<H3>Addressbook</H3>
<P>Classes to access the Addressbook of Mac OS X</P>
<ul><li>Classes <ul><li class="M"><B><A href="class-abaccountmbs.html">class ABAccountMBS</A></B></li></ul></li></ul>
""" + FOOT

PLUGIN_PAGE = HEAD + """
<h3>The plugin MBS MacCocoa Plugin:</h3>
<p>show all <a href="plugincontent-mbsmaccocoaplugin.html">functions and classes</a> in this plugin.</p>
<ul translate="no">
<li class="MI"><a href="pluginpart-abaddressbook.html">ABAddressbook</a></li>
</ul>
<h4>Examples for this plugin:</h4>
<ul><li><A href="example-maccocoa-addressbook-groupsforaccountstest.html">/MacCocoa/Addressbook/GroupsForAccounts Test</A></li></ul>
""" + FOOT

PART_PAGE = HEAD + """
<H3>The plugin part MBS MacCocoa Plugin:ABAddressbook:</H3>
<p>
Not Console safe,
339 entry points.</p>
<ul translate="no">
<li><A href="class-abaccountmbs.html"><B>class ABAccountMBS</B></a><ul>
<li><A href="addressbook-abaccountmbs-method.html#c1">method Constructor</A></li>
</ul></li>
</ul>
""" + FOOT

FAQ_PAGE = HEAD + """
<div class="WLM">
<p class=ItemTitle><b>FAQ.<A name="a1">API client not supported?</A></b></p>
<B>Answer:</B>
If you get this exception message on <A href="class-abaccountmbs.html">ABAccountMBS</A>, we may have a problem.<BR>
</div>
""" + FOOT

EXAMPLE_PAGE = HEAD + """
<div class="">
<p class=ItemTitle><b><A name="/1">/MacCocoa/Addressbook/GroupsForAccounts Test</A></b></p>
<br>
Required plugins for this example: MBS MacCocoa Plugin<BR>
<BR>
Last modified Tue, 13th Oct 2025.<BR>
<p>Download this example: <a href="https://www.monkeybreadsoftware.net/downloads/X/Test.zip">Test.zip</a></p>
<div class="RB_Code">Project <span style="color:#6500FE">&quot;Test.xojo_binary_project&quot;</span></div>
<div class="RB_MainItem">
<div class="RB_Code">\t<span style="color:#0000FF;font-weight: bold">Class</span> App</div>
<div class="RB_Code">\t<span style="color:#0000FF;font-weight: bold">End</span> Class</div>
</div>
<div class="RB_Code"><span style="color:#0000FF;font-weight: bold">End</span> Project</div>
</div>
""" + FOOT

UNSAFE_PAGE = HEAD + '<H3>The classes, console unsafe:</H3><ul><li class="M"><a href="class-abaccountmbs.html">class ABAccountMBS</A></li></ul>' + FOOT

# A class page whose member names contain "ItemTitle", titled with a blue
# "New in" badge, with an inline constant table and no -const page. One
# constant, kUndoLimit, also has a block on a -const page and a -constgroup page.
UNDO_CLASS_PAGE = HEAD + """
<H3>NSUndoManagerMBS class &nbsp; <b style="color: #00008B"> New in 26.3 </b></H3>
<div class="M">
""" + HEADER_TABLE.format(type="class") + """
The undo manager.<BR>
</div>
<ul>
<li class="M">property <A href="cocoatext-nsundomanagermbs-property.html#u1" title="The undo menu title.">undoMenuItemTitle</A> as String</li>
<LI>Constants<UL></UL></LI>
</ul>
<table cellpadding=2 cellspacing=2>
<tr><th>Constant</th><th>Value</th><th>Description</th></tr>
<tr class="M"><td valign=top>kUndoLimit</td><td valign=top align=Right> 3</td><td valign=top>The limit.<BR></td></tr>
<tr class="M"><td valign=top>kRedoLimit</td><td valign=top align=Right> 4</td><td valign=top>The other limit.<BR></td></tr>
</table>
""" + FOOT

UNDO_CONST_PAGE = HEAD + """
<p>Back to <A href="class-nsundomanagermbs.html">NSUndoManagerMBS</a> class.  </p>
<div class="M">
<p class=ItemTitle><b><a href="class-nsundomanagermbs.html">NSUndoManagerMBS</a>.<A name="k1">kUndoLimit = 3</A></b></p>
""" + HEADER_TABLE.format(type="const") + """
The limit, described.<BR>
</div>
""" + FOOT

UNDO_CONSTGROUP_PAGE = HEAD + """
<p>Back to <A href="class-nsundomanagermbs.html">NSUndoManagerMBS</a> class.  </p>
<H3>Limits</H3>
<div class="M">
<p class=ItemTitle><b><a href="class-nsundomanagermbs.html">NSUndoManagerMBS</a>.<A name="k9">kUndoLimit = 3</A></b></p>
""" + HEADER_TABLE.format(type="const") + """
The limit, grouped.<BR>
</div>
""" + FOOT

# The header table of a constant group names no platforms or targets.
SHORT_HEADER_PAGE = HEAD + """
<p>Back to <A href="class-nsundomanagermbs.html">NSUndoManagerMBS</a> class.  </p>
<div class="M">
<p class=ItemTitle><b><a href="class-nsundomanagermbs.html">NSUndoManagerMBS</a>.<A name="g1">kGrouped = 7</A></b></p>
<table class=FunctionHeaderTable>
<tr><td>Type</td><td>Topic</td><td>Version</td></tr>
<tr><td>const</td><td><A href="topic-addressbook.html">Addressbook</A></td><td>13.2</td></tr>
</table>
A grouped constant.<BR>
</div>
""" + FOOT

UNDO_PROPERTY_PAGE = HEAD + """
<p>Back to <A href="class-nsundomanagermbs.html">NSUndoManagerMBS</a> class.  </p>
<div class="M">
<p class=ItemTitle><b><a href="class-nsundomanagermbs.html">NSUndoManagerMBS</a>.<A name="u1">undoMenuItemTitle as String</A></b></p>
""" + HEADER_TABLE.format(type="property") + """
The undo menu title.<BR>
</div>
""" + FOOT

NOTES_PAGE = """<!DOCTYPE HTML><html><head><meta charset="utf-8"><title>Release notes</title></head><body>
<H2>Monkeybread Xojo Plugins - Release notes</H2>
<A name="history"><H3>Version history:</H3></A>
<H3>26.3 - 21st July 2026</H3>
<UL>
<LI>Added <a href="https://www.monkeybreadsoftware.net/class-abaccountmbs.shtml">ABAccountMBS</a> class.</LI>
<LI>Fixed a bug in <a href="https://www.monkeybreadsoftware.net/class-nowhere.shtml">NowhereMBS</a>.</LI>
</UL>
</body></html>
"""

PAGES = {
    "class-abaccountmbs.html": CLASS_PAGE,
    "class-abaccountmbs-const.html": CONST_PAGE,
    "addressbook-abaccountmbs-property.html": PROPERTY_PAGE,
    "addressbook-abaccountmbs-method.html": METHOD_PAGE,
    "delegate-abaccountmbs-donembs.html": DELEGATE_PAGE,
    "avfoundation-cmtimembs-constgroup.html": CONSTGROUP_PAGE,
    "global-abortmbs.html": GLOBAL_PAGE,
    "topic-addressbook.html": TOPIC_PAGE,
    "plugins-mbsmaccocoaplugin.html": PLUGIN_PAGE,
    "pluginpart-abaddressbook.html": PART_PAGE,
    "faq-apiclientnotsupported.html": FAQ_PAGE,
    "example-maccocoa-addressbook-groupsforaccountstest.html": EXAMPLE_PAGE,
    "example-maccocoa-addressbook-second.html": EXAMPLE_PAGE.replace("GroupsForAccounts Test", "Second"),
    "classes-unsafe.html": UNSAFE_PAGE,
    "class-nsundomanagermbs.html": UNDO_CLASS_PAGE,
    "cocoatext-nsundomanagermbs-property.html": UNDO_PROPERTY_PAGE,
    "cocoatext-nsundomanagermbs-const.html": UNDO_CONST_PAGE,
    "cocoatext-nsundomanagermbs-constgroup.html": UNDO_CONSTGROUP_PAGE,
    "index.html": HEAD + FOOT,
    "redirect-Window.html": "<html><body>redirect</body></html>",
}


def make_archive(path: pathlib.Path, release: int = 263, pages=PAGES, notes=NOTES_PAGE) -> pathlib.Path:
    """Write a zip shaped like the real one: one wrapper folder, HTML files/files/."""
    target = path / f"MBS-Xojo-Plugins-docs{release}.zip"
    wrapper = f"MBS-Xojo-Plugins-docs{release}/"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, html in pages.items():
            zf.writestr(wrapper + mbsdocs.HTML_FOLDER + name, html.encode("mac_roman", "replace"))
        if notes is not None:
            zf.writestr(wrapper + mbsdocs.RELEASE_NOTES, notes.encode("utf-8"))
        zf.writestr(wrapper + "HTML files/help.css", "body {}")
    return target


class ListingTests(unittest.TestCase):
    def test_largest_docs_archive_wins(self):
        self.assertEqual(mbsdocs.newest_in_listing(LISTING), (263, "MBS-Xojo-Plugins-docs263.zip"))

    def test_no_archive(self):
        self.assertIsNone(mbsdocs.newest_in_listing('<a href="MBS-Xojo-Plugins263.zip">x</a>'))

    def test_version_label(self):
        self.assertEqual(mbsdocs.version_label(263), "26.3")
        self.assertEqual(mbsdocs.version_label(250), "25.0")

    def test_release_arg(self):
        self.assertEqual(mbsdocs.release_arg("263"), 263)
        with self.assertRaises(argparse.ArgumentTypeError):
            mbsdocs.release_arg("26.3")


class ClassifyTests(unittest.TestCase):
    def test_families(self):
        cases = {
            "class-abaccountmbs": "class",
            "control-nsbuttonmbs": "class",
            "module-sortmbs": "class",
            "interface-mkannotationmbs": "class",
            "class-abaccountmbs-const": "const",
            "class-abaccountmbs-sharedmethods": "",
            "topic-addressbook": "topic",
            "global-abortmbs": "global",
            "faq-apiclientnotsupported": "faq",
            "example-curl-chatgpt": "example",
            "examples-mbscurlplugin": "",
            "plugins-mbscurlplugin": "plugin",
            "pluginpart-curl": "part",
            "plugincontent-mbscurlplugin": "",
            "addressbook-abaccountmbs-property": "member",
            "delegate-abaccountmbs-donembs": "member",
            "folderitem-absolutepathmbs": "member",
            "redirect-window": "",
            "newinversion263": "",
            "classes-a": "",
            "classes": "",
            "index": "",
            "hierarchy": "",
        }
        for base, expected in cases.items():
            self.assertEqual(mbsdocs.classify(base), expected, base)


def allow_small_archives(test: unittest.TestCase) -> None:
    """The synthetic archive has a handful of pages, not thousands."""
    patcher = mock.patch.object(mbsdocs, "MIN_PAGES", 1)
    patcher.start()
    test.addCleanup(patcher.stop)


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        allow_small_archives(self)

    def test_usable_archive(self):
        self.assertTrue(mbsdocs.archive_is_usable(make_archive(self.dir)))

    def test_truncated_archive_is_refused(self):
        path = make_archive(self.dir)
        with mock.patch.object(mbsdocs, "MIN_PAGES", 1000):
            self.assertIn("pages in its largest folder", mbsdocs.archive_problem(path))

    def test_page_folder_is_found_by_size_not_name(self):
        path = self.dir / "MBS-Xojo-Plugins-docs263.zip"
        with zipfile.ZipFile(path, "w") as zf:
            # A decoy folder with its own index.html, then the real pages elsewhere.
            zf.writestr("docs/site/index.html", "<p>decoy</p>")
            zf.writestr("docs/site/about.html", "<p>decoy</p>")
            for name, html in PAGES.items():
                zf.writestr("docs/renamed/pages/" + name, html.encode("mac_roman", "replace"))
            zf.writestr("docs/deep/" + mbsdocs.RELEASE_NOTES, "<p>deep</p>")
            zf.writestr("docs/" + mbsdocs.RELEASE_NOTES, NOTES_PAGE)
        self.assertEqual(mbsdocs.archive_problem(path), "")
        archive = mbsdocs.Archive(path)
        self.assertEqual(archive.folder, "docs/renamed/pages")
        self.assertEqual(len(archive.pages), len(PAGES))
        self.assertEqual(archive.notes.filename, "docs/" + mbsdocs.RELEASE_NOTES)
        archive.close()

    def test_unsafe_entry_name_is_refused(self):
        path = make_archive(self.dir)
        with zipfile.ZipFile(path, "a") as zf:
            zf.writestr("MBS-Xojo-Plugins-docs263/" + mbsdocs.HTML_FOLDER + "..\\..\\x-y.html", "<p>x</p>")
        self.assertIn("escape", mbsdocs.archive_problem(path))
        with self.assertRaises(ValueError):
            mbsdocs.Archive(path)

    def test_archive_without_documentation_folder(self):
        bad = self.dir / "MBS-Xojo-Plugins-docs263.zip"
        with zipfile.ZipFile(bad, "w") as zf:
            zf.writestr("MBS-Xojo-Plugins-docs263/README.txt", "nothing")
        self.assertFalse(mbsdocs.archive_is_usable(bad))
        (self.dir / "junk.zip").write_bytes(b"not a zip")
        self.assertFalse(mbsdocs.archive_is_usable(self.dir / "junk.zip"))

    def test_damaged_entry_is_refused(self):
        path = make_archive(self.dir)
        with zipfile.ZipFile(path) as zf:
            info = zf.infolist()[0]
        data = bytearray(path.read_bytes())
        start = info.header_offset + 30 + len(info.filename)
        data[start:start + 8] = b"\xff" * 8
        path.write_bytes(data)
        self.assertEqual(mbsdocs.archive_problem(path), "a damaged entry")

    def test_forced_sync_keeps_the_good_archive_when_the_download_is_bad(self):
        good = make_archive(self.dir, 263)
        before = good.read_bytes()

        def fake_download(session, url, target, timeout):
            target.write_bytes(b"<html>an error page</html>")

        args = argparse.Namespace(dest=self.dir, force=True, release=None, timeout=1.0)
        out = io.StringIO()
        with mock.patch.object(mbsdocs, "fetch_listing", return_value=LISTING), \
                mock.patch.object(mbsdocs, "download_archive", side_effect=fake_download), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            self.assertEqual(mbsdocs.run_sync(args), 1)
        self.assertEqual(good.read_bytes(), before)
        self.assertFalse(list(self.dir.glob("*.part")))

    def test_sync_leaves_another_running_download_alone(self):
        source = self.dir / "source"
        source.mkdir()
        payload = make_archive(source, 263).read_bytes()
        other = self.dir / "MBS-Xojo-Plugins-docs263.zip.1.part"
        other.write_bytes(b"half")
        dead = self.dir / "MBS-Xojo-Plugins-docs262.zip.2.part"
        dead.write_bytes(b"half")
        os.utime(dead, (1, 1))

        def fake_download(session, url, target, timeout):
            target.write_bytes(payload)

        args = argparse.Namespace(dest=self.dir, force=False, release=None, timeout=1.0)
        with mock.patch.object(mbsdocs, "fetch_listing", return_value=LISTING), \
                mock.patch.object(mbsdocs, "download_archive", side_effect=fake_download), \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(mbsdocs.run_sync(args), 0)
        self.assertEqual((self.dir / "MBS-Xojo-Plugins-docs263.zip").read_bytes(), payload)
        self.assertEqual(other.read_bytes(), b"half")
        self.assertFalse(dead.exists())

    def test_newest_local(self):
        make_archive(self.dir, 262)
        newest = make_archive(self.dir, 263)
        (self.dir / "MBS-Xojo-Plugins-examples264.zip").write_bytes(b"")
        self.assertEqual(mbsdocs.newest_local(self.dir), (263, newest))
        self.assertEqual([n for n, _ in mbsdocs.local_archives(self.dir)], [262, 263])

    def test_sync_state_is_rewritten(self):
        mbsdocs.write_sync_state(self.dir, 263, "MBS-Xojo-Plugins-docs263.zip")
        state = json.loads((self.dir / mbsdocs.SYNC_STATE_NAME).read_text())
        self.assertEqual(state["release"], 263)
        self.assertEqual(state["version"], "26.3")
        self.assertTrue(state["checked"].endswith("Z"))

    def test_sync_offline_with_archive_present_keeps_it(self):
        make_archive(self.dir)
        args = argparse.Namespace(dest=self.dir, force=False, release=None, timeout=1.0)
        with mock.patch.object(mbsdocs, "fetch_listing", side_effect=mbsdocs.RequestError("down")):
            err = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                code = mbsdocs.run_sync(args)
        self.assertEqual(code, 1)
        self.assertIn("left as it is", err.getvalue())
        self.assertTrue((self.dir / "MBS-Xojo-Plugins-docs263.zip").exists())

    def test_sync_current_archive_is_a_no_op_that_stamps_state(self):
        make_archive(self.dir)
        args = argparse.Namespace(dest=self.dir, force=False, release=None, timeout=1.0)
        with mock.patch.object(mbsdocs, "fetch_listing", return_value=LISTING):
            with contextlib.redirect_stdout(io.StringIO()):
                code = mbsdocs.run_sync(args)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads((self.dir / mbsdocs.SYNC_STATE_NAME).read_text())["release"], 263)

    def sync(self, **overrides):
        args = argparse.Namespace(dest=self.dir, force=False, release=None, timeout=1.0)
        for key, value in overrides.items():
            setattr(args, key, value)
        out = io.StringIO()
        with mock.patch.object(mbsdocs, "fetch_listing", return_value=LISTING):
            with mock.patch.object(mbsdocs, "download_archive") as download:
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    code = mbsdocs.run_sync(args)
        return code, out.getvalue(), download

    def state(self):
        return json.loads((self.dir / mbsdocs.SYNC_STATE_NAME).read_text())

    def test_sync_keeps_a_usable_newer_local_archive(self):
        make_archive(self.dir, 263)
        make_archive(self.dir, 264)
        code, out, download = self.sync()
        self.assertEqual(code, 0)
        self.assertIn("keeping it", out)
        download.assert_not_called()
        self.assertEqual(self.state()["release"], 264)
        self.assertTrue((self.dir / "MBS-Xojo-Plugins-docs264.zip").exists())

    def test_sync_replaces_an_unusable_newer_local_archive(self):
        make_archive(self.dir, 263)
        (self.dir / "MBS-Xojo-Plugins-docs264.zip").write_bytes(b"")
        code, out, download = self.sync()
        self.assertEqual(code, 0)
        self.assertIn("not a usable documentation archive; replacing it", out)
        download.assert_not_called()
        self.assertEqual(self.state()["release"], 263)
        self.assertFalse((self.dir / "MBS-Xojo-Plugins-docs264.zip").exists())

    def test_rejected_download_waits_a_week_when_an_archive_remains(self):
        make_archive(self.dir, 262)

        def fake_download(session, url, target, timeout):
            target.write_bytes(b"not a zip")

        args = argparse.Namespace(dest=self.dir, force=False, release=None, timeout=1.0)
        out = io.StringIO()
        with mock.patch.object(mbsdocs, "fetch_listing", return_value=LISTING):
            with mock.patch.object(mbsdocs, "download_archive", side_effect=fake_download):
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    code = mbsdocs.run_sync(args)
        self.assertEqual(code, 1)
        self.assertIn("not a usable documentation archive", out.getvalue())
        self.assertFalse((self.dir / "MBS-Xojo-Plugins-docs263.zip").exists())
        self.assertTrue((self.dir / "MBS-Xojo-Plugins-docs262.zip").exists())
        state = self.state()
        self.assertEqual(state["release"], 262)
        self.assertEqual(state["rejected"], "MBS-Xojo-Plugins-docs263.zip")

    def test_rejected_download_on_a_fresh_install_is_not_recorded(self):
        def fake_download(session, url, target, timeout):
            target.write_bytes(b"not a zip")

        args = argparse.Namespace(dest=self.dir, force=False, release=None, timeout=1.0)
        with mock.patch.object(mbsdocs, "fetch_listing", return_value=LISTING):
            with mock.patch.object(mbsdocs, "download_archive", side_effect=fake_download):
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    code = mbsdocs.run_sync(args)
        self.assertEqual(code, 1)
        self.assertFalse((self.dir / mbsdocs.SYNC_STATE_NAME).exists())

    def test_sync_pinned_release_on_disk_is_not_downloaded_again(self):
        make_archive(self.dir, 262)
        make_archive(self.dir, 263)
        code, out, download = self.sync(release=262)
        self.assertEqual(code, 0)
        download.assert_not_called()
        self.assertEqual(self.state()["release"], 262)
        self.assertFalse((self.dir / "MBS-Xojo-Plugins-docs263.zip").exists())

    def test_failed_download_leaves_no_file(self):
        class Response:
            status_code = 200
            headers = {"Content-Length": "4"}

            def iter_content(self, chunk_size=0):
                yield b"ab"
                raise mbsdocs.RequestError("reset")

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        session = mock.Mock()
        session.get.return_value = Response()
        target = self.dir / "MBS-Xojo-Plugins-docs263.zip"
        quiet = contextlib.ExitStack()
        quiet.enter_context(contextlib.redirect_stdout(io.StringIO()))
        quiet.enter_context(contextlib.redirect_stderr(io.StringIO()))
        with quiet, mock.patch.object(mbsdocs, "DOWNLOAD_RETRIES", 0):
            with self.assertRaises(mbsdocs.RequestError):
                mbsdocs.download_archive(session, "u", target, 1.0)
            self.assertFalse(target.exists())

            class DiskFull(Response):
                def iter_content(self, chunk_size=0):
                    raise OSError(28, "No space left on device")

            session.get.return_value = DiskFull()
            with self.assertRaises(OSError):
                mbsdocs.download_archive(session, "u", target, 1.0)
            self.assertFalse(target.exists())

    def test_missing_archive_is_not_retried(self):
        class NotFound:
            status_code = 404
            headers = {}

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        session = mock.Mock()
        session.get.return_value = NotFound()
        with mock.patch.object(mbsdocs.time, "sleep") as sleep, contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(mbsdocs.RequestError) as caught:
                mbsdocs.download_archive(session, "u", self.dir / "x.zip", 1.0)
        self.assertIn("404", str(caught.exception))
        self.assertEqual(session.get.call_count, 1)
        sleep.assert_not_called()

    def test_main_reports_a_disk_error(self):
        err = io.StringIO()
        with mock.patch.object(mbsdocs, "run_build", side_effect=PermissionError(13, "Permission denied", "/refs")):
            with contextlib.redirect_stderr(err):
                code = mbsdocs.main(["build"])
        self.assertEqual(code, 1)
        self.assertIn("Could not read or write /refs (Permission denied)", err.getvalue())

    def test_sync_reports_a_disk_error(self):
        args = argparse.Namespace(dest=self.dir, force=False, release=None, timeout=1.0)
        out = io.StringIO()
        with mock.patch.object(mbsdocs, "fetch_listing", return_value=LISTING):
            with mock.patch.object(mbsdocs, "download_archive", side_effect=OSError(28, "No space left on device")):
                with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                    code = mbsdocs.run_sync(args)
        self.assertEqual(code, 1)
        self.assertIn("Could not write", out.getvalue())


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.assets = self.dir / "assets"
        self.assets.mkdir()
        self.dest = self.dir / "refs"
        make_archive(self.assets)
        allow_small_archives(self)

    def build(self, **overrides):
        args = argparse.Namespace(source=self.assets, dest=self.dest, force=False, no_examples=False, jobs=1)
        for key, value in overrides.items():
            setattr(args, key, value)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = mbsdocs.run_build(args)
        return code, out.getvalue()

    def read(self, relative):
        return (self.dest / relative).read_text(encoding="utf-8")

    def test_full_build(self):
        code, out = self.build()
        self.assertEqual(code, 0, out)
        for name in (
            "classes/abaccountmbs.md", "classes/abaccountmbs.members.md", "globals/abortmbs.md",
            "topics/addressbook.md", "plugins/mbsmaccocoaplugin.md", "faq/apiclientnotsupported.md",
            "examples/maccocoa-addressbook-groupsforaccountstest.md", "release-notes.md",
            "classes.tsv", "members.tsv", "topics.tsv", "plugins.tsv", "faq.tsv", "examples.tsv",
            mbsdocs.BUILD_STATE_NAME,
        ):
            self.assertTrue((self.dest / name).is_file(), name)
        self.assertFalse((self.dest / "classes" / "abaccountmbs-const.md").exists())
        self.assertFalse(list(self.dest.glob("**/redirect*")))

    def test_class_page_and_members(self):
        self.build()
        page = self.read("classes/abaccountmbs.md")
        head, _, rest = page.partition("\n---\n\n")
        self.assertTrue(head.startswith("---\nname: ABAccountMBS\nkind: class\n"), head)
        self.assertIn("\nflags: [deprecated, abstract, console-unsafe]\n", head)
        self.assertIn("\nsuperclass: ABRecordMBS\n", head)
        self.assertIn("\nmembers: 6\n", head)
        self.assertTrue(rest.startswith("# ABAccountMBS class\n"), rest[:80])
        # CNContainerMBS has no page in this archive, so the link becomes text.
        self.assertIn("**Deprecated.** You can use CNContainerMBS class instead.", page)
        self.assertIn("Super class: ABRecordMBS", page)
        self.assertNotIn("## Superclass", page)
        self.assertIn("| [BaseURL](abaccountmbs.members.md#addressbook-abaccountmbs-property-b1) | as String | The base URL for this account. |", page)
        self.assertIn("## Constants (2)", page)
        self.assertIn("| [kABArrayProperty](abaccountmbs.members.md#const-kabarrayproperty) | 5 | One of the property type constants. |", page)
        self.assertIn("## Sub classes", page)
        self.assertIn("(6 members)", page)
        members = self.read("classes/abaccountmbs.members.md")
        self.assertIn('<a id="addressbook-abaccountmbs-property-b1"></a>', members)
        self.assertIn("### ABAccountMBS.BaseURL", members)
        self.assertIn("· Flags: read-only*", members)
        self.assertTrue(members.startswith("---\nname: ABAccountMBS members\nkind: members\nclass: ABAccountMBS\n"), members[:200])
        self.assertIn("\nsource: class-abaccountmbs.html\nurl: \"https://www.monkeybreadsoftware.net/class-abaccountmbs.shtml\"\n---\n", members)
        self.assertIn("**Deprecated.** You can use Identifier instead.", members)
        self.assertIn('<a id="delegate-abaccountmbs-donembs-d1"></a>', members)
        self.assertIn("**DoneMBS** (ok as boolean)", members)
        self.assertIn("#### Some examples using this property\n", members)
        self.assertIn('<a id="const-kabarrayproperty"></a>', members)
        self.assertIn("[/MacCocoa/Addressbook/GroupsForAccounts Test](../examples/maccocoa-addressbook-groupsforaccountstest.md)", members)

    def test_indexes(self):
        self.build()
        classes = self.read("classes.tsv").splitlines()
        self.assertEqual(
            classes[0],
            "name\tkind\ttopic\tplugin\tsince\tplatforms\ttargets\tflags\treplacement\tsuperclass\tmembers\tpath\tsource\tsummary",
        )
        row = dict(zip(classes[0].split("\t"), classes[1].split("\t")))
        self.assertEqual(row["name"], "ABAccountMBS")
        self.assertEqual(row["kind"], "class")
        self.assertEqual(row["platforms"], "MI")
        self.assertEqual(row["flags"], "deprecated,abstract,console-unsafe")
        self.assertEqual(row["replacement"], "CNContainerMBS")
        self.assertEqual(row["members"], "6")
        self.assertEqual(row["source"], "class-abaccountmbs.html")
        self.assertEqual(row["summary"], "The class for an addressbook account.")
        members = self.read("members.tsv").splitlines()
        header = members[0].split("\t")
        rows = {r.split("\t")[0]: dict(zip(header, r.split("\t"))) for r in members[1:]}
        self.assertEqual(rows["ABAccountMBS.BaseURL"]["flags"], "read-only")
        self.assertEqual(rows["ABAccountMBS.BaseURL"]["source"], "addressbook-abaccountmbs-property.html#b1")
        self.assertEqual(rows["ABAccountMBS.Name"]["replacement"], "Identifier")
        self.assertEqual(rows["ABAccountMBS.Constructor"]["flags"], "private")
        self.assertEqual(rows["ABAccountMBS.DoneMBS"]["kind"], "delegate")
        self.assertEqual(rows["ABAccountMBS.kABArrayProperty"]["signature"], "= 5")
        self.assertEqual(rows["AbortMBS"]["kind"], "global")
        self.assertEqual(rows["AbortMBS"]["path"], "globals/abortmbs.md#a1")
        self.assertEqual(rows["AbortMBS"]["platforms"], "MWLI")
        self.assertIn("Addressbook\t2\t1\ttopics/addressbook.md", self.read("topics.tsv"))
        self.assertIn("MBS MacCocoa Plugin\tMI\t1\tplugins/mbsmaccocoaplugin.md", self.read("plugins.tsv"))
        self.assertIn("API client not supported?\tFAQ\tfaq/apiclientnotsupported.md", self.read("faq.tsv"))
        self.assertIn("/MacCocoa/Addressbook/GroupsForAccounts Test\tMBS MacCocoa Plugin\tTue, 13th Oct 2025\texamples/", self.read("examples.tsv"))

    def test_other_pages(self):
        self.build()
        self.assertIn("- [ABAccountMBS](../classes/abaccountmbs.md): The class for an addressbook account.", self.read("topics/addressbook.md"))
        self.assertIn("- [AbortMBS](../globals/abortmbs.md#a1)", self.read("topics/addressbook.md"))
        plugin = self.read("plugins/mbsmaccocoaplugin.md")
        self.assertIn('<a id="pluginpart-abaddressbook"></a>', plugin)
        self.assertIn("*Not console safe, 339 entry points*", plugin)
        self.assertIn("- [class ABAccountMBS](../classes/abaccountmbs.md)", plugin)
        self.assertIn("[ABAccountMBS](../classes/abaccountmbs.md), we may have a problem.", self.read("faq/apiclientnotsupported.md"))
        example = self.read("examples/maccocoa-addressbook-groupsforaccountstest.md")
        self.assertIn("Required plugins: MBS MacCocoa Plugin", example)
        self.assertIn('```xojo\nProject "Test.xojo_binary_project"\n\tClass App\n\tEnd Class\nEnd Project\n```', example)
        notes = self.read("release-notes.md")
        self.assertIn("## 26.3 - 21st July 2026", notes)
        self.assertIn("- Added [ABAccountMBS](classes/abaccountmbs.md) class.", notes)
        self.assertIn("- Fixed a bug in NowhereMBS.", notes)

    @unittest.skipUnless("fork" in multiprocessing.get_all_start_methods(), "worker processes need fork")
    def test_parallel_build_matches_the_sequential_one(self):
        code, out = self.build()
        self.assertEqual(code, 0, out)
        written = re.search(r"(\d+) files written", out).group(1)
        sequential = {p.relative_to(self.dest): p.read_text(encoding="utf-8") for p in self.dest.rglob("*") if p.is_file()}
        shutil.rmtree(self.dest)
        code, out = self.build(jobs=2)
        self.assertEqual(code, 0, out)
        self.assertIn("Done. 2 classes, 10 members.", out)
        self.assertIn(f"{written} files written or updated", out)
        parallel = {p.relative_to(self.dest): p.read_text(encoding="utf-8") for p in self.dest.rglob("*") if p.is_file()}
        self.assertEqual(sorted(parallel), sorted(sequential))
        for name in sequential:
            if name.name != mbsdocs.BUILD_STATE_NAME:
                self.assertEqual(parallel[name], sequential[name], name)
        # A rebuild over identical output writes nothing, in either mode.
        code, out = self.build(jobs=2, force=True)
        self.assertIn("0 files written or updated", out)

    def test_repeat_build_is_a_no_op_and_force_rebuilds(self):
        self.build()
        code, out = self.build()
        self.assertEqual(code, 0)
        self.assertIn("nothing to do", out)
        code, out = self.build(force=True)
        self.assertIn("Done.", out)

    def test_no_examples(self):
        code, out = self.build(no_examples=True)
        self.assertEqual(code, 0, out)
        self.assertFalse((self.dest / "examples").exists())
        self.assertFalse((self.dest / "examples.tsv").exists())
        # Switching the option is a change the state notices.
        code, out = self.build()
        self.assertIn("Done.", out)
        self.assertTrue((self.dest / "examples.tsv").exists())

    def seed_stale(self, relative="classes/gonembs.md"):
        """A page an earlier build recorded and the archive no longer yields."""
        path = self.dest / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("old", encoding="utf-8")
        state = self.state()
        state["files"].append(relative)
        (self.dest / mbsdocs.BUILD_STATE_NAME).write_text(json.dumps(state), encoding="utf-8")
        return path

    def state(self):
        return json.loads(self.read(mbsdocs.BUILD_STATE_NAME))

    def test_changed_archive_or_missing_output_is_rebuilt(self):
        self.build()
        os.utime(next(self.assets.glob("*.zip")), (1, 1))
        self.assertIn("Done.", self.build()[1])
        for name in (*mbsdocs.INDEXES, mbsdocs.EXAMPLES_INDEX, "classes/abaccountmbs.members.md"):
            with self.subTest(name):
                (self.dest / name).unlink()
                self.assertIn("Done.", self.build()[1])
                self.assertTrue((self.dest / name).is_file())
        self.assertIn("nothing to do", self.build()[1])

    def test_state_lists_exactly_the_pages_written(self):
        for jobs in (1, 2):
            with self.subTest(jobs=jobs):
                self.build(jobs=jobs, force=True)
                pages = sorted(p.relative_to(self.dest).as_posix() for p in self.dest.rglob("*.md"))
                self.assertEqual(self.state()["files"], pages)

    def test_only_recorded_pages_are_pruned(self):
        self.build()
        stale = self.seed_stale()
        nested = self.seed_stale("old/deep/gonembs.md")
        mine = [self.dest / name for name in ("mine.md", "classes/mine.md", "notes/mine.md", "notes.txt")]
        for path in mine:
            path.parent.mkdir(exist_ok=True)
            path.write_text("mine", encoding="utf-8")
        code, out = self.build(force=True)
        self.assertIn("2 stale files pruned", out)
        self.assertFalse(stale.exists())
        self.assertFalse(nested.exists())
        self.assertFalse((self.dest / "old").exists())
        for path in mine:
            self.assertTrue(path.exists(), path)

    def test_prune_compares_names_casefolded(self):
        page = self.dest / "classes" / "FooMBS.md"
        page.parent.mkdir(parents=True)
        page.write_text("current", encoding="utf-8")
        self.assertEqual(mbsdocs.prune_stale(self.dest, {"classes/FooMBS.md"}, {"classes/foombs.md"}), 0)
        self.assertTrue(page.exists())

    def test_a_tampered_state_file_cannot_delete_outside_dest(self):
        self.build()
        outside = self.dir / "outside.md"
        outside.write_text("mine", encoding="utf-8")
        for name in ("../outside.md", "classes/../../outside.md", str(outside), "classes.tsv"):
            state = self.state()
            state["files"].append(name)
            (self.dest / mbsdocs.BUILD_STATE_NAME).write_text(json.dumps(state), encoding="utf-8")
        code, out = self.build(force=True)
        self.assertEqual(code, 0, out)
        self.assertNotIn("pruned", out)
        self.assertTrue(outside.exists())

    def test_a_malformed_state_file_is_ignored(self):
        self.build()
        for text in ("[]", "null", '{"files": 3}', '{"files": [1, null]}', "{"):
            with self.subTest(text):
                (self.dest / mbsdocs.BUILD_STATE_NAME).write_text(text, encoding="utf-8")
                code, out = self.build()
                self.assertEqual(code, 0, out)
                self.assertIn("Done.", out)

    def test_an_interrupted_build_is_not_current(self):
        self.build()
        stale = self.seed_stale()
        with mock.patch.object(mbsdocs.Build, "write_indexes", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.build(force=True)
        self.assertEqual(self.state()["inputs"], "")
        self.assertTrue(stale.exists())

        code, out = self.build()
        self.assertIn("Done.", out)
        self.assertFalse(stale.exists())

    def test_a_member_without_platform_columns_takes_them_from_its_class(self):
        for path in self.assets.glob("*.zip"):
            path.unlink()
        make_archive(self.assets, pages={**PAGES, "cocoatext-nsundomanagermbs-constgroup.html": SHORT_HEADER_PAGE})
        self.build()
        members = self.read("members.tsv").splitlines()
        header = members[0].split("\t")
        row = next(dict(zip(header, r.split("\t"))) for r in members if r.startswith("NSUndoManagerMBS.kGrouped\t"))
        self.assertEqual(
            (row["plugin"], row["since"], row["platforms"], row["targets"]),
            ("MBS MacCocoa Plugin", "13.2", "MI", "Desktop & iOS"),
        )

    def test_a_page_cut_off_mid_character_is_rewritten(self):
        self.build()
        page = self.dest / "classes" / "abaccountmbs.members.md"
        good = page.read_bytes()
        page.write_bytes(good[: good.index("·".encode("utf-8")) + 1])
        code, out = self.build(force=True)
        self.assertEqual(code, 0, out)
        self.assertEqual(page.read_bytes(), good)

    def test_class_named_member_stays_a_class(self):
        self.build()
        page = self.read("classes/nsundomanagermbs.md")
        self.assertTrue(page.startswith("---\nname: NSUndoManagerMBS\nkind: class\n"), page[:80])
        self.assertIn("\n# NSUndoManagerMBS class\n", page)
        self.assertIn("[undoMenuItemTitle](nsundomanagermbs.members.md#cocoatext-nsundomanagermbs-property-u1)", page)
        self.assertFalse((self.dest / "globals" / "class-nsundomanagermbs.md").exists())
        self.assertNotIn("../globals/class-", self.read("classes/abaccountmbs.md"))

    def test_constant_rows_cite_the_page_they_came_from(self):
        self.build()
        members = self.read("members.tsv").splitlines()
        header = members[0].split("\t")
        rows = {r.split("\t")[0]: dict(zip(header, r.split("\t"))) for r in members[1:]}
        self.assertEqual(rows["ABAccountMBS.kABArrayProperty"]["source"], "class-abaccountmbs-const.html")
        self.assertEqual(rows["NSUndoManagerMBS.kRedoLimit"]["source"], "class-nsundomanagermbs.html")
        self.assertEqual(rows["NSUndoManagerMBS.kUndoLimit"]["source"], "cocoatext-nsundomanagermbs-const.html#k1")

    def test_constant_appears_once_and_its_other_anchors_point_at_it(self):
        self.build()
        names = [r.split("\t")[0] for r in self.read("members.tsv").splitlines()]
        self.assertEqual(names.count("NSUndoManagerMBS.kUndoLimit"), 1)
        page = self.read("classes/nsundomanagermbs.md")
        self.assertEqual(page.count("[kUndoLimit]"), 1)
        self.assertIn("\nmembers: 3\n", page)
        members = self.read("classes/nsundomanagermbs.members.md")
        self.assertIn('<a id="cocoatext-nsundomanagermbs-const-k1"></a>\n<a id="cocoatext-nsundomanagermbs-constgroup-k9"></a>', members)
        self.assertNotIn('const-kundolimit', members)
        self.assertEqual(members.count("### NSUndoManagerMBS.kUndoLimit"), 1)

    def test_archive_with_no_class_pages_is_refused(self):
        for path in self.assets.glob("*.zip"):
            path.unlink()
        make_archive(self.assets, pages={"global-abortmbs.html": GLOBAL_PAGE, "index.html": HEAD + FOOT})
        code, out = self.build()
        self.assertEqual(code, 1)
        self.assertIn("yielded no class pages", out)
        self.assertFalse(self.dest.exists())

    def test_template_drift_is_reported(self):
        # Neither the badge word, the notice sentence, nor the pink style survives.
        pages = {
            name: html.replace("Deprecated", "Old").replace("This item is deprecated", "This item is old").replace("#FEE", "#EEE").replace("Superclass", "Parent")
            for name, html in PAGES.items()
        }
        for path in self.assets.glob("*.zip"):
            path.unlink()
        make_archive(self.assets, pages=pages, notes=None)
        code, out = self.build()
        self.assertEqual(code, 0, out)
        self.assertIn("no deprecated item was found", out)
        self.assertIn("no class names a superclass", out)
        self.assertIn("has no Release Notes.html", out)

    def test_empty_global_page_gets_no_file_and_no_links(self):
        pages = dict(PAGES)
        pages["global-emptymbs.html"] = HEAD + "<p>Nothing documented here.</p>" + FOOT
        pages["global-abortmbs.html"] = GLOBAL_PAGE.replace(
            "The abort function", 'See <a href="global-emptymbs.html">EmptyMBS</a>. The abort function'
        )
        for path in self.assets.glob("*.zip"):
            path.unlink()
        make_archive(self.assets, pages=pages)
        code, out = self.build()
        self.assertEqual(code, 0, out)
        self.assertIn("1 global or FAQ pages have no item block", out)
        self.assertFalse((self.dest / "globals" / "emptymbs.md").exists())
        self.assertIn("See EmptyMBS.", self.read("globals/abortmbs.md"))

    def test_missing_archive(self):
        for path in self.assets.glob("*.zip"):
            path.unlink()
        code, out = self.build()
        self.assertEqual(code, 1)
        self.assertIn("Run `sync` first", out)


if __name__ == "__main__":
    unittest.main()

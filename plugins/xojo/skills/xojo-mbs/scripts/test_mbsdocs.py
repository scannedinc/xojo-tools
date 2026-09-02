#!/usr/bin/env python3
"""Tests for mbsdocs.py (stdlib only, Python 3.9+).

What they pin:

- the download listing parser picks the largest release number, whatever
  the order of the links, and ignores other archives in the listing
- release numbers map to version labels (263 -> 26.3)
- page basenames classify into the families the build converts or skips
- archive validation rejects a zip without the documentation folder
- sync-state.json is rewritten on every successful check, so the weekly
  refresh gate in SKILL.md sees a fresh file even when nothing changed
- a full build of a small synthetic archive writes every page family, the
  indexes, and the build state, and a repeat build is a no-op; prune only
  removes generated pages the build no longer produces

Run:  python3 test_mbsdocs.py
"""
import argparse
import contextlib
import io
import json
import pathlib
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
    "classes-unsafe.html": UNSAFE_PAGE,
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


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)

    def test_usable_archive(self):
        self.assertTrue(mbsdocs.archive_is_usable(make_archive(self.dir)))

    def test_archive_without_documentation_folder(self):
        bad = self.dir / "MBS-Xojo-Plugins-docs263.zip"
        with zipfile.ZipFile(bad, "w") as zf:
            zf.writestr("MBS-Xojo-Plugins-docs263/README.txt", "nothing")
        self.assertFalse(mbsdocs.archive_is_usable(bad))
        (self.dir / "junk.zip").write_bytes(b"not a zip")
        self.assertFalse(mbsdocs.archive_is_usable(self.dir / "junk.zip"))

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


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.dir = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.dir)
        self.assets = self.dir / "assets"
        self.assets.mkdir()
        self.dest = self.dir / "refs"
        make_archive(self.assets)

    def build(self, **overrides):
        args = argparse.Namespace(source=self.assets, dest=self.dest, force=False, no_examples=False)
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
        self.assertIn("Addressbook\t1\t1\ttopics/addressbook.md", self.read("topics.tsv"))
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

    def test_stale_pages_are_pruned(self):
        self.build()
        stale = self.dest / "classes" / "gonembs.md"
        stale.write_text("old", encoding="utf-8")
        keep = self.dest / "notes.txt"
        keep.write_text("mine", encoding="utf-8")
        code, out = self.build(force=True)
        self.assertFalse(stale.exists())
        self.assertTrue(keep.exists())
        self.assertIn("1 stale files pruned", out)

    def test_missing_archive(self):
        for path in self.assets.glob("*.zip"):
            path.unlink()
        code, out = self.build()
        self.assertEqual(code, 1)
        self.assertIn("Run `sync` first", out)


if __name__ == "__main__":
    unittest.main()

#!/usr/bin/env python3
"""Tests for mbsconvert.py (stdlib only, Python 3.9+).

What they pin:

- decode() honors the page's own charset and defaults to Mac Roman
- the tree builder closes <p>, <li>, <tr> and <td> implicitly the way this
  HTML relies on, and keeps nested <a> elements (delegate titles nest them)
- a member block yields its owner, anchor, title, header table, badges,
  deprecation replacement, and body
- a class page yields its name, flags, superclass, member references with
  their one-line summaries, constant pages, and cross-reference sections
- constant tables and constant-group pages parse
- the resolver rewrites member, constant, delegate, plugin-part, and site
  links, drops links to pages that have no local file, and produces
  relative paths
- the renderer turns example code, lists, and tables into Markdown

Run:  python3 test_mbsconvert.py
"""
import unittest

import mbsconvert as mc

HEAD = (
    '<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 3.2 Frameset//EN" >\n<HTML><HEAD>'
    '<meta http-equiv="content-type" content="text/html; charset=x-mac-roman">'
    "</head><BODY BGCOLOR=\"#FFFFFF\">\n<H2 lang=\"en\">Documentation</h2>\n"
    "<p>The list of the <a href=\"themes.html\">topics</a>.</p>\n"
    '<p id=PlatformChooserMBS>Platforms to show: <a class="isA" href="javascript:all();">All</a></p>\n'
)
FOOT = "\n<!-- Ende Content-->\n<br><div id=askquestion>Ask</div>\n</BODY>\n</HTML>\n"

HEADER_TABLE = """
<table cellpadding=3 width="100%" class=FunctionHeaderTable>
<tr>
<td class=grau>Type</td><td class=grau>Topic</td><td class=grau>Plugin</td><td class=grau>Version</td>
<td class=grau translate=no>macOS</td><td class=grau translate=no>Windows</td>
<td class=grau translate=no>Linux</td><td class=grau translate=no>iOS</td><td class=grau>Targets</td>
</tr>
<tr>
<td class=grau>{type}</td>
<td class=grau><A href="topic-addressbook.html" translate="no">Addressbook</A></td>
<td class=grau><a href="plugins-mbsmaccocoaplugin.html">MBS MacCocoa Plugin</a></td>
<td class=grau><a href="newinversion150.shtml" class=version>15.0</a></td>
<td class=grau>&#9989; Yes</td><td class=grau>&#10060; No</td><td class=grau>&#10060; No</td><td class=grau>&#9989; Yes</td>
<td class=grau>Desktop &amp; iOS</td>
</tr>
</table>
"""

CLASS_PAGE = HEAD + """
<H3>ABAccountMBS class &nbsp; <b style="color: #8B0000"> Deprecated </b></H3>
<P>Superclass: <A href="class-abrecordmbs.html">ABRecordMBS</A></p>
<div class="M">
""" + HEADER_TABLE.format(type="class") + """
<DIV style="width: 300px; float: right; background-color: #FEE;">
This item is deprecated and should no longer be used.
You can use <A href="class-cncontainermbs.html">CNContainerMBS</A> class instead.
</DIV>
The class for an addressbook account.<BR>
<fieldset class=CodeExample translate="no"><legend>Example</legend>
<pre>
<span style="color: #0000FF;">Var</span> a <span style="color: #0000FF;">as</span> <span style="color: #0000FF;">new</span> <A href="class-abaddressbookmbs.html">ABAddressBookMBS</A><br />MsgBox a.Name</span>
</pre>
</fieldset>
<p>
This is an abstract class. You can&#39;t create an instance.<BR>
</p>
</div>
<ul>
<LI>2 properties<UL>
<li class="M">property <A href="addressbook-abaccountmbs-property.html#b1" title="The base URL for this account.">BaseURL</A> as String</li>
<li class="M">property <A href="addressbook-abaccountmbs-property.html#n1" title="Name of account.">Name</A> as String</li>
</UL></LI>
<li class="M">method <A href="addressbook-abaccountmbs-method.html#c1" title="The private constructor.">Constructor</A> &nbsp; <b style="color: #8B0000"> Private </b></li>
<li class="M">delegate <A href="delegate-abaccountmbs-donembs.html#d1" title="Called when done.">DoneMBS</A>(ok as boolean)</li>
<LI><a href="class-abaccountmbs-const.html">3 constants</A></LI>
</ul>
<h4>Superclass <A href="class-abrecordmbs.html">ABRecordMBS</A></h4>
<ul>
<LI>1 properties<UL></UL></LI>
</ul>
<h4>Sub classes:</h4><ul>
<li class="M"><A href="class-abgroupmbs.html">class ABGroupMBS</A></li>
</ul>
<h4>Blog Entries</h4>
<ul>
<li><a href="https://www.mbsplugins.de/archive/x">Saying goodbye</a></li>
</ul>
<p>The items on this page are in the following plugins: <a href="plugins-mbsmaccocoaplugin.html">MBS MacCocoa Plugin</a>.</p>
<br clear=all><p><a href="class-abaddressbookmbs.html">ABAddressBookMBS</a></p>
""" + FOOT

PROPERTY_PAGE = HEAD + """
<p>Back to <A href="class-abaccountmbs.html">ABAccountMBS</a> class.  </p>
<div class="M">
<p class=ItemTitle><b><a href="class-abaccountmbs.html">ABAccountMBS</a>.<A name="b1">BaseURL as String</A></b></p>
""" + HEADER_TABLE.format(type="property") + """
The base URL for this account.<BR>
<p>
(Read only property)<BR>
</p>
</div>
<div class="M">
<p class=ItemTitle><b><a href="class-abaccountmbs.html">ABAccountMBS</a>.<A name="n1">Name as String</A></b> &nbsp; <b style="color: #8B0000"> Deprecated </b></p>
""" + HEADER_TABLE.format(type="property") + """
<DIV style="background-color: #FEE;">
This item is deprecated and should no longer be used.
You can use Identifier instead.
</DIV>
Name of account.<BR>
<h4>Some examples using this property:</h4>
<ul translate="no">
<li><A href="example-maccocoa-addressbook-groupsforaccountstest.html">/MacCocoa/Addressbook/GroupsForAccounts Test</A></li>
</ul>
</div>
<p>The items on this page are in the following plugins: <a href="plugins-mbsmaccocoaplugin.html">MBS MacCocoa Plugin</a>.</p>
""" + FOOT

CONSTGROUP_PAGE = HEAD + """
<p>Back to <A href="class-cmtimembs.html">CMTimeMBS</a> class.  </p>
<H3>Rounding Methods</H3>
<div class="M">
<p class=ItemTitle><b><a href="class-cmtimembs.html">CMTimeMBS</a>.<A name="k7">kCMTimeRoundingMethod_Default = 1</A></b></p>
<table cellpadding=3 width="100%" class=FunctionHeaderTable>
<tr><td class=grau>Type</td><td class=grau>Topic</td><td class=grau>Plugin</td><td class=grau>Version</td></tr>
<tr><td class=grau>const</td><td class=grau><A href="topic-avfoundation.html">AVFoundation</A></td>
<td class=grau><a href="plugins-mbsavfoundationplugin.html">MBS AVFoundation Plugin</a></td><td class=grau>13.2</td></tr>
</table>
One of constants used to specify the rounding method.<BR>
</div>
""" + FOOT

CONST_PAGE = HEAD + """
<H3><A href="class-abaccountmbs.html">ABAccountMBS</a> constants</H3>
<h3 lang="en">Constants</h3>
<table cellpadding=2 cellspacing=2>
<tr><th>Constant</th><th>Value</th><th>Description</th></tr>
<tr class="M">
<td valign=top>
kABArrayProperty
</td>
<td valign=top align=Right> 5</td>
<td valign=top>
One of the property type constants.
Array object.<BR>
</td>
</tr>
<tr class="M">
<td valign=top>
kABNoValue
</td>
<td valign=top align=Right> 0</td>
<td valign=top>
</td>
</tr>
</table>
""" + FOOT


class DecodeTests(unittest.TestCase):
    def test_declared_charset_wins(self):
        utf8 = b'<meta charset="utf-8"><p>caf\xc3\xa9</p>'
        self.assertIn("café", mc.decode(utf8))

    def test_mac_roman_by_default(self):
        # 0x8E is e-acute in Mac Roman.
        self.assertIn("café", mc.decode(b"<p>caf\x8e</p>"))

    def test_unknown_charset_falls_back(self):
        self.assertIn("café", mc.decode(b'<meta charset="x-nonsense"><p>caf\x8e</p>'))


class TreeBuilderTests(unittest.TestCase):
    def test_implicit_paragraph_and_list_item_closes(self):
        root = mc.parse_html("<body><p>one<p>two<ul><li>a<li>b</ul><p>three</body>")
        body = root.find("body")
        tags = [c.tag for c in body.elements()]
        self.assertEqual(tags, ["p", "p", "ul", "p"])
        items = body.find("ul").elements("li")
        self.assertEqual([mc.text_of(i) for i in items], ["a", "b"])

    def test_table_rows_and_cells_close_implicitly(self):
        root = mc.parse_html("<table><tr><td>a<td>b<tr><td>c</table>")
        rows = root.find("table").find_all("tr")
        self.assertEqual(len(rows), 2)
        self.assertEqual([mc.text_of(c) for c in rows[0].elements("td")], ["a", "b"])

    def test_nested_anchors_survive(self):
        root = mc.parse_html('<b><A name="c1"><A href="x.html">Name</A>(x)</A></b>')
        outer = root.find("a", name="c1")
        self.assertIsNotNone(outer)
        self.assertEqual(mc.text_of(outer), "Name(x)")
        self.assertIsNotNone(outer.find("a"))

    def test_comment_and_br(self):
        root = mc.parse_html("<p>a<BR>b</p><!-- Ende Content -->")
        self.assertEqual(mc.text_of(root.find("p")), "a\nb")
        self.assertEqual(root.elements(mc.COMMENT)[0].children, [" Ende Content "])


class BlockTests(unittest.TestCase):
    def setUp(self):
        self.items = mc.parse_blocks("addressbook-abaccountmbs-property", mc.parse_html(PROPERTY_PAGE))

    def test_two_blocks_with_anchors_and_owner(self):
        self.assertEqual([i.anchor for i in self.items], ["b1", "n1"])
        self.assertEqual(self.items[0].owner_href, "class-abaccountmbs")
        self.assertEqual(self.items[0].owner_name, "ABAccountMBS")

    def test_title_name_signature_kind(self):
        item = self.items[0]
        self.assertEqual(item.title, "BaseURL as String")
        self.assertEqual(item.name, "BaseURL")
        self.assertEqual(item.kind, "property")

    def test_header_table(self):
        header = self.items[0].header
        self.assertEqual(header.topic, "Addressbook")
        self.assertEqual(header.topic_href, "topic-addressbook.html")
        self.assertEqual(header.plugin, "MBS MacCocoa Plugin")
        self.assertEqual(header.since, "15.0")
        self.assertEqual(header.platforms, "MI")
        self.assertEqual(header.targets, "Desktop & iOS")

    def test_deprecation_badge_and_replacement(self):
        item = self.items[1]
        self.assertIn("deprecated", item.flags)
        self.assertEqual(item.replacement, "Identifier")
        self.assertNotIn("deprecated", self.items[0].flags)

    def test_body_excludes_header_and_notice(self):
        body_text = mc.squash(mc.text_of(self.items[1].body))
        self.assertTrue(body_text.startswith("Name of account."))
        self.assertNotIn("Type Topic Plugin", body_text)
        self.assertNotIn("should no longer be used", body_text)

    def test_owner_of_reads_back_link(self):
        self.assertEqual(mc.owner_of(PROPERTY_PAGE.encode("mac_roman")), "class-abaccountmbs")
        self.assertEqual(mc.owner_of(b"<p>nothing</p>"), "")

    def test_constgroup_page_groups(self):
        items = mc.parse_blocks("avfoundation-cmtimembs-constgroup", mc.parse_html(CONSTGROUP_PAGE))
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].group, "Rounding Methods")
        self.assertEqual(items[0].name, "kCMTimeRoundingMethod_Default")
        self.assertEqual(items[0].title, "kCMTimeRoundingMethod_Default = 1")
        self.assertEqual(items[0].kind, "const")
        self.assertEqual(items[0].header.platforms, "")


class ClassPageTests(unittest.TestCase):
    def setUp(self):
        self.page = mc.parse_class_page("class-abaccountmbs", mc.parse_html(CLASS_PAGE))

    def test_name_family_flags(self):
        self.assertEqual(self.page.name, "ABAccountMBS")
        self.assertEqual(self.page.family, "class")
        self.assertIn("deprecated", self.page.flags)
        self.assertIn("abstract", self.page.flags)
        self.assertFalse(self.page.extension)

    def test_superclass_and_subclasses(self):
        self.assertEqual(self.page.superclass, "ABRecordMBS")
        self.assertEqual(self.page.superclass_href, "class-abrecordmbs")
        self.assertEqual(self.page.subclasses, [("class ABGroupMBS", "class-abgroupmbs", 0)])

    def test_item_and_replacement(self):
        self.assertEqual(self.page.item.kind, "class")
        self.assertEqual(self.page.item.replacement, "CNContainerMBS")
        self.assertEqual(self.page.item.header.since, "15.0")

    def test_member_references(self):
        refs = self.page.members
        self.assertEqual([r.name for r in refs], ["BaseURL", "Name", "Constructor", "DoneMBS"])
        self.assertEqual(refs[0].kind, "property")
        self.assertEqual(refs[0].page, "addressbook-abaccountmbs-property")
        self.assertEqual(refs[0].anchor, "b1")
        self.assertEqual(refs[0].summary, "The base URL for this account.")
        self.assertEqual(refs[2].flags, ["private"])
        self.assertEqual(refs[3].kind, "delegate")
        self.assertEqual(refs[3].page, "delegate-abaccountmbs-donembs")

    def test_constant_page_and_sections(self):
        self.assertEqual(self.page.const_pages, ["class-abaccountmbs-const"])
        self.assertEqual([title for title, _ in self.page.sections], ["Blog Entries"])

    def test_module_title(self):
        html = HEAD + "<H3>The module SortMBS</H3><B><A href=\"module-sortmbs.html#m1\">module SortMBS</A></B>" + FOOT
        page = mc.parse_class_page("module-sortmbs", mc.parse_html(html))
        self.assertEqual(page.name, "SortMBS")
        self.assertEqual(page.family, "module")

    def test_extension_class_has_no_plugin(self):
        html = HEAD + (
            '<H3>FolderItem class</H3><div class="WLM"><table class=FunctionHeaderTable>'
            "<tr><td>Type</td><td>Topic</td></tr><tr><td>class</td><td><A href=\"topic-files.html\">Files</A></td></tr>"
            "</table>One of Xojo's base classes.<BR></div>"
        ) + FOOT
        page = mc.parse_class_page("class-folderitem", mc.parse_html(html))
        self.assertTrue(page.extension)
        self.assertEqual(page.item.header.topic, "Files")
        self.assertEqual(page.item.header.labels, ("Type", "Topic"))

    def test_empty_plugin_cell_is_not_an_extension(self):
        html = HEAD + (
            '<H3>FooMBS class &nbsp; <b style="color: #00008B"> New in 26.3 </b></H3><div class="WLM"><table class=FunctionHeaderTable>'
            "<tr><td>Type</td><td>Plugin</td></tr><tr><td>class</td><td></td></tr>"
            "</table>A class.<BR></div>"
        ) + FOOT
        page = mc.parse_class_page("class-foombs", mc.parse_html(html))
        self.assertFalse(page.extension)
        self.assertEqual(page.name, "FooMBS")
        self.assertEqual(page.flags, [])

    def test_badges_and_notice_by_content(self):
        p = mc.parse_html("<p><b>Deprecated</b> <b>New in 26.2</b> <b>Other</b></p>").find("p")
        self.assertEqual(mc.badges(p), ["deprecated"])
        self.assertEqual([mc.is_badge(b) for b in p.elements("b")], [True, True, False])
        div = mc.parse_html("<div>This item is deprecated and should no longer be used. Use FooMBS class instead.</div>").find("div")
        self.assertTrue(mc.is_deprecation_div(div))
        self.assertEqual(mc.parse_deprecation(div)[0], "FooMBS")
        div = mc.parse_html("<div>This item is deprecated and should no longer be used. You can use the non ANSI function instead.</div>").find("div")
        self.assertEqual(mc.parse_deprecation(div)[0], "the non ANSI function")
        self.assertFalse(mc.is_deprecation_div(mc.parse_html("<div>Plain prose.</div>").find("div")))

    def test_owner_of_accepts_a_quoted_title_class(self):
        data = b'<p class="ItemTitle"><b><a href="class-foombs.html">FooMBS</a>.<A name="a1">Bar</A></b></p>'
        self.assertEqual(mc.owner_of(data), "class-foombs")


class ConstTableTests(unittest.TestCase):
    def test_a_table_inside_a_description_adds_no_rows(self):
        root = mc.parse_html(
            "<table><tr><th>Constant</th><th>Value</th><th>Description</th></tr>"
            "<tr><td>kFormat</td><td>44</td><td><table><tr><td>currency: $</td><td>5,000.00</td></tr></table></td></tr>"
            "<tr><td>kNext</td><td>45</td><td>Next.</td></tr></table>"
        )
        rows = mc.parse_const_table(root.find("table"))
        self.assertEqual([(r.name, r.value) for r in rows], [("kFormat", "44"), ("kNext", "45")])
        self.assertIn("5,000.00", mc.text_of(rows[0].description_nodes))

    def test_rows(self):
        rows = mc.parse_const_page("class-abaccountmbs-const", mc.parse_html(CONST_PAGE))
        self.assertEqual([(r.name, r.value) for r in rows], [("kABArrayProperty", "5"), ("kABNoValue", "0")])
        self.assertEqual(mc.first_sentence(mc.text_of(rows[0].description_nodes)), "One of the property type constants.")
        self.assertEqual(mc.text_of(rows[1].description_nodes).strip(), "")


class ResolverTests(unittest.TestCase):
    def setUp(self):
        pages = {
            "class-abaccountmbs": "classes/abaccountmbs.md",
            "topic-addressbook": "topics/addressbook.md",
            "plugins-mbsmaccocoaplugin": "plugins/mbsmaccocoaplugin.md",
            "global-abortmbs": "globals/abortmbs.md",
        }
        owners = {"addressbook-abaccountmbs-property": "class-abaccountmbs"}
        self.resolver = mc.Resolver(pages, owners, {"pluginpart-abaddressbook": "plugins-mbsmaccocoaplugin"})
        self.resolver.site_url = "https://www.monkeybreadsoftware.net/"
        self.resolver.aliases["delegate-abaccountmbs-donembs"] = ("classes/abaccountmbs.members.md", "addressbook-abaccountmbs-delegate-d1")

    def test_page_links(self):
        self.assertEqual(self.resolver.target("class-abaccountmbs.html", "classes"), "abaccountmbs.md")
        self.assertEqual(self.resolver.target("topic-addressbook.html", "classes"), "../topics/addressbook.md")
        self.assertEqual(self.resolver.target("global-abortmbs.html#a1", ""), "globals/abortmbs.md#a1")
        # A class page has no anchors of its own, so the fragment is dropped.
        self.assertEqual(self.resolver.target("class-abaccountmbs.html#c1", "classes"), "abaccountmbs.md")

    def test_member_link_lands_on_qualified_anchor(self):
        self.assertEqual(
            self.resolver.target("addressbook-abaccountmbs-property.html#b1", "classes"),
            "abaccountmbs.members.md#addressbook-abaccountmbs-property-b1",
        )
        self.assertEqual(
            self.resolver.target("Addressbook-ABAccountMBS-property.html#b1", "topics"),
            "../classes/abaccountmbs.members.md#addressbook-abaccountmbs-property-b1",
        )

    def test_constant_page_and_shared_methods_page(self):
        self.assertEqual(self.resolver.target("class-abaccountmbs-const.html", "classes"), "abaccountmbs.members.md#constants")
        self.assertEqual(self.resolver.target("class-abaccountmbs-sharedmethods.html", "classes"), "abaccountmbs.md")

    def test_alias_part_and_site_links(self):
        self.assertEqual(
            self.resolver.target("delegate-abaccountmbs-donembs.html", "classes"),
            "abaccountmbs.members.md#addressbook-abaccountmbs-delegate-d1",
        )
        self.assertEqual(self.resolver.target("pluginpart-abaddressbook.html", ""), "plugins/mbsmaccocoaplugin.md#pluginpart-abaddressbook")
        self.assertEqual(self.resolver.target("https://www.monkeybreadsoftware.net/class-abaccountmbs.shtml", ""), "classes/abaccountmbs.md")

    def test_external_and_missing(self):
        self.assertEqual(self.resolver.target("https://example.com/x", ""), "https://example.com/x")
        self.assertIsNone(self.resolver.target("topic-nowhere.html", ""))
        self.assertEqual(self.resolver.unresolved, {"topic": 1})
        self.assertIsNone(self.resolver.target("newinversion150.shtml", ""))

    def test_relative(self):
        self.assertEqual(mc.relative("classes/x.md", "classes"), "x.md")
        self.assertEqual(mc.relative("classes/x.md", "topics"), "../classes/x.md")
        self.assertEqual(mc.relative("release-notes.md", "classes"), "../release-notes.md")
        self.assertEqual(mc.relative("classes/x.md", ""), "classes/x.md")


class RendererTests(unittest.TestCase):
    def setUp(self):
        self.renderer = mc.Renderer(mc.Resolver({"class-abaddressbookmbs": "classes/abaddressbookmbs.md"}, {}))

    def test_example_code_block_keeps_lines_and_drops_markup(self):
        page = mc.parse_class_page("class-abaccountmbs", mc.parse_html(CLASS_PAGE))
        text = "\n".join(self.renderer.blocks(page.item.body, "classes"))
        self.assertIn("**Example**", text)
        self.assertIn("```xojo\nVar a as new ABAddressBookMBS\nMsgBox a.Name\n```", text)
        self.assertIn("The class for an addressbook account.", text)
        self.assertIn("[ABAddressBookMBS](abaddressbookmbs.md)", "\n".join(self.renderer.blocks(
            mc.parse_html('<a href="class-abaddressbookmbs.html">ABAddressBookMBS</a>').children, "classes")))

    def test_lists_and_tables(self):
        root = mc.parse_html("<ul><li>one<ul><li>two</li></ul></li></ul><table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>x|y</td></tr></table>")
        lines = self.renderer.blocks(root.children, "")
        self.assertIn("- one", lines)
        self.assertIn("  - two", lines)
        self.assertIn("| A | B |", lines)
        self.assertIn("| 1 | x\\|y |", lines)

    def test_meta_line_and_deprecation(self):
        header = mc.Header(type="property", topic="Files", since="19.5", platforms="MWLI", targets="All")
        line = self.renderer.meta_line(header, "property", ["read-only", "deprecated"], "classes")
        self.assertEqual(line, "*property · Topic: Files · Since: 19.5 · Platforms: macOS, Windows, Linux, iOS · Targets: All · Flags: read-only*")
        self.assertEqual(self.renderer.deprecation_lines(["deprecated"], ["Use X instead."], ""), ["**Deprecated.** Use X instead.", ""])
        self.assertEqual(self.renderer.deprecation_lines([], [], ""), [])

    def test_frontmatter(self):
        self.assertEqual(mc.yaml_scalar("CURLSMBS"), "CURLSMBS")
        self.assertEqual(mc.yaml_scalar("9.8"), '"9.8"')
        self.assertEqual(mc.yaml_scalar("No"), '"No"')
        self.assertEqual(mc.yaml_scalar("Desktop, Console & Web"), '"Desktop, Console & Web"')
        self.assertEqual(mc.yaml_scalar('say "hi"'), '"say \\"hi\\""')
        self.assertEqual(mc.platform_names("IM"), ["macOS", "iOS"])
        lines = mc.frontmatter([
            ("name", "X"), ("since", "9.8"), ("platforms", mc.platform_names("MW")), ("flags", []),
            ("replacement", ""), ("members", 0), ("targets", "All"),
        ])
        self.assertEqual(lines, ["---", "name: X", 'since: "9.8"', "platforms: [macOS, Windows]", "members: 0", "targets: All", "---", ""])

    def test_normalize_kind_and_first_sentence(self):
        self.assertEqual(mc.normalize_kind("shared method"), ("method", ["shared"]))
        self.assertEqual(mc.normalize_kind("const"), ("constant", []))
        self.assertEqual(mc.normalize_kind("global method"), ("global", []))
        self.assertEqual(mc.first_sentence("Reads e.g. 10.5 units. Then more."), "Reads e.g. 10.5 units.")
        self.assertEqual(mc.first_sentence("No period here"), "No period here")
        # An abbreviation's period is not a sentence end, whatever follows it.
        self.assertEqual(
            mc.first_sentence('The media type of the media data, e.g. "video/mp4". More.'),
            'The media type of the media data, e.g. "video/mp4".',
        )
        self.assertEqual(mc.first_sentence("Returns the count, i.e. The number of items. More."), "Returns the count, i.e. The number of items.")
        self.assertEqual(mc.first_sentence("Sizes, dates etc. Also more."), "Sizes, dates etc.")


class LayoutTests(unittest.TestCase):
    """Layouts that an audit against the whole archive found."""

    TABLE = (
        "<table><tr><th>Constant</th><th>Value</th><th>Description</th></tr>"
        "<tr class=M><td>kAccent2, </td><td> 26</td><td></td></tr>"
        "<tr class=M><td></td><td>DES1 1</td><td>DES1</td></tr></table>"
    )

    def test_constant_names_with_a_comma_or_in_the_value_cell(self):
        rows = mc.parse_const_table(mc.parse_html(self.TABLE).find("table"))
        self.assertEqual([(r.name, r.value) for r in rows], [("kAccent2", "26"), ("DES1", "1")])

    def test_constants_know_the_heading_above_their_table(self):
        html = f"<body><h3>FooMBS constants</h3><h3>Styles</h3>{self.TABLE}<h3>Constants</h3>{self.TABLE}</body>"
        rows = mc.parse_const_page("class-foombs-const", mc.parse_html(html))
        self.assertEqual([r.group for r in rows], ["Styles", "Styles", "", ""])

    def test_subclass_of_an_abstract_class_is_abstract(self):
        for sentence in ("This is an abstract class.", "This is a subclass of an abstract class."):
            self.assertRegex(sentence, mc.ABSTRACT)

    def test_nested_subclasses_keep_their_depth(self):
        html = "<ul><li><a href='class-a.html'>A</a><ul><li><a href='class-b.html'>B</a></li></ul></li></ul>"
        links = mc.link_list(mc.parse_html(html).find("ul"))
        self.assertEqual(links, [("A", "class-a", 0), ("B", "class-b", 1)])

    def test_plugin_faq_list_outside_any_list(self):
        html = "<body><h3>The plugin X:</h3><li>FAQ <ul><li><a href='faq-a.html'>A?</a></li></ul></li></body>"
        page = mc.parse_plugin_page("plugins-x", mc.parse_html(html))
        self.assertEqual([label for label, _ in page.sections], ["FAQ"])

    def test_topic_release_notes(self):
        html = "<body><h3>T</h3><p>About.</p><ul><li>Classes</li></ul><h4>Release notes</h4><ul><li>Version 1</li></ul></body>"
        page = mc.parse_topic_page("topic-t", mc.parse_html(html))
        self.assertEqual([label for label, _ in page.sections], ["Release notes"])
        self.assertEqual(mc.text_of(page.description_nodes), "About.")

    def test_example_notes_are_kept(self):
        html = '<body><div class="RB_Code">Class A</div><div class="RB_Note">Note "N"<div class="RB_Comment">Text</div></div></body>'
        page = mc.parse_example_page("example-a", mc.parse_html(html))
        self.assertEqual(page.code, ["Class A", 'Note "N"Text'])

    def test_a_stale_anchor_lands_on_the_only_member_or_the_page(self):
        resolver = mc.Resolver({"class-a": "classes/a.md"}, {"t-a-method": "class-a", "a-one": "class-a"})
        resolver.anchors = {"a-one": ["o1"], "t-a-method": ["m1", "m2"]}
        self.assertEqual(resolver.target("a-one.html#5", "classes"), "a.members.md#a-one-o1")
        self.assertEqual(resolver.target("t-a-method.html#9", "classes"), "a.members.md")
        self.assertEqual(resolver.target("t-a-method.html#m2", "classes"), "a.members.md#t-a-method-m2")


if __name__ == "__main__":
    unittest.main()

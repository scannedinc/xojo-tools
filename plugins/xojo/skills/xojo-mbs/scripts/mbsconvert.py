"""Convert the MBS Xojo Plugins HTML documentation into agent-readable Markdown.

The documentation is one flat folder of template-generated pages. Every
documented item, whether a class, a member, or a global function, is one
`<div class="PLATFORMS">` block with the same header table:

    Type | Topic | Plugin | Version | macOS | Windows | Linux | iOS | Targets

followed by an optional deprecation notice, a description, example code, and
cross-reference sections. A class page carries that block for the class plus
a list of its members, each a link into a member page (`<topic>-<class>-<kind>.html`)
where the member's own block sits under an anchor.

This module parses those pages into plain records and renders Markdown. The
build orchestration (which pages to read, where to write) is in mbsdocs.py.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Iterable

# --------------------------------------------------------------------------
# Decoding
# --------------------------------------------------------------------------

CHARSET = re.compile(rb"charset=[\"']?([A-Za-z0-9_-]+)", re.I)
CODECS = {
    "x-mac-roman": "mac_roman",
    "macintosh": "mac_roman",
    "mac-roman": "mac_roman",
    "iso-8859-1": "latin-1",
    "us-ascii": "ascii",
    "cp1252": "cp1252",
    "windows-1252": "cp1252",
    "cp932": "cp932",
    "shift_jis": "cp932",
    "utf-8": "utf-8",
}
DEFAULT_CODEC = "mac_roman"


def decode(data: bytes) -> str:
    """Decode a page by its own charset declaration; nearly all are Mac Roman."""
    match = CHARSET.search(data[:4096])
    codec = DEFAULT_CODEC
    if match:
        codec = CODECS.get(match.group(1).decode("ascii", "replace").lower(), DEFAULT_CODEC)
    try:
        return data.decode(codec, errors="replace")
    except LookupError:
        return data.decode(DEFAULT_CODEC, errors="replace")


# --------------------------------------------------------------------------
# A small HTML tree
# --------------------------------------------------------------------------

VOID = frozenset(
    {"br", "img", "meta", "link", "hr", "input", "area", "base", "col", "param", "wbr"}
)
# Opening one of these implicitly closes an open paragraph.
CLOSES_P = frozenset(
    {"p", "div", "ul", "ol", "li", "table", "tr", "td", "th", "pre", "fieldset",
     "hr", "h1", "h2", "h3", "h4", "h5", "h6", "dl", "blockquote", "center"}
)
# An implicit close never crosses one of these; they contain the element.
CONTAINERS = frozenset(
    {"body", "div", "li", "td", "th", "fieldset", "ul", "ol", "table", "tr", "pre"}
)
# Where an implicit or explicit close of each tag stops, built once.
STOPS = {tag: CONTAINERS - {tag} for tag in ("p", "li", "td", "th", "tr", "a", "b", "i", "span", "font")}
LIST_STOPS = frozenset({"ul", "ol", "body"})
ROW_STOPS = frozenset({"table", "body"})
CELL_STOPS = frozenset({"tr", "table", "body"})
NO_STOPS = frozenset()
COMMENT = "#comment"


class Node:
    __slots__ = ("tag", "attrs", "children")

    def __init__(self, tag: str, attrs: dict[str, str] | None = None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children: list = []  # Node | str

    def __repr__(self) -> str:  # pragma: no cover (debugging aid)
        return f"<{self.tag} {self.attrs} {len(self.children)} children>"

    def elements(self, tag: str | None = None) -> list["Node"]:
        """Direct element children, optionally of one tag."""
        return [c for c in self.children if isinstance(c, Node) and (tag is None or c.tag == tag)]

    def find(self, tag: str, **attrs: str) -> "Node | None":
        """First descendant with this tag whose attributes contain `attrs`."""
        for node in self.walk():
            if node.tag == tag and all(node.attrs.get(k) == v for k, v in attrs.items()):
                return node
        return None

    def find_all(self, tag: str) -> list["Node"]:
        return [n for n in self.walk() if n.tag == tag]

    def walk(self) -> Iterable["Node"]:
        stack = list(reversed(self.children))
        while stack:
            node = stack.pop()
            if isinstance(node, Node):
                yield node
                stack.extend(reversed(node.children))


def text_of(node) -> str:
    """Plain text of a node or a list of nodes; <br> becomes a newline."""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(text_of(n) for n in node)
    if node.tag == "br":
        return "\n"
    if node.tag in ("script", "style", COMMENT):
        return ""
    return "".join(text_of(c) for c in node.children)


def squash(text: str) -> str:
    return " ".join(text.split())


class TreeBuilder(HTMLParser):
    """Build a Node tree from tag soup with the implicit closes this HTML needs."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("#root")
        self.stack = [self.root]

    def _pop_to(self, tag: str, stop: frozenset) -> bool:
        """Pop through the nearest open `tag`, unless a `stop` container is nearer."""
        for index in range(len(self.stack) - 1, 0, -1):
            open_tag = self.stack[index].tag
            if open_tag == tag:
                del self.stack[index:]
                return True
            if open_tag in stop:
                return False
        return False

    def handle_starttag(self, tag, attrs):
        attrs_dict = {}
        for key, value in attrs:
            attrs_dict[key.lower()] = value if value is not None else ""
        if tag in CLOSES_P:
            self._pop_to("p", STOPS["p"])
        if tag == "li":
            self._pop_to("li", LIST_STOPS)
        elif tag == "tr":
            self._pop_to("tr", ROW_STOPS)
        elif tag in ("td", "th"):
            self._pop_to("td", CELL_STOPS) or self._pop_to("th", CELL_STOPS)
        node = Node(tag, attrs_dict)
        self.stack[-1].children.append(node)
        if tag not in VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.stack.pop()

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        if tag in STOPS:
            self._pop_to(tag, STOPS[tag])
        else:
            self._pop_to(tag, NO_STOPS)

    def handle_data(self, data):
        if data:
            self.stack[-1].children.append(data)

    def handle_comment(self, data):
        node = Node(COMMENT)
        node.children.append(data)
        self.stack[-1].children.append(node)


def parse_html(text: str) -> Node:
    builder = TreeBuilder()
    builder.feed(text)
    builder.close()
    return builder.root


# --------------------------------------------------------------------------
# Page anatomy
# --------------------------------------------------------------------------

PLATFORM_LETTERS = (("macOS", "M"), ("Windows", "W"), ("Linux", "L"), ("iOS", "I"))
PLATFORM_NAMES = {"M": "macOS", "W": "Windows", "L": "Linux", "I": "iOS"}

YAML_BARE = re.compile(r"^[A-Za-z][A-Za-z0-9 _./()&+-]*$")
YAML_WORDS = {"true", "false", "yes", "no", "on", "off", "null", "y", "n"}


def platform_names(letters: str) -> list[str]:
    """Full platform names, in MWLI order, for a string of platform letters."""
    return [PLATFORM_NAMES[l] for l in "MWLI" if l in letters]


def yaml_scalar(value: str) -> str:
    """A YAML scalar for one string: bare when unambiguous, quoted otherwise."""
    if YAML_BARE.match(value) and value.lower() not in YAML_WORDS and not value.endswith(" "):
        return value
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def frontmatter(fields: Iterable[tuple[str, object]]) -> list[str]:
    """YAML frontmatter lines. Empty values are left out; lists become flow sequences."""
    lines = ["---"]
    for key, value in fields:
        if value is None or value == "" or value == []:
            continue
        if isinstance(value, (list, tuple)):
            lines.append(f"{key}: [" + ", ".join(yaml_scalar(str(v)) for v in value) + "]")
        elif isinstance(value, int):
            lines.append(f"{key}: {value}")
        else:
            lines.append(f"{key}: {yaml_scalar(str(value))}")
    lines += ["---", ""]
    return lines
BADGE_STYLE = "8b0000"
BADGE_WORDS = ("deprecated", "private")
DEPRECATION_STYLE = "#fee"
# "use X class instead" names X; "use the non ANSI function instead" is a
# phrase, so the kind word is dropped only after a lone identifier.
REPLACEMENT = re.compile(
    r"\b(?:use|try)\s+(?:([A-Za-z_][\w.]*)\s+(?:class|module|function|method|property|event)|(.+?))\s+instead\b",
    re.I | re.S,
)
DEPRECATION_LEAD = re.compile(r"^\s*This item is deprecated and should no longer be used\.?\s*", re.I)
NAME = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_]*)")
# Text that ends this way is mid-sentence, whatever follows the period.
ABBREVIATION = re.compile(r"(?:^|[\s(])(?:e\.g|i\.e|vs|cf)$", re.I)
PAGE_LINK = re.compile(r"^([^#?]*?)(?:\.s?html)?(?:#(.*))?$")


def page_content(root: Node) -> list:
    """The children of <body> between the navigation block and the footer."""
    body = root.find("body") or root
    kids = body.children
    start = 0
    for index, node in enumerate(kids):
        if isinstance(node, Node) and node.tag == "p" and node.attrs.get("id") == "PlatformChooserMBS":
            start = index + 1
            break
    end = len(kids)
    for index in range(start, len(kids)):
        node = kids[index]
        if isinstance(node, Node) and node.tag == COMMENT and "Ende Content" in text_of(node):
            end = index
            break
    return kids[start:end]


def is_badge(node) -> bool:
    """A colored <b> beside a title: Deprecated, Private, or New in 26.3."""
    if not isinstance(node, Node) or node.tag != "b":
        return False
    word = squash(text_of(node)).lower()
    return word in BADGE_WORDS or word.startswith("new in ") or "color" in node.attrs.get("style", "").lower()


def badges(node: Node) -> list[str]:
    """The flag badges (Deprecated, Private) inside a title element."""
    found = []
    for b in node.find_all("b"):
        word = squash(text_of(b)).lower()
        if word in BADGE_WORDS or (word and BADGE_STYLE in b.attrs.get("style", "").lower()):
            if word not in found:
                found.append(word)
    return found


def is_header_table(node) -> bool:
    return isinstance(node, Node) and node.tag == "table" and node.attrs.get("class", "") == "FunctionHeaderTable"


def is_deprecation_div(node) -> bool:
    if not isinstance(node, Node) or node.tag != "div":
        return False
    if DEPRECATION_STYLE in node.attrs.get("style", "").lower():
        return True
    # The notice sentence is the div's own text, so only direct strings count.
    own_text = "".join(c for c in node.children if isinstance(c, str))
    return bool(DEPRECATION_LEAD.match(own_text))


@dataclass
class Header:
    type: str = ""
    topic: str = ""
    topic_href: str = ""
    plugin: str = ""
    plugin_href: str = ""
    since: str = ""
    platforms: str = ""
    targets: str = ""
    labels: tuple[str, ...] = ()   # the column labels as the page had them

    def inherit(self, owner: "Header") -> None:
        """Take from the class what a member's shorter header table leaves out."""
        if "Plugin" not in self.labels:
            self.plugin, self.plugin_href = owner.plugin, owner.plugin_href
        if "Targets" not in self.labels:
            self.platforms, self.targets = owner.platforms, owner.targets


def parse_header(table: Node) -> Header:
    rows = table.find_all("tr")
    header = Header()
    if len(rows) < 2:
        return header
    labels = [squash(text_of(c)) for c in rows[0].elements() if c.tag in ("td", "th")]
    cells = [c for c in rows[1].elements() if c.tag in ("td", "th")]
    values = dict(zip(labels, cells))
    header.labels = tuple(labels)

    def plain(label: str) -> str:
        return squash(text_of(values[label])) if label in values else ""

    def link(label: str) -> tuple[str, str]:
        cell = values.get(label)
        if cell is None:
            return "", ""
        a = cell.find("a")
        return squash(text_of(cell)), (a.attrs.get("href", "") if a else "")

    header.type = plain("Type").lower()
    header.topic, header.topic_href = link("Topic")
    header.plugin, header.plugin_href = link("Plugin")
    header.since = plain("Version")
    header.targets = plain("Targets")
    letters = ""
    for label, letter in PLATFORM_LETTERS:
        if label in values and "yes" in plain(label).lower():
            letters += letter
    header.platforms = letters
    return header


@dataclass
class Item:
    """One documented thing: a class, a member, a global, a constant, a FAQ."""

    page: str = ""              # source basename, lowercased, no extension
    anchor: str = ""
    owner_href: str = ""        # class-abaccountmbs, when the title links its owner
    owner_name: str = ""
    title: str = ""             # the anchor text: "BaseURL as String"
    title_nodes: list = field(default_factory=list)
    header: Header = field(default_factory=Header)
    flags: list[str] = field(default_factory=list)
    replacement: str = ""
    replacement_nodes: list = field(default_factory=list)
    body: list = field(default_factory=list)
    group: str = ""             # constant group heading, on constgroup pages

    @property
    def name(self) -> str:
        match = NAME.match(self.title)
        return match.group(1) if match else self.title.strip()

    @property
    def kind(self) -> str:
        return self.header.type


def split_link(href: str) -> tuple[str, str]:
    """'addressbook-abaccountmbs-property.html#b1' -> ('addressbook-abaccountmbs-property', 'b1')."""
    match = PAGE_LINK.match(href.strip())
    if not match:
        return href, ""
    return match.group(1).lower(), (match.group(2) or "")


def parse_block(div: Node, page: str, group: str = "") -> Item:
    """Parse one `<div class="PLATFORMS">` item block."""
    item = Item(page=page, group=group)
    title_p = None
    for child in div.elements("p"):
        if child.attrs.get("class") == "ItemTitle":
            title_p = child
            break
    body: list = []
    seen_table = False
    for child in div.children:
        if child is title_p:
            continue
        if is_header_table(child):
            item.header = parse_header(child)
            seen_table = True
            continue
        if is_deprecation_div(child):
            item.flags.append("deprecated") if "deprecated" not in item.flags else None
            item.replacement, item.replacement_nodes = parse_deprecation(child)
            continue
        if not seen_table and isinstance(child, str) and not child.strip():
            continue
        body.append(child)
    item.body = body
    if title_p is not None:
        parse_item_title(title_p, item)
    return item


def parse_item_title(p: Node, item: Item) -> None:
    """`<b><a href=owner>Owner</a>.<A name=anchor>Title</A></b> [badges]`."""
    bold = p.elements("b")
    if not bold:
        return
    first = bold[0]
    anchor_node = None
    for a in first.find_all("a"):
        if "name" in a.attrs:
            anchor_node = a
            break
    if anchor_node is None:
        item.title = squash(text_of(first))
        item.title_nodes = list(first.children)
    else:
        item.anchor = anchor_node.attrs.get("name", "")
        item.title = squash(text_of(anchor_node))
        item.title_nodes = list(anchor_node.children)
        # What precedes the anchor names the owner: a link, or plain "MBS."
        for child in first.children:
            if child is anchor_node:
                break
            if isinstance(child, Node) and child.tag == "a" and "href" in child.attrs:
                item.owner_href = split_link(child.attrs["href"])[0]
                item.owner_name = squash(text_of(child))
            elif isinstance(child, str) and child.strip().rstrip("."):
                item.owner_name = child.strip().rstrip(".").strip()
    for flag in badges(p):
        if flag not in item.flags:
            item.flags.append(flag)


def parse_deprecation(div: Node) -> tuple[str, list]:
    """The pink notice: 'This item is deprecated ... You can use X instead.'"""
    text = squash(text_of(div))
    rest = DEPRECATION_LEAD.sub("", text)
    match = REPLACEMENT.search(rest)
    replacement = (match.group(1) or match.group(2)).strip() if match else rest.strip()
    # Keep the nodes so a linked replacement renders as a link.
    nodes = list(div.children)
    return replacement, nodes


# --------------------------------------------------------------------------
# Class-family pages
# --------------------------------------------------------------------------

FAMILIES = ("class", "control", "module", "interface")
MEMBER_KINDS = ("shared property", "shared method", "property", "method", "event", "delegate", "const")
TITLE_SUFFIX = re.compile(r"\s+(class|control|interface|module)\s*$", re.I)
ABSTRACT = re.compile(r"\bthis is (?:a subclass of )?an abstract class\b", re.I)
MODULE_TITLE = re.compile(r"^\s*The module\s+(.+?)\s*$", re.I)


@dataclass
class MemberRef:
    kind: str
    page: str
    anchor: str
    name: str
    rest_nodes: list
    summary: str
    flags: list[str]


@dataclass
class ConstRow:
    name: str
    value: str
    description_nodes: list
    page: str = ""
    anchor: str = ""
    group: str = ""             # the heading above its table, when it names one


@dataclass
class ClassPage:
    source: str                 # 'class-abaccountmbs'
    family: str                 # 'class', 'control', 'module', 'interface'
    name: str = ""
    item: Item = field(default_factory=Item)
    flags: list[str] = field(default_factory=list)
    superclass: str = ""
    superclass_href: str = ""
    subclasses: list[tuple[str, str, int]] = field(default_factory=list)
    interfaces: list[tuple[str, str, int]] = field(default_factory=list)
    members: list[MemberRef] = field(default_factory=list)
    const_pages: list[str] = field(default_factory=list)
    inline_consts: list[ConstRow] = field(default_factory=list)
    sections: list[tuple[str, Node]] = field(default_factory=list)
    extension: bool = False     # a Xojo class that MBS extends


def link_list(ul: Node, depth: int = 0) -> list[tuple[str, str, int]]:
    """(text, page, nesting depth) of each entry, in page order."""
    out = []
    for li in ul.elements("li"):
        a = li.find("a")
        if a is not None:
            out.append((squash(text_of(a)), split_link(a.attrs.get("href", ""))[0], depth))
        for nested in li.elements("ul"):
            out.extend(link_list(nested, depth + 1))
    return out


def parse_member_list(ul: Node, refs: list[MemberRef], const_pages: list[str]) -> None:
    for li in ul.elements("li"):
        nested = li.elements("ul")
        head_text = "".join(c for c in li.children if isinstance(c, str)).strip()
        lead = head_text.lower()
        kind = next((k for k in MEMBER_KINDS if lead.startswith(k)), "")
        links = [c for c in li.elements("a") if "href" in c.attrs]
        if kind and links:
            a = links[0]
            page, anchor = split_link(a.attrs.get("href", ""))
            after = []
            passed = False
            for child in li.children:
                if child is a:
                    passed = True
                    continue
                if passed and not (isinstance(child, Node) and child.tag == "ul"):
                    after.append(child)
            refs.append(
                MemberRef(
                    kind=kind,
                    page=page,
                    anchor=anchor,
                    name=squash(text_of(a)),
                    rest_nodes=after,
                    summary=squash(a.attrs.get("title", "")),
                    flags=badges(li),
                )
            )
        elif links and "constants" in lead + squash(text_of(links[0])).lower() and not nested:
            page, _ = split_link(links[0].attrs.get("href", ""))
            if page.endswith("-const") and page not in const_pages:
                const_pages.append(page)
        for sub in nested:
            parse_member_list(sub, refs, const_pages)


def parse_const_table(table: Node, group: str = "") -> list[ConstRow]:
    """A Constant | Value | Description table, on class and -const pages."""
    rows = []
    # Direct rows only: a description cell can hold a table of its own.
    for tr in [tr for part in (table, *table.elements("tbody")) for tr in part.elements("tr")]:
        cells = [c for c in tr.elements() if c.tag == "td"]
        if len(cells) < 2:
            continue
        a = cells[0].find("a")
        page, anchor = split_link(a.attrs["href"]) if a is not None and "href" in a.attrs else ("", "")
        # Some declarations end the name with a comma, or lack the "=" that
        # the site splits at, which leaves the name in the value cell.
        name = squash(text_of(cells[0])).rstrip(",")
        value = squash(text_of(cells[1]))
        if not name:
            name, _, value = value.partition(" ")
        rows.append(
            ConstRow(
                name=name,
                value=value,
                description_nodes=list(cells[2].children) if len(cells) > 2 else [],
                page=page,
                anchor=anchor,
                group="" if group.lower() == "constants" else group,
            )
        )
    return rows


def parse_class_page(source: str, root: Node) -> ClassPage:
    family = source.split("-", 1)[0]
    page = ClassPage(source=source, family=family)
    content = page_content(root)
    index = 0
    pending_h4 = ""
    group = ""
    while index < len(content):
        node = content[index]
        index += 1
        if isinstance(node, str):
            continue
        tag = node.tag
        if tag in ("h3", "h4"):
            group = squash(text_of(node)) if page.name else ""
        if tag == "h3" and not page.name:
            for flag in badges(node):
                if flag not in page.flags:
                    page.flags.append(flag)
            plain = squash(text_of([c for c in node.children if not is_badge(c)]))
            match = MODULE_TITLE.match(plain)
            page.name = match.group(1) if match else TITLE_SUFFIX.sub("", plain).strip()
            continue
        if tag == "p":
            text = squash(text_of(node)).lower()
            if text.startswith(("superclass:", "super class:")):
                a = node.find("a")
                if a is not None:
                    page.superclass = squash(text_of(a))
                    page.superclass_href = split_link(a.attrs.get("href", ""))[0]
            elif text.startswith("the items on this page"):
                break
            continue
        if tag == "div" and not page.item.header.type and node.find("table", **{"class": "FunctionHeaderTable"}):
            page.item = parse_block(node, source)
            # A Xojo class MBS extends has no Plugin column at all.
            if "Plugin" not in page.item.header.labels:
                page.extension = True
            for flag in page.item.flags:
                if flag not in page.flags:
                    page.flags.append(flag)
            continue
        if tag == "ul":
            if pending_h4:
                title = pending_h4
                pending_h4 = ""
                low = title.lower()
                if low.startswith("sub classes"):
                    page.subclasses = link_list(node)
                elif low.startswith("interfaces"):
                    page.interfaces = link_list(node)
                elif low.startswith(("superclass", "super class")):
                    pass  # inherited member counts, nothing to keep
                else:
                    page.sections.append((title.rstrip(":"), node))
            else:
                parse_member_list(node, page.members, page.const_pages)
            continue
        if tag == "h4":
            pending_h4 = squash(text_of(node))
            continue
        if tag == "table":
            page.inline_consts.extend(parse_const_table(node, group))
            continue
    if "abstract" not in page.flags and ABSTRACT.search(squash(text_of(page.item.body))):
        page.flags.append("abstract")
    return page


# --------------------------------------------------------------------------
# Member, global, constant-group, and constant-table pages
# --------------------------------------------------------------------------

BACK_TO = re.compile(rb'Back to <A href="([^"]+)\.s?html"', re.I)
TITLE_OWNER = re.compile(rb'class="?ItemTitle"?><b><a href="((?:class|control|module|interface)-[^"#]+)\.s?html"', re.I)


def owner_of(data: bytes) -> str:
    """The class-family page a member page belongs to, from its raw bytes."""
    match = BACK_TO.search(data) or TITLE_OWNER.search(data)
    return match.group(1).decode("ascii", "replace").lower() if match else ""


def parse_blocks(source: str, root: Node) -> list[Item]:
    """Every item block on a member, global, FAQ, or constant-group page."""
    items = []
    group = ""
    for node in page_content(root):
        if isinstance(node, str):
            continue
        if node.tag == "h3":
            group = squash(text_of(node))
        elif node.tag == "div" and node.find("p", **{"class": "ItemTitle"}) is not None:
            items.append(parse_block(node, source, group))
    return items


def parse_const_page(source: str, root: Node) -> list[ConstRow]:
    rows = []
    group = ""
    headings = 0
    for node in page_content(root):
        if not isinstance(node, Node):
            continue
        if node.tag in ("h3", "h4"):
            headings += 1
            group = squash(text_of(node)) if headings > 1 else ""    # the first is the page title
        elif node.tag == "table":
            rows.extend(parse_const_table(node, group))
    return rows


# --------------------------------------------------------------------------
# Topic, plugin, plugin part, and example pages
# --------------------------------------------------------------------------

@dataclass
class TopicPage:
    source: str
    name: str = ""
    description_nodes: list = field(default_factory=list)
    sections: list[tuple[str, Node]] = field(default_factory=list)


def parse_topic_page(source: str, root: Node) -> TopicPage:
    page = TopicPage(source=source)
    pending = ""
    listed = False
    for node in page_content(root):
        if isinstance(node, str):
            continue
        if node.tag == "h3" and not page.name:
            page.name = squash(text_of(node))
        elif node.tag == "p" and page.name and not page.description_nodes and not listed:
            page.description_nodes = list(node.children)
        elif node.tag == "h4":
            pending = squash(text_of(node)).rstrip(":")
        elif node.tag == "ul":
            listed = True    # the topic's own items, which the build lists itself
            if pending:
                page.sections.append((pending, node))
                pending = ""
    return page


@dataclass
class PluginPage:
    source: str
    name: str = ""
    parts: list[tuple[str, str]] = field(default_factory=list)   # (name, pluginpart-source)
    platforms: str = ""
    sections: list[tuple[str, Node]] = field(default_factory=list)


PLUGIN_TITLE = re.compile(r"^\s*The plugin\s+(.+?):?\s*$", re.I)
PART_TITLE = re.compile(r"^\s*The plugin part\s+(.+?):(.+?):?\s*$", re.I)
PART_SAFETY = re.compile(r"^\s*(Not Console safe|Console safe)\s*,?\s*(\d+)?", re.I)


def parse_plugin_page(source: str, root: Node) -> PluginPage:
    page = PluginPage(source=source)
    pending = ""
    for node in page_content(root):
        if isinstance(node, str):
            continue
        if node.tag == "h3" and not page.name:
            match = PLUGIN_TITLE.match(squash(text_of(node)))
            page.name = match.group(1) if match else squash(text_of(node))
        elif node.tag == "h4":
            pending = squash(text_of(node))
        elif node.tag == "li":
            # The FAQ list: an item outside any list, its label before its own list.
            label = squash(text_of([c for c in node.children if isinstance(c, str)]))
            page.sections += [(label, ul) for ul in node.elements("ul")]
        elif node.tag == "ul":
            if pending:
                page.sections.append((pending.rstrip(":"), node))
                pending = ""
            elif not page.parts:
                for li in node.elements("li"):
                    a = li.find("a")
                    if a is not None:
                        page.parts.append((squash(text_of(a)), split_link(a.attrs.get("href", ""))[0]))
                        letters = li.attrs.get("class", "")
                        for letter in letters:
                            if letter in PLATFORM_NAMES and letter not in page.platforms:
                                page.platforms += letter
    return page


@dataclass
class PartPage:
    source: str
    name: str = ""
    console_safe: bool | None = None
    entry_points: str = ""
    entries: list[tuple[str, str]] = field(default_factory=list)   # (label, source page)


def parse_part_page(source: str, root: Node) -> PartPage:
    page = PartPage(source=source)
    for node in page_content(root):
        if isinstance(node, str):
            continue
        if node.tag == "h3" and not page.name:
            match = PART_TITLE.match(squash(text_of(node)))
            page.name = match.group(2).strip() if match else squash(text_of(node))
        elif node.tag == "p" and page.console_safe is None:
            match = PART_SAFETY.match(squash(text_of(node)))
            if match:
                page.console_safe = not match.group(1).lower().startswith("not")
                page.entry_points = match.group(2) or ""
        elif node.tag == "ul" and not page.entries:
            for li in node.elements("li"):
                a = li.find("a")
                if a is not None:
                    page.entries.append((squash(text_of(a)), split_link(a.attrs.get("href", ""))[0]))
    return page


@dataclass
class ExamplePage:
    source: str
    name: str = ""
    plugins: str = ""
    modified: str = ""
    download: str = ""
    code: list[str] = field(default_factory=list)


EXAMPLE_PLUGINS = re.compile(r"Required plugins for this example:\s*(.+)")
EXAMPLE_MODIFIED = re.compile(r"Last modified\s+(.+?)\.?\s*$")


def parse_example_page(source: str, root: Node) -> ExamplePage:
    page = ExamplePage(source=source)
    title = root.find("p", **{"class": "ItemTitle"})
    if title is not None:
        page.name = squash(text_of(title))
    for node in page_content(root):
        if isinstance(node, Node) and node.tag == "div" and node.attrs.get("class") in ("", None) and title is not None and node.find("p", **{"class": "ItemTitle"}) is title:
            _example_metadata(node, page)
            break
    if not page.code:
        _example_metadata(root.find("body") or root, page)
    return page


def _example_metadata(container: Node, page: ExamplePage) -> None:
    text_lines = text_of([c for c in container.children if not (isinstance(c, Node) and c.tag == "div")]).splitlines()
    for line in text_lines:
        match = EXAMPLE_PLUGINS.search(line)
        if match and not page.plugins:
            page.plugins = squash(match.group(1))
        match = EXAMPLE_MODIFIED.search(squash(line))
        if match and not page.modified:
            page.modified = match.group(1)
    for a in container.find_all("a"):
        href = a.attrs.get("href", "")
        if href.endswith(".zip") and not page.download:
            page.download = href
    for node in container.walk():
        if node.tag == "div" and node.attrs.get("class") in ("RB_Code", "RB_Note"):
            page.code.append(text_of(node).rstrip("\n"))


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------

FAMILY_DIR = {"class": "classes", "control": "controls", "module": "modules", "interface": "interfaces"}
KIND_ORDER = ("property", "method", "event", "delegate", "constant")
KIND_HEADINGS = {
    "property": "Properties",
    "method": "Methods",
    "event": "Events",
    "delegate": "Delegates",
    "constant": "Constants",
}


def normalize_kind(kind: str) -> tuple[str, list[str]]:
    """MBS type cell -> (index kind, extra flags)."""
    kind = kind.strip().lower()
    flags: list[str] = []
    if kind.startswith("shared "):
        flags.append("shared")
        kind = kind[len("shared "):]
    if kind == "const":
        kind = "constant"
    elif kind == "global method":
        kind = "global"
    return kind, flags


def first_sentence(text: str) -> str:
    text = squash(text)
    if not text:
        return ""
    # A period ends the sentence when a capital, quote, or parenthesis follows
    # and it does not close an abbreviation such as "e.g." or "i.e.".
    for match in re.finditer(r"\.(?=\s+[A-Z(\"'])", text):
        if not ABBREVIATION.search(text[: match.start()]):
            return text[: match.end()]
    return text


class Resolver:
    """Rewrite the documentation's own links to the generated files.

    `pages` maps a lowercased source basename (no extension) to the output
    path relative to the documentation root, for pages that become files.
    `owners` maps a member page to the class-family page whose members file
    absorbs it.
    """

    def __init__(self, pages: dict[str, str], owners: dict[str, str], parts: dict[str, str] | None = None):
        self.pages = pages
        self.owners = owners
        self.parts = parts or {}
        # Pages that have no file of their own but stand for a place in one:
        # source basename -> (output path, fragment).
        self.aliases: dict[str, tuple[str, str]] = {}
        self.site_url = ""
        self.anchors: dict[str, list[str]] = {}      # page -> its anchors, in order
        self.unresolved: dict[str, int] = {}
        self.samples: dict[str, str] = {}

    def target(self, href: str, from_dir: str) -> str | None:
        """The local link for `href`, or None when the page has no local file."""
        href = href.strip()
        if self.site_url and href.startswith(self.site_url) and "/" not in href[len(self.site_url):]:
            href = href[len(self.site_url):]
        if not href or href.startswith(("http:", "https:", "mailto:", "javascript:", "ftp:")):
            return href or None
        page, anchor = split_link(href)
        if not page:
            return "#" + anchor if anchor else None
        known = self.anchors.get(page)
        if anchor and known and anchor not in known:
            # An old number. Right when the page documents one thing; otherwise
            # link the top of the page.
            anchor = known[0] if len(known) == 1 else ""
        out = self.pages.get(page)
        fragment = ""
        if out is None and page in self.aliases:
            out, fragment = self.aliases[page]
        elif out is None and page in self.owners:
            owner = self.owners[page]
            owner_out = self.pages.get(owner)
            if owner_out:
                out = owner_out[: -len(".md")] + ".members.md"
                fragment = member_anchor(page, anchor) if anchor else ""
        elif out is None and page.endswith("-const") and page.rsplit("-", 1)[0] in self.pages:
            owner_out = self.pages[page.rsplit("-", 1)[0]]
            out = owner_out[: -len(".md")] + ".members.md"
            fragment = "constants"
        elif out is None and page.endswith("-sharedmethods") and page.rsplit("-", 1)[0] in self.pages:
            out = self.pages[page.rsplit("-", 1)[0]]
        elif out is None and page in self.parts:
            out = self.pages.get(self.parts[page])
            fragment = page
        elif out is not None and anchor and out.startswith("globals/"):
            # Only global pages keep the source anchors as ids; a class page
            # has none, so class-x.html#c1 lands on the page itself.
            fragment = anchor
        if out is None:
            key = page.split("-", 1)[0]
            self.unresolved[key] = self.unresolved.get(key, 0) + 1
            self.samples.setdefault(key, href)
            return None
        return relative(out, from_dir) + ("#" + fragment if fragment else "")


def member_anchor(page: str, anchor: str) -> str:
    return f"{page}-{anchor}" if anchor else page


def relative(path: str, from_dir: str) -> str:
    """`path` relative to `from_dir`, both relative to the documentation root."""
    return posixpath.relpath(path, from_dir) if from_dir else path


def escape_cell(text: str) -> str:
    return squash(text).replace("|", "\\|")


class Renderer:
    def __init__(self, resolver: Resolver):
        self.resolver = resolver
        self.stats: dict[str, int] = {}

    def _count(self, key: str) -> None:
        self.stats[key] = self.stats.get(key, 0) + 1

    # -- inline -----------------------------------------------------------

    def inline(self, nodes, from_dir: str, plain: bool = False) -> str:
        if isinstance(nodes, (Node, str)):
            nodes = [nodes]
        out = []
        for node in nodes:
            if isinstance(node, str):
                out.append(node)
                continue
            tag = node.tag
            if tag == "br":
                out.append("\n")
            elif tag in ("script", "style", COMMENT):
                continue
            elif tag == "a" and not plain and node.attrs.get("href"):
                text = self.inline(node.children, from_dir)
                target = self.resolver.target(node.attrs["href"], from_dir)
                if target and squash(text):
                    out.append(f"[{squash(text)}]({target})")
                else:
                    out.append(text)
            elif tag in ("b", "strong") and not plain:
                if is_badge(node):
                    continue  # badges are recorded as flags
                text = squash(self.inline(node.children, from_dir))
                out.append(f"**{text}**" if text else "")
            elif tag in ("i", "em") and not plain:
                text = squash(self.inline(node.children, from_dir))
                out.append(f"*{text}*" if text else "")
            elif tag in ("code", "tt") and not plain:
                text = squash(self.inline(node.children, from_dir, plain=True))
                out.append(f"`{text}`" if text else "")
            elif tag == "img":
                self._count("img")
                alt = node.attrs.get("alt", "")
                out.append(alt)
            else:
                # Anything else, block markup included, flattens to its text.
                out.append(self.inline(node.children, from_dir, plain))
        return "".join(out)

    def paragraph_lines(self, nodes, from_dir: str) -> list[str]:
        text = self.inline(nodes, from_dir)
        lines = [line.rstrip() for line in text.split("\n")]
        return [squash(line) for line in lines if line.strip()]

    # -- blocks -----------------------------------------------------------

    def blocks(self, nodes, from_dir: str, level: int = 3) -> list[str]:
        """Render a run of body nodes as Markdown lines."""
        lines: list[str] = []
        run: list = []

        def flush() -> None:
            if run:
                lines.extend(self.paragraph_lines(run, from_dir))
                lines.append("")
                run.clear()

        for node in nodes:
            if isinstance(node, str):
                run.append(node)
                continue
            tag = node.tag
            if tag in ("script", "style", COMMENT):
                continue
            if is_header_table(node) or is_deprecation_div(node):
                continue
            if tag == "p":
                flush()
                if node.attrs.get("class") == "ItemTitle":
                    continue
                lines.extend(self.paragraph_lines(node.children, from_dir))
                lines.append("")
            elif tag == "br":
                run.append(node)
            elif tag in ("h2", "h3", "h4", "h5", "h6"):
                flush()
                own = int(tag[1])
                depth = min(6, level + max(0, own - 3))
                title = squash(self.inline(node.children, from_dir, plain=True)).rstrip(":")
                if title:
                    lines += ["#" * depth + " " + title, ""]
            elif tag in ("ul", "ol"):
                flush()
                lines.extend(self.list_lines(node, from_dir))
                lines.append("")
            elif tag == "fieldset":
                flush()
                lines.extend(self.example_lines(node, from_dir))
            elif tag == "pre":
                flush()
                lines.extend(self.code_lines(node))
            elif tag == "table":
                flush()
                lines.extend(self.table_lines(node, from_dir))
                lines.append("")
            elif tag == "div":
                flush()
                if node.attrs.get("class") == "RB_Code":
                    lines.append("    " + text_of(node).rstrip("\n"))
                else:
                    lines.extend(self.blocks(node.children, from_dir, level))
            elif tag == "hr":
                flush()
                lines += ["---", ""]
            elif tag in ("b", "strong", "i", "em", "a", "span", "font", "code", "tt", "img", "sup", "sub", "u", "small", "big", "nobr"):
                run.append(node)
            elif tag in ("blockquote", "center", "form", "dl", "dd", "dt", "body", "html"):
                flush()
                lines.extend(self.blocks(node.children, from_dir, level))
            elif tag in ("legend", "input", "select", "option", "textarea", "iframe", "object", "embed", "map", "area"):
                self._count(tag)
            else:
                self._count(tag)
                run.append(node)
        flush()
        return lines

    def list_lines(self, node: Node, from_dir: str, indent: str = "") -> list[str]:
        lines = []
        ordered = node.tag == "ol"
        number = 0
        for li in node.elements("li"):
            number += 1
            nested = [c for c in li.children if isinstance(c, Node) and c.tag in ("ul", "ol")]
            own = [c for c in li.children if c not in nested]
            text = " ".join(self.paragraph_lines(own, from_dir))
            marker = f"{number}." if ordered else "-"
            lines.append(f"{indent}{marker} {text}".rstrip())
            for sub in nested:
                lines.extend(self.list_lines(sub, from_dir, indent + "  "))
        return lines

    def example_lines(self, fieldset: Node, from_dir: str) -> list[str]:
        legend = fieldset.find("legend")
        title = squash(text_of(legend)) if legend is not None else "Example"
        lines = [f"**{title}**", ""]
        pre = fieldset.find("pre")
        if pre is not None:
            lines.extend(self.code_lines(pre))
        else:
            lines.extend(self.blocks([c for c in fieldset.children if c is not legend], from_dir))
        return lines

    def code_lines(self, pre: Node) -> list[str]:
        text = text_of(pre).replace("\r", "")
        code = text.strip("\n").rstrip()
        fence = "```"
        while fence in code:
            fence += "`"
        return [fence + "xojo", *code.split("\n"), fence, ""]

    def table_lines(self, table: Node, from_dir: str) -> list[str]:
        rows = []
        for tr in table.find_all("tr"):
            cells = [c for c in tr.elements() if c.tag in ("td", "th")]
            if cells:
                rows.append([escape_cell(self.inline(c.children, from_dir)) for c in cells])
        if not rows:
            return []
        width = max(len(r) for r in rows)
        rows = [r + [""] * (width - len(r)) for r in rows]
        has_header = bool(table.find("th"))
        header = rows[0] if has_header else [""] * width
        body = rows[1:] if has_header else rows
        lines = ["| " + " | ".join(header) + " |", "|" + " --- |" * width]
        lines += ["| " + " | ".join(r) + " |" for r in body]
        return lines

    # -- item metadata ----------------------------------------------------

    def meta_line(self, header: Header, kind: str, flags: Iterable[str], from_dir: str) -> str:
        parts = [kind] if kind else []
        if header.topic:
            target = self.resolver.target(header.topic_href, from_dir) if header.topic_href else None
            parts.append("Topic: " + (f"[{header.topic}]({target})" if target else header.topic))
        if header.plugin:
            target = self.resolver.target(header.plugin_href, from_dir) if header.plugin_href else None
            parts.append("Plugin: " + (f"[{header.plugin}]({target})" if target else header.plugin))
        if header.since:
            parts.append(f"Since: {header.since}")
        if header.platforms:
            parts.append("Platforms: " + ", ".join(platform_names(header.platforms)))
        if header.targets:
            parts.append(f"Targets: {header.targets}")
        shown = [f for f in flags if f != "deprecated"]
        if shown:
            parts.append("Flags: " + ", ".join(shown))
        return "*" + " · ".join(parts) + "*" if parts else ""

    def deprecation_lines(self, item_flags: Iterable[str], replacement_nodes, from_dir: str) -> list[str]:
        if "deprecated" not in item_flags:
            return []
        text = squash(self.inline(replacement_nodes, from_dir)) if replacement_nodes else ""
        text = DEPRECATION_LEAD.sub("", text).strip()
        return [f"**Deprecated.** {text}".rstrip(), ""] if text else ["**Deprecated.**", ""]

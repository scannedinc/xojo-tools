#!/usr/bin/env python3
"""Compare what the MBS documentation states with what the index holds.

Builds the index from the downloaded archive into a temporary folder and
skips when `mbsdocs.py sync` has not run. It reads the pages with its own
patterns, not with mbsconvert.py, so a page layout that the converter does
not know shows up here as a missing or different row. The documentation
counts as correct: a mismatch is a fault of the converter.

Run:  python3 test_mbs_index_coverage.py
"""
import collections
import contextlib
import csv
import html
import io
import pathlib
import posixpath
import re
import shutil
import tempfile
import unittest
import zipfile

import mbsdocs

ARCHIVE = mbsdocs.newest_local(mbsdocs.DEFAULT_ASSETS)
FAMILY = re.compile(r"(class|control|module|interface)-([^-]+)(-const)?$")
# Pages whose blocks are not members.
OTHER = ("example-", "faq-", "license-", "screenshot-")
BLOCK = re.compile(r'(?=<div class="?[WMLI]*"?\s*>\s*<p class="?ItemTitle)')
TITLE = re.compile(r'class="?ItemTitle"?>(.*?)</p>', re.S)
HEADER = re.compile(r"FunctionHeaderTable.*?</table>", re.S)
CELL = re.compile(r"<t[dh][^>]*>(.*?)(?=<t[dh]|</tr)", re.S | re.I)
CONSTANT = re.compile(r'<tr class="[WMLI]*">\s*<td[^>]*>(.*?)</td>\s*<td[^>]*>(.*?)</td>', re.S | re.I)
NOTICE = re.compile(r"This item is deprecated and should no longer be used\.(.*?)</div>", re.S)
COLUMNS = {"Topic": "topic", "Plugin": "plugin", "Version": "since", "Targets": "targets"}
PLATFORMS = (("macOS", "M"), ("Windows", "W"), ("Linux", "L"), ("iOS", "I"))
# The page gives this name twice, with the values 10001 and 10034.
TWO_VALUES = {"uiautomationelementmbs.patternidselection"}


def text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"<br ?/?>", " ", markup, flags=re.I))).split())


def squeeze(value):
    return re.sub(r"\s+", "", value).lower()


def header(block):
    """The header table as {column: value}."""
    found = HEADER.search(block)
    cells = [text(c) for c in CELL.findall(found.group(0))] if found else []
    half = len(cells) // 2
    return dict(zip(cells[:half], cells[half:]))


def flags(row, *names):
    return {f for f in row["flags"].split(",") if f in names}


@unittest.skipUnless(ARCHIVE, "documentation archive not downloaded")
class IndexCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dest = pathlib.Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.dest)
        args = mbsdocs.build_parser().parse_args(["build", str(cls.dest), "--source", str(mbsdocs.DEFAULT_ASSETS)])
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = mbsdocs.run_build(args)
        assert code == 0, "the build failed"
        cls.members, cls.classes = cls.load("members.tsv"), cls.load("classes.tsv")
        cls.by_source = {row["source"].lower(): row for row in cls.members}
        cls.class_rows = {row["source"][: -len(".html")].lower(): row for row in cls.classes}
        cls.owners = {FAMILY.match(base).group(2): row["name"] for base, row in cls.class_rows.items()}
        cls.pages = {}
        with zipfile.ZipFile(ARCHIVE[1]) as archive:
            for name in archive.namelist():
                folder, _, base = name.rpartition("/")
                if folder.endswith("/files") and base.lower().endswith(".html"):
                    cls.pages[base[: -len(".html")].lower()] = archive.read(name).decode("mac_roman")

    @classmethod
    def load(cls, name):
        with (cls.dest / name).open(encoding="utf-8", newline="") as file:
            return list(csv.DictReader(file, delimiter="\t", quoting=csv.QUOTE_NONE))

    def compare_header(self, name, head, row, wrong):
        for column, field in COLUMNS.items():
            if column in head and head[column] != row[field]:
                wrong.append((name, field, head[column], row[field]))
        if "Targets" in head:
            letters = "".join(letter for column, letter in PLATFORMS if "yes" in head.get(column, "").lower())
            if letters != row["platforms"]:
                wrong.append((name, "platforms", letters, row["platforms"]))

    def test_every_member_matches_its_block(self):
        wrong, checked = [], 0
        for base, page in self.pages.items():
            if "-" not in base or base.startswith(OTHER):
                continue
            for block in BLOCK.split(page)[1:]:
                title = TITLE.search(block).group(1)
                anchor = re.search(r'<a name="?([^">]+)', title, re.I)
                source = f"{base}.html#{anchor.group(1)}" if anchor else f"{base}.html"
                row = self.by_source.get(source.lower())
                checked += 1
                if not row:
                    wrong.append((source, "missing"))
                    continue
                head = header(block)
                self.compare_header(source, head, row, wrong)
                kind = head.get("Type", "").lower()
                plain = {"const": "constant", "global method": "global"}.get(kind, kind.replace("shared ", ""))
                if row["kind"] != plain:
                    wrong.append((source, "kind", plain, row["kind"]))
                # Badges follow the title as colored text.
                name = re.sub(r"<b style.*?</b>", "", title, flags=re.S)
                if squeeze(text(name)).rstrip(",") != squeeze(row["name"] + row["signature"]):
                    wrong.append((source, "signature", text(name), row["name"] + row["signature"]))
                expected = {w.lower() for w in re.findall(r"<b style=[^>]*>\s*(Private|Deprecated)\s*</b>", title)}
                expected |= {"shared"} if kind.startswith("shared") else set()
                expected |= {"deprecated"} if NOTICE.search(block) else set()
                if plain == "property" and "(read only property)" in text(block).lower():
                    expected.add("read-only")
                found = flags(row, "private", "deprecated", "shared", "read-only")
                if found != expected:
                    wrong.append((source, "flags", expected, found))
                self.compare_replacement(source, block, row, wrong)
        self.assertGreater(checked, 0)
        self.assertEqual(wrong, [])

    def compare_replacement(self, name, block, row, wrong):
        notice = NOTICE.search(block)
        said = re.match(r"You can use (.+?) instead", text(notice.group(1))) if notice else None
        documented = said.group(1) if said else ""
        if documented == "the non ANSI function":
            current = re.sub("ansi", "", row["name"], flags=re.I)
            if any(r["name"].lower() == current.lower() for r in self.members if r["kind"] == "method"):
                documented = current.rpartition(".")[2]
        documented = re.sub(r"^([\w.]+) (class|module|function|method|property|event)$", r"\1", documented)
        if row["replacement"] != documented:
            wrong.append((name, "replacement", documented, row["replacement"]))

    def test_every_class_matches_its_page(self):
        wrong = []
        listed = collections.defaultdict(set)
        for base, page in self.pages.items():
            if re.fullmatch(r"classes-([a-z]|unsafe)", base):
                for link, rest in re.findall(r'<li[^>]*>.*?<a href="([^"#]+)\.s?html"[^>]*>.*?</a>(.*?)(?=<li|</ul)', page, re.S | re.I):
                    if "(abstract)" in rest:
                        listed["abstract"].add(link.lower())
                    if base == "classes-unsafe":
                        listed["console-unsafe"].add(link.lower())
        self.assertTrue(listed["abstract"] and listed["console-unsafe"])
        for base, page in self.pages.items():
            family = FAMILY.match(base)
            if not family or family.group(3) or BLOCK.search(page):
                continue    # a constants page, or a member of the Control class
            row = self.class_rows.get(base)
            if not row:
                wrong.append((base, "missing"))
                continue
            body = page[page.find("PlatformChooserMBS"):]
            head = header(body)
            self.compare_header(base, head, row, wrong)
            if row["kind"] != head.get("Type", "").lower():
                wrong.append((base, "kind", head.get("Type"), row["kind"]))
            parent = re.search(r"Super ?class:(.*?)</p>", body, re.S)
            if row["superclass"] != (text(parent.group(1)) if parent else ""):
                wrong.append((base, "superclass", parent and text(parent.group(1)), row["superclass"]))
            if ("deprecated" in flags(row, "deprecated")) != bool(NOTICE.search(body)):
                wrong.append((base, "deprecated", row["flags"]))
            self.compare_replacement(base, body, row, wrong)
            for flag, bases in listed.items():
                # The lists leave out deprecated classes.
                if base in bases and not flags(row, flag):
                    wrong.append((base, "not flagged", flag))
        self.assertEqual(wrong, [])

    def test_every_constant_is_indexed(self):
        values = collections.defaultdict(set)
        for row in self.members:
            if row["kind"] == "constant":
                self.assertRegex(row["name"], r"^\w+\.\w+$")
                values[row["name"].lower()].add(squeeze(row["signature"]).lstrip("="))
        wrong, checked = [], 0
        for base, page in self.pages.items():
            family = FAMILY.match(base)
            if not family or family.group(2) not in self.owners:
                continue
            for cells in CONSTANT.findall(page):
                # Without a name cell, the value cell holds "NAME VALUE".
                name, value = (text(c) for c in cells)
                if not name:
                    name, _, value = value.partition(" ")
                name = f"{self.owners[family.group(2)]}.{name.rstrip(',')}".lower()
                checked += 1
                if name not in values or squeeze(value) not in values[name] and name not in TWO_VALUES:
                    wrong.append((base, name, value, values.get(name)))
        self.assertGreater(checked, 0)
        self.assertEqual(wrong, [])

    def test_every_other_page_is_indexed(self):
        for prefix, index in (("topic-", "topics"), ("plugins-", "plugins"), ("faq-", "faq"), ("example-", "examples")):
            with self.subTest(index=index):
                have = {row["source"][: -len(".html")].lower() for row in self.load(f"{index}.tsv")}
                self.assertEqual({b for b in self.pages if b.startswith(prefix)} ^ have, set())

    def test_every_path_and_link_lands(self):
        pages = {p.relative_to(self.dest).as_posix(): p.read_text(encoding="utf-8") for p in self.dest.rglob("*.md")}
        anchors = {name: set(re.findall(r'<a id="([^"]+)"></a>', page)) for name, page in pages.items()}
        broken = [
            row["path"]
            for row in self.members
            if row["path"].partition("#")[2] not in anchors[row["path"].partition("#")[0]]
        ]
        for name, page in pages.items():
            if name.startswith("examples/"):
                continue    # code listings
            for link in re.findall(r"\]\(([^)\s:#]+\.md(?:#[^)\s]*)?)\)", page):
                path, _, anchor = link.partition("#")
                target = posixpath.normpath(posixpath.join(posixpath.dirname(name), path))
                if target not in pages or anchor and anchor not in anchors[target]:
                    broken.append((name, link))
        self.assertEqual(broken, [])


if __name__ == "__main__":
    unittest.main()

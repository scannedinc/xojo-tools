#!/usr/bin/env python3
"""Compare what the documentation declares with what the index holds.

Builds the index from the local mirror into a temporary folder and skips
when `docs.py sync` has not run. It reads the source with its own simple
patterns, not with convert.py, so a page layout that the converter does not
know shows up here as a missing name.

When a new documentation release fails this test, teach convert.py the
layout. Add a name to KNOWN only when it does not belong in the index.

Run:  python3 test_index_coverage.py
"""
import argparse
import contextlib
import csv
import io
import pathlib
import re
import shutil
import tempfile
import unittest

import docs

MIRROR = docs.SKILL_DIR / "assets" / "documentation.xojo.com"

ROLE = re.compile(r":[a-z-]+:`([^`<]*?)\s*(?:<([^`>]*)>)?`")
NAME = re.compile(r"[A-Za-z_]\w*")
TABLE = re.compile(r"^(\s*)\.\. csv-table::")

# Pages, or members of a page, whose tables name things that are not members.
KNOWN = {
    "api/networking/urlconnection": "error constants of the operating systems",
    "api/language/vartype": "repeats the constants of Variant",
    "api/deprecated/getfolderitem": "constants of FolderItem, on a method's page",
}
# Anchors that Xojo misnamed. The indexed name is the one in the signature.
KNOWN_ANCHORS = {
    "mobilelocation.addregionat",
    *(f"dbkit.{name}.databasedreconnectedmessage" for name in ("container", "dialog", "page", "window")),
}
# Names that a page gives above a member whose signature and anchor disagree.
KNOWN_LABELS = {"ReportLabel.Border", "DesktopGrid.SelectedCells"}
# Pages for single members of deprecated classes. Their tables list constants
# of the class, which has its own page.
KNOWN_PREFIX = "api/deprecated/deprecated_class_members/"


def text_of(rst):
    return ROLE.sub(r"\1", rst).strip()


def leaf(name):
    return re.sub(r"\(.*", "", name).rpartition(".")[2].lower()


def headings(lines):
    """The heading above each line, as lowercase text."""
    current, out = "", []
    for i, line in enumerate(lines):
        below = lines[i + 1] if i + 1 < len(lines) else ""
        if line.strip() and re.match(r"^([-=*~^])\1{2,}\s*$", below) and not line.startswith(("-", "=", " ")):
            current = text_of(line).lower()
        out.append(current)
    return out


def tables(lines):
    """(line number, header, rows) of each well-formed table with a header."""
    for i, line in enumerate(lines):
        match = TABLE.match(line)
        if not match:
            continue
        body = []
        for following in lines[i + 1:]:
            if following.strip() and len(following) - len(following.lstrip()) <= len(match.group(1)):
                break
            body.append(following.strip())
        header = next((b[len(":header:"):] for b in body if b.startswith(":header:")), "")
        cells = [b for b in body if b and not b.startswith(":header") and not re.match(r":[\w-]+: ", b)]
        yield (
            i,
            [c.strip().lower() for c in next(csv.reader([header], skipinitialspace=True), [])],
            [r for r in csv.reader(cells, skipinitialspace=True) if r],
        )


@unittest.skipUnless((MIRROR / "objects.inv").is_file(), "documentation mirror not synced")
class IndexCoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dest = pathlib.Path(tempfile.mkdtemp())
        cls.addClassCleanup(shutil.rmtree, cls.dest)
        args = argparse.Namespace(source=str(MIRROR), dest=str(cls.dest), include_all=False, force=True)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            docs.run_build(args)
        cls.members, cls.pages = (cls.load(n) for n in ("members.tsv", "classes.tsv"))
        cls.by_anchor = {r["path"].partition("#")[2]: r for r in cls.members}
        cls.names = {leaf_free(r["name"]) for r in cls.members + cls.pages}
        cls.sources = {}
        for row in cls.pages:
            docname = row["path"][: -len(".md")]
            path = MIRROR / "_sources" / f"{docname}.rst.txt"
            if docname.startswith("api/") and path.is_file():
                text = path.read_text(encoding="utf-8", errors="replace")
                cls.sources[docname] = [line.expandtabs(4).rstrip() for line in text.splitlines()]

    @classmethod
    def load(cls, name):
        with (cls.dest / name).open(encoding="utf-8", newline="") as file:
            return list(csv.DictReader(file, delimiter="\t", quoting=csv.QUOTE_NONE))

    def test_names_marked_for_search_are_indexed(self):
        missing = []
        for docname, lines in self.sources.items():
            for i, line in enumerate(lines):
                if line.strip() != ".. rst-class:: forsearch":
                    continue
                name = next((l.strip() for l in lines[i + 1:] if l.strip()), "")
                if re.fullmatch(r"\w+(\.\w+)+(\(.*\))?", name) and leaf_free(name) not in self.names:
                    missing.append((docname, name))
        self.assertEqual({name for _, name in missing}, KNOWN_LABELS)

    def test_members_in_summary_tables_are_indexed_with_their_flags(self):
        missing, unflagged = [], []
        for docname, lines in self.sources.items():
            declared = {m.group(1) for m in (re.match(r"\.\. _(.+):$", l) for l in lines) if m}
            above = headings(lines)
            for start, header, rows in tables(lines):
                if header[:1] != ["name"]:
                    continue
                for cells in rows:
                    label = ROLE.match(cells[0])
                    if not label or label.group(2) not in declared:
                        continue
                    row = self.by_anchor.get(label.group(2))
                    if not row:
                        missing.append((docname, label.group(1)))
                        continue
                    read_only = next((c for h, c in zip(header, cells) if h.startswith("read")), "")
                    for flag, expected in (
                        ("read-only", "✓" in read_only),
                        ("shared", above[start].startswith("shared ")),
                    ):
                        if expected and flag not in row["flags"]:
                            unflagged.append((docname, row["name"], flag))
        self.assertEqual(missing, [])
        self.assertEqual(unflagged, [])

    def test_constants_and_enumeration_values_are_indexed(self):
        by_page = {}
        for row in self.members:
            page = row["path"].partition("#")[0].replace(".members.md", ".md")
            by_page.setdefault(page[: -len(".md")], set()).add(leaf(row["name"]))
        missing, checked = [], 0
        for docname, lines in self.sources.items():
            if docname in KNOWN or docname.startswith(KNOWN_PREFIX):
                continue
            above = headings(lines)
            for start, header, rows in tables(lines):
                # In a member's description, an "Enum" column repeats values
                # that the page lists elsewhere, or names controls.
                enum = not above[start].endswith("descriptions")
                column = next(
                    (n for n, h in enumerate(header) if "constant" in h or enum and h.startswith("enum")),
                    None,
                )
                if column is None and above[start].endswith("constants"):
                    column = 0
                if column is None:
                    continue
                for cells in rows:
                    if len(cells) > column and NAME.fullmatch(cells[column].strip()):
                        checked += 1
                        name = cells[column].strip().lower()
                        # Old controls list the constants of DragItem.
                        if name not in by_page.get(docname, ()) and f"dragitem.{name}" not in self.names:
                            missing.append((docname, above[start], cells[column]))
        self.assertGreater(checked, 0)
        self.assertEqual(missing, [])

    def test_every_member_name_agrees_with_its_anchor(self):
        wrong = []
        for row in self.members:
            path, _, anchor = row["path"].partition("#")
            if not path.startswith("api/") or row["kind"] in ("constant", "enum value"):
                continue
            # Overloads and name clashes add a suffix to the anchor.
            expected = re.split(r"[./]", leaf_free(anchor))[-1]
            expected = re.sub(r"(?<=\w)([-_](method|property|event|delegate)|\d+)$", "", expected)
            name = re.sub(r"\d+$", "", leaf(row["name"]))
            if "." not in row["name"] or name != expected and anchor not in KNOWN_ANCHORS:
                wrong.append((row["name"], anchor))
        self.assertEqual(wrong, [])


def leaf_free(name):
    return re.sub(r"\(.*", "", name).replace(" (deprecated)", "").strip().lower()


if __name__ == "__main__":
    unittest.main()

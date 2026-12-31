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
import fnmatch
import io
import pathlib
import re
import shutil
import tempfile
import unittest

import convert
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
HEADING_KINDS = {
    "properties": "property",
    "shared properties": "property",
    "methods": "method",
    "shared methods": "method",
    "events": "event",
    "delegate methods": "delegate",
}
# Members that an anchor or a summary table misnames. Xojo 2026r4 declares the
# indexed name.
KNOWN_ANCHORS = {
    "mobilecontainer.closepopover",
    "pdfline.endpointstyle",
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
        cls.by_anchor = {
            r["path"].replace(".members.md", ".md").lower(): r
            for r in sorted(cls.members, key=lambda r: leaf_free(r["name"]) == r["path"].partition("#")[2].lower())
            if r["kind"] not in ("constant", "enum value")
        }
        cls.names = {leaf_free(r["name"]) for r in cls.members + cls.pages}
        cls.sources = {}
        cls.corrections = docs.load_corrections()
        # From the mirror, so that a page the converter drops is missed here.
        root = MIRROR / "_sources"
        for path in sorted((root / "api").rglob("*.rst.txt")):
            docname = path.relative_to(root).as_posix()[: -len(".rst.txt")]
            text = path.read_text(encoding="utf-8", errors="replace")
            cls.sources[docname] = [line.expandtabs(4).rstrip() for line in text.splitlines()]

    @classmethod
    def load(cls, name):
        with (cls.dest / name).open(encoding="utf-8", newline="") as file:
            return list(csv.DictReader(file, delimiter="\t", quoting=csv.QUOTE_NONE))

    def test_every_page_is_indexed(self):
        indexed = {row["path"] for row in self.pages}
        self.assertEqual([d for d in self.sources if f"{d}.md" not in indexed], [])

    def test_every_path_lands_on_an_anchor(self):
        anchors, broken = {}, []
        for row in self.members:
            file, _, anchor = row["path"].partition("#")
            if not anchor:
                continue
            if file not in anchors:
                text = (self.dest / file).read_text(encoding="utf-8")
                anchors[file] = set(re.findall(r'<a id="([^"]*)"></a>', text))
            if anchor not in anchors[file]:
                broken.append((row["name"], row["path"]))
        self.assertEqual(broken, [])

    def test_every_correction_still_applies(self):
        """One that does not is out of date: Xojo has fixed the page."""
        notes = {row["note"] for row in self.members + self.pages}
        unused = [
            documented
            for documented, actual, _ in self.corrections
            if not any(
                (f"The documentation calls this {documented}" in note) if actual else False for note in notes
            )
            and (actual or not any(fnmatch.fnmatchcase(r["name"], documented) for r in self.members))
        ]
        signed = {r["name"] for r in self.members if "The documentation gives the signature as" in r["note"]}
        unused += [name for name, _, _ in docs.load_corrections(docs.SIGNATURES) if name not in signed]
        self.assertEqual(unused, [])

    def test_names_marked_for_search_are_indexed(self):
        missing = []
        for docname, lines in self.sources.items():
            for i, line in enumerate(lines):
                if line.strip() != ".. rst-class:: forsearch":
                    continue
                name = next((l.strip() for l in lines[i + 1:] if l.strip()), "")
                # Some labels name another class than the page's.
                own = f"{title(lines)}.{leaf(name)}".lower()
                if re.fullmatch(r"\w+(\.\w+)+(\(.*\))?", name) and not {
                    leaf_free(name), own, docs.corrected(name, self.corrections)[0].lower()
                } & self.names:
                    missing.append((docname, name))
        self.assertEqual({name for _, name in missing}, KNOWN_LABELS)

    def test_members_in_summary_tables_are_indexed(self):
        """Each has the name of its class and exactly the flags of its table."""
        wrong = []
        for docname, lines in self.sources.items():
            declared = {m.group(1).lower() for m in (re.match(r"\.\. _(.+):$", l) for l in lines) if m}
            above = headings(lines)
            for start, header, rows in tables(lines):
                if header[:1] != ["name"] or not {"type", "parameters"} & set(header):
                    continue
                for cells in rows:
                    label = ROLE.match(cells[0])
                    if not label or (label.group(2) or "").lower() not in declared:
                        continue
                    anchor = label.group(2).lower()
                    named = f"{anchor.rpartition('.')[0]}.{label.group(1).strip().lower()}"
                    # "store.find_event" is a second Find, not a wrong link.
                    suffixed = re.fullmatch(re.escape(named) + r"([-_](method|property|event|delegate)|\d+)", anchor)
                    if named in declared and not suffixed:
                        anchor = named
                    if anchor in KNOWN_ANCHORS:
                        continue
                    row = self.by_anchor.get(f"{docname}.md#{anchor}".lower())
                    if not row:
                        wrong.append((docname, label.group(1), "missing"))
                        continue
                    name = f"{title(lines)}.{label.group(1).strip()}"
                    name, _ = docs.corrected(name, self.corrections)
                    if leaf_free(row["name"]) != leaf_free(name):
                        wrong.append((docname, row["name"], name))
                    checked = {h for h, c in zip(header, cells) if "✓" in c}
                    expected = {
                        "read-only": any(h.startswith("read") for h in checked),
                        "shared": above[start].startswith("shared ")
                        or "shared" in checked
                        or (row["kind"] != "delegate" and leaf_free(row["name"]) in convert.SHARED),
                    }
                    kind = HEADING_KINDS.get(above[start])
                    if kind and row["kind"] != kind:
                        wrong.append((docname, row["name"], f"{row['kind']} should be {kind}"))
                    for flag, value in expected.items():
                        if value != (flag in row["flags"].split(",")):
                            wrong.append((docname, row["name"], f"{flag} should be {value}"))
        self.assertEqual(wrong, [])

    def test_constants_and_enumeration_values_are_indexed(self):
        by_page = {}
        for row in self.members:
            page = row["path"].partition("#")[0].replace(".members.md", ".md")
            by_page.setdefault(page[: -len(".md")], {}).setdefault(leaf(row["name"]), []).append(row)
        missing, checked, numbers = [], 0, {}
        renamed = {documented.lower() for documented, actual, _ in self.corrections if actual}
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
                        documented = f"{title(lines)}.{above[start]}.{cells[column].strip()}".lower()
                        if documented in renamed:
                            continue
                        # Old controls list the constants of DragItem.
                        if f"dragitem.{name}" in self.names:
                            continue
                        found = by_page.get(docname, {}).get(name, [])
                        owner = title(lines).lower()
                        if not any(leaf_free(r["name"]).startswith(owner + ".") for r in found):
                            if (docname, name) not in borrowed(found):
                                missing.append((docname, above[start], cells[column]))
                            continue
                        number = next(
                            (c for h, c in zip(header, cells) if h in ("value", "integer value", "error code")), ""
                        )
                        if re.fullmatch(r"-?\d+", number.strip()):
                            numbers.setdefault((docname, name), set()).add(f"= {number.strip()}")
        self.assertGreater(checked, 0)
        self.assertEqual(missing, [])
        wrong = [
            (docname, name, documented)
            for (docname, name), documented in numbers.items()
            if not documented & {row["signature"] for row in by_page[docname][name]}
        ]
        self.assertEqual(wrong, [])

    def test_every_member_name_agrees_with_its_anchor(self):
        wrong = []
        for row in self.members:
            path, _, anchor = row["path"].partition("#")
            if not path.startswith("api/") or row["kind"] in ("constant", "enum value"):
                continue
            if path[: -len(".md")] in convert.NAME_TABLES:
                continue
            # Overloads and name clashes add a suffix to the anchor.
            expected = re.split(r"[./]", leaf_free(anchor))[-1]
            expected = re.sub(r"(?<=\w)([-_](method|property|event|delegate)|\d+)$", "", expected)
            name = re.sub(r"\d+$", "", leaf(row["name"]))
            corrected = row["note"].startswith("The documentation calls this")
            if "." not in row["name"] or name != expected and anchor not in KNOWN_ANCHORS and not corrected:
                wrong.append((row["name"], anchor))
        self.assertEqual(wrong, [])


def borrowed(rows):
    """Values of an enumeration that belongs to another class."""
    return {
        (re.sub(r"(\.members)?\.md#.*", "", r["path"]), leaf(r["name"]))
        for r in rows
        if r["kind"] == "enum value" and r["name"].count(".") > 1
    }


def title(lines):
    """The class a page describes."""
    for line, below in zip(lines, lines[1:]):
        if line.strip() and re.match(r"^([=~*-])\1{2,}$", below) and not re.match(r"^([=~*-])\1{2,}$", line):
            name = re.sub(r" (\(deprecated\)|Module)$", "", line.strip())
            return "System.Cursors" if name == "Cursors" else name
    return ""


def leaf_free(name):
    return re.sub(r"\\?\(.*", "", name).replace(" (deprecated)", "").strip().lower()


if __name__ == "__main__":
    unittest.main()

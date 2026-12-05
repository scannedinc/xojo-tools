"""Every skill's frontmatter description fits the Agent Skills limit."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# The Agent Skills specification allows at most this many characters.
LIMIT = 1024

KEY_RE = re.compile(r"^description:[ \t]*(.*)$")


def fold(lines):
    """Join the lines of a YAML folded block or multi-line plain scalar."""
    out = ""
    breaks = 0
    for line in lines:
        text = line.strip()
        if not text:
            breaks += 1
            continue
        if out:
            out += "\n" * breaks if breaks else " "
        out += text
        breaks = 0
    return out


def description(text):
    """Return the description a host sees. Raise ValueError if unreadable."""
    lines = text.split("\n")
    if lines[0].strip() != "---":
        raise ValueError("no frontmatter")
    try:
        end = lines.index("---", 1)
    except ValueError:
        raise ValueError("frontmatter is not closed")
    front = lines[1:end]
    for i, line in enumerate(front):
        match = KEY_RE.match(line)
        if not match:
            continue
        block = []
        for cont in front[i + 1:]:
            if cont.strip() and not cont.startswith((" ", "\t")):
                break
            block.append(cont)
        value = match.group(1).strip()
        if value in (">", ">-", ">+"):
            return fold(block)
        if value in ("|", "|-", "|+"):
            return "\n".join(ln.strip() for ln in block).strip("\n")
        if value[:1] in (">", "|"):
            raise ValueError("unsupported block scalar header %r" % value)
        if value[:1] in ("'", '"'):
            if block or len(value) < 2 or value[-1] != value[0]:
                raise ValueError("unsupported quoted description")
            if value[0] == '"' and "\\" in value:
                raise ValueError("unsupported escape in description")
            return value[1:-1].replace("''", "'") if value[0] == "'" \
                else value[1:-1]
        return fold([value] + block)
    raise ValueError("no description key")


class FoldingTest(unittest.TestCase):

    def wrap(self, body):
        return "---\nname: x\n%s\nother: y\n---\n# Title\n" % body

    def test_folded_block_joins_lines_with_one_space(self):
        text = self.wrap("description: >-\n  one\n  two\n  three")
        self.assertEqual(description(text), "one two three")

    def test_blank_line_in_folded_block_is_a_line_break(self):
        text = self.wrap("description: >-\n  one\n\n  two")
        self.assertEqual(description(text), "one\ntwo")

    def test_plain_scalar_on_one_line(self):
        self.assertEqual(description(self.wrap("description: one two")),
                         "one two")

    def test_plain_scalar_continued(self):
        text = self.wrap("description: one\n  two")
        self.assertEqual(description(text), "one two")

    def test_quoted_scalar(self):
        self.assertEqual(description(self.wrap('description: "one: two"')),
                         "one: two")

    def test_literal_block_keeps_line_breaks(self):
        text = self.wrap("description: |\n  one\n  two")
        self.assertEqual(description(text), "one\ntwo")

    def test_missing_description_is_an_error(self):
        with self.assertRaises(ValueError):
            description("---\nname: x\n---\n")

    def test_missing_frontmatter_is_an_error(self):
        with self.assertRaises(ValueError):
            description("# Title\n")


class SkillDescriptionTest(unittest.TestCase):

    def test_every_description_fits_the_limit(self):
        skills = sorted(ROOT.glob("plugins/*/skills/*/SKILL.md"))
        self.assertTrue(skills, "no SKILL.md found under plugins/*/skills")
        for path in skills:
            with self.subTest(skill=path.parent.name):
                try:
                    text = description(path.read_text(encoding="utf-8"))
                except ValueError as exc:
                    self.fail("%s: %s" % (path.relative_to(ROOT), exc))
                self.assertTrue(text, "empty description")
                self.assertLessEqual(
                    len(text), LIMIT,
                    "description is %d characters; the limit is %d"
                    % (len(text), LIMIT))


if __name__ == "__main__":
    unittest.main()

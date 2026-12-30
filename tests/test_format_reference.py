"""The bundled file-format reference matches the repository it is copied from.

The source is the main branch of a xojo-file-formats clone: the one that
XOJO_FILE_FORMATS names, or else the one beside this repository. Without a
clone the test is skipped.
"""

import os
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COPY = ROOT / "plugins/xojo/skills/xojo/references/xojo-file-formats"


def git(folder, *args):
    return subprocess.run(["git", "-C", str(folder)] + list(args), check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True).stdout


def source_clone():
    named = os.environ.get("XOJO_FILE_FORMATS")
    if named:
        return Path(named)
    # The common directory, so a worktree finds the main checkout's neighbor.
    common = Path(git(ROOT, "rev-parse", "--git-common-dir").strip())
    return (ROOT / common).resolve().parent.parent / "xojo-file-formats"


class FormatReferenceTests(unittest.TestCase):
    def test_the_copies_match(self):
        source = source_clone()
        if not (source / ".git").exists():
            self.skipTest("no xojo-file-formats clone at %s" % source)
        listing = git(source, "ls-tree", "main", "Documentation/")
        want = {}
        for line in listing.splitlines():
            meta, path = line.split("\t", 1)
            want[Path(path).name] = meta.split()[2]
        have = {p.name: git(ROOT, "hash-object", str(p)).strip()
                for p in COPY.iterdir() if p.is_file() and p.name != ".DS_Store"}
        self.assertTrue(want, "no Documentation/ on main in %s" % source)
        stale = sorted(n for n in want.keys() | have.keys()
                       if want.get(n) != have.get(n))
        self.assertEqual(stale, [], "copy Documentation/ from %s again" % source)


if __name__ == "__main__":
    unittest.main()

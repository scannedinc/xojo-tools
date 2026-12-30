"""Read a .xojo_project manifest: which project item a file on disk belongs to.

reload --file needs the IDE's name for an edited file, and the manifest is
the only place that says it. The IDE addresses an item by its Navigator path,
each ancestor's name joined with dots -- "Utils.Inner.Beta" for a class in
folder Inner inside folder Utils, "Tools.Gamma" for a class in module Tools
(verified on Xojo 2026r3 beta 68031). The hierarchy comes from the parent IDs,
never from the directory depth of the path field: a folder name may itself
contain "/", which becomes a directory separator on disk but is not one in
the Navigator.
"""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass
from typing import Dict, List, Optional

from .constants import *  # noqa: F401,F403

# <Kind>=<Name>;<RelativePath>;&h<ID>;&h<ParentID>;<Boolean>, the same row
# grammar xojo-lint validates (xojo_lint.py ITEM_ROW_RE). Setting rows such as
# AppIcon=App.xojo_resources;&h0 do not match: they carry no ID pair.
_ITEM_ROW_RE = re.compile(
    r"^(?P<kind>[A-Za-z][A-Za-z0-9_]*)=(?P<name>[^;]*);(?P<path>[^;]*);"
    r"&h(?P<item>[0-9A-Fa-f]+);&h(?P<parent>[0-9A-Fa-f]+);"
    r"(?:true|false)(?:;[^;]*)*$")

# ReloadProjectItem cannot reload an external item in XML format: it returns
# False as if the item did not exist, and the IDE keeps its old copy. A
# whole-project ReloadProject does pick the file up.
XML_EXTERNAL_SUFFIX = ".xojo_xml_code"


@dataclass
class ManifestItem:
    kind: str
    name: str
    rel_path: str
    item_id: int
    parent_id: int
    nav_path: str = ""

    @property
    def xml_external(self) -> bool:
        return self.rel_path.lower().endswith(XML_EXTERNAL_SUFFIX)

    @property
    def build_automation(self) -> bool:
        """ReloadProjectItem returns False for it (2026r3.1, macOS)."""
        return self.kind == "BuildSteps"


def load_manifest(project_path: str) -> List[ManifestItem]:
    """Every item row of the manifest, each with its dotted Navigator path."""
    try:
        with open(project_path, "rb") as f:
            text = f.read().decode("utf-8", errors="replace")
    except OSError as e:
        raise XojoError("cannot read the project manifest %s: %s"
                        % (project_path, e.strerror or e))
    items: List[ManifestItem] = []
    for line in text.splitlines():
        m = _ITEM_ROW_RE.match(line.strip())
        if m:
            items.append(ManifestItem(
                m.group("kind"), m.group("name"), m.group("path"),
                int(m.group("item"), 16), int(m.group("parent"), 16)))
    by_id = {it.item_id: it for it in items}
    for it in items:
        it.nav_path = _nav_path(it, by_id)
    return items


def _nav_path(item: ManifestItem, by_id: Dict[int, ManifestItem]) -> str:
    names = [item.name]
    seen = {item.item_id}
    parent = by_id.get(item.parent_id) if item.parent_id else None
    while parent is not None and parent.item_id not in seen:
        # A cycle or an unresolved parent is a broken manifest; stop there
        # rather than loop -- Xojo itself resets such parents to the root.
        seen.add(parent.item_id)
        names.append(parent.name)
        parent = by_id.get(parent.parent_id) if parent.parent_id else None
    return ".".join(reversed(names))


def same_file(a: Optional[str], b: str) -> bool:
    """Whether two paths name the same file.

    samefile is the robust comparison (file identity: symlinks, case, 8.3
    names -- the IDE reports C:\\Users\\JOHNDO~1\\...\\MYAPP~1.XOJ) but needs
    both paths to exist and can raise. The fallback normalizes NFC -- a macOS
    filesystem hands the IDE NFD while the terminal produces NFC -- and
    normcase, for Windows.
    """
    if not a:
        return False
    try:
        return os.path.samefile(a, b)
    except OSError:
        def norm(p: str) -> str:
            return unicodedata.normalize(
                "NFC", os.path.normcase(os.path.realpath(p)))
        return norm(a) == norm(b)


def item_for_file(project_path: str, file_path: str,
                  items: List[ManifestItem]) -> Optional[ManifestItem]:
    """The item whose file is FILE_PATH, or None when no row names it.

    Paths in the manifest are relative to the manifest itself, with "/"
    separators on every platform. Folder rows name a directory, not an item
    file, so they never match.
    """
    base = os.path.dirname(os.path.abspath(project_path))
    for it in items:
        if it.kind == "Folder" or not it.rel_path:
            continue
        candidate = os.path.normpath(
            os.path.join(base, it.rel_path.replace("/", os.sep)))
        if same_file(candidate, file_path):
            return it
    return None


def bare_name(item: ManifestItem, items: List[ManifestItem]) -> Optional[str]:
    """The item's own name, or None when another item shares it."""
    same = [it for it in items if it.name.lower() == item.name.lower()]
    return item.name if len(same) == 1 else None


def item_for_name(name: str,
                  items: List[ManifestItem]) -> Optional[ManifestItem]:
    """The item an --item value names: its dotted path, else its bare name.

    ReloadProjectItem matches either form without regard to case, so the
    lookup does too. It only decides whether the item is an XML external;
    an unknown name is left for the IDE to judge.
    """
    wanted = name.strip().lower()
    candidates = [it for it in items if it.kind != "Folder"]
    for it in candidates:
        if it.nav_path.lower() == wanted:
            return it
    for it in candidates:
        if it.name.lower() == wanted:
            return it
    # The IDE also accepts a path that starts part way down.
    partial = [it for it in candidates if it.nav_path.lower().endswith("." + wanted)]
    return partial[0] if len(partial) == 1 else None


__all__ = [
    "ManifestItem",
    "XML_EXTERNAL_SUFFIX",
    "bare_name",
    "item_for_file",
    "item_for_name",
    "load_manifest",
    "same_file",
]

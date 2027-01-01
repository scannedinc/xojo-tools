"""The Analysis Warnings settings in a project's .xojo_uistate file.

The xojo skill's xojo-uistate.md documents the record. The IDE reads it when
it opens the project and writes it when it closes the project.
"""

from __future__ import annotations

import os
import struct
from typing import Dict, Optional

from .constants import *  # noqa: F401,F403

# -2 has no checkbox of its own and goes with 2. 15 is unassigned.
WARNING_CODES = (*range(1, 15), 16, -2)

_HEADER = b"WrnPGrup"


def uistate_path(project: str) -> str:
    """The UI state file the IDE keeps for a .xojo_project."""
    folder, name = os.path.split(project)
    stem, ext = os.path.splitext(name)
    if ext.lower() != ".xojo_project":
        raise XojoError("--all-warnings needs a project in Xojo Project "
                        "format (.xojo_project)")
    # The IDE cuts a name at a dot. With several, which one is not known.
    cuts = [os.path.join(folder, ".%s.xojo_uistate" % cut)
            for cut in (stem.split(".")[0], stem.rsplit(".", 1)[0])]
    return next((p for p in cuts if os.path.exists(p)), cuts[0])


def all_warnings_on(data: bytes) -> bytes:
    """The UI state with every warning reported, and nothing else changed."""
    start = data.find(_HEADER)
    before, after, codes = b"", data, set(WARNING_CODES)
    group = 1
    while struct.pack(">I", group) in data:
        group += 1
    if start >= 0:
        try:
            length, group = struct.unpack_from(">II", data, start + 8)
            end = start + 12 + length
            entries = data[start + 16:end]
            if (data[end:end + 12] != b"EndGInt " + struct.pack(">I", group)
                    or len(entries) % 24):
                raise ValueError
            for at in range(0, len(entries), 24):
                name, code, value, _ = struct.unpack_from(">8si8si", entries, at)
                if (name, value) != (b"nameInt ", b"dataInt "):
                    raise ValueError
                codes.add(code)
        except (ValueError, struct.error):
            raise XojoError("the warning settings in the project's "
                            ".xojo_uistate file are not in a known form, so "
                            "--all-warnings left them alone") from None
        before, after = data[:start], data[end + 12:]
    body = b"".join(struct.pack(">8si8si", b"nameInt ", code, b"dataInt ", 1)
                    for code in sorted(codes))
    return (before + _HEADER + struct.pack(">II", 4 + len(body), group) + body
            + b"EndGInt " + struct.pack(">I", group) + after)


def _read(path: str) -> Optional[bytes]:
    # A downloaded project could point its file at one outside the project.
    if os.path.islink(path):
        raise XojoError("%s is a symbolic link, so --all-warnings will not "
                        "use it" % path)
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except FileNotFoundError:
        return None


def _write(path: str, data: bytes) -> None:
    # Replaced in one step, so an interrupted write cannot truncate the file.
    temporary = path + ".tmp"
    if os.path.lexists(temporary):
        os.remove(temporary)
    with open(temporary, "xb") as fh:
        fh.write(data)
    os.replace(temporary, path)


class AllWarnings:
    """Turns every warning on for one session, then puts the file back.

    The user's file is kept beside the original until the project is known
    to be closed, so a session that breaks off cannot lose the settings.
    """

    def __init__(self, project: str) -> None:
        self.path = uistate_path(project)
        self.backup = self.path[:-len(".xojo_uistate")] + (
            ".before-all-warnings.xojo_uistate")
        self.applied = False
        # A backup that is already here is from a session that broke off.
        self.recovered = os.path.exists(self.backup)

    def apply(self) -> None:
        """Call with the project closed, right before it opens."""
        original = _read(self.backup)
        if original is None:
            original = _read(self.path) or b""
        patched = all_warnings_on(original)
        _write(self.backup, original)
        self.applied = True
        _write(self.path, patched)

    def restore(self, closed: bool) -> None:
        """Put the user's file back; keep the backup unless CLOSED."""
        if not self.applied:
            return
        original = _read(self.backup) or b""
        if original:
            _write(self.path, original)
        elif os.path.exists(self.path):
            os.remove(self.path)
        if closed:
            os.remove(self.backup)
            self.applied = False

    def before_retry(self) -> None:
        """Call before closing a copy that turned out to be open already.

        Closing it can write the user's current settings, which the next
        apply() must then read.
        """
        self.restore(closed=not self.recovered)

    def result(self) -> Dict[str, object]:
        """What the JSON document says about the settings."""
        return {"restored": not self.applied,
                "backup": self.backup if self.applied else None}


__all__ = [
    "AllWarnings",
    "WARNING_CODES",
    "all_warnings_on",
    "uistate_path",
]

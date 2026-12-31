"""The IDE settings xojoctl can read and change, in the Windows registry."""

from __future__ import annotations

from typing import Optional

from .constants import *  # noqa: F401,F403

SETTINGS_KEY = r"Software\Xojo\Xojo"
# Stored the other way around: 1 quits, 0 keeps running.
QUIT_VALUE = "Quit when last window closed"

SETTINGS = {
    "keep-running": "Keep Xojo running after its last window closes",
}


def read_keep_running() -> Optional[bool]:
    """None when Xojo has never saved the setting."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SETTINGS_KEY) as key:
            value, _ = winreg.QueryValueEx(key, QUIT_VALUE)
    except FileNotFoundError:
        return None
    return not value


def write_keep_running(keep: bool) -> None:
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, SETTINGS_KEY, 0,
                            winreg.KEY_SET_VALUE) as key:
        winreg.SetValueEx(key, QUIT_VALUE, 0, winreg.REG_DWORD,
                          0 if keep else 1)


__all__ = [
    "QUIT_VALUE",
    "SETTINGS",
    "SETTINGS_KEY",
    "read_keep_running",
    "write_keep_running",
]

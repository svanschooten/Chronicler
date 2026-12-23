"""
Starting with Windows, for this user only. See docs/runtime-build.md.

The entry in the registry is the only record: Chronicler's own settings do not repeat it, so
the two cannot disagree. It names the executable the user started, which a release passes on
in `PYAPP`. An update is a new file, so `refresh` corrects the entry at every start.
"""

import logging
import os
import subprocess
import sys
from pathlib import Path

from chronicler.core.config import config_file_override

if sys.platform == "win32":
    import winreg

logger = logging.getLogger(__name__)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
ENTRY = "Chronicler"
MINIMIZED = "--minimized"


def command() -> str | None:
    """
    What Windows has to run, or None where this cannot work: on another system, from source,
    and from `Chronicler-cli.exe`, which would open a console window at every sign-in.
    """
    launcher = os.environ.get("PYAPP", "")
    if sys.platform != "win32" or Path(sys.executable).name.lower() != "pythonw.exe":
        return None
    if not Path(launcher).is_absolute():
        # Up to 1.2.6 the launcher did not say where it is.
        return None
    config = config_file_override()
    options = ["--config", str(config.resolve())] if config is not None else []
    return subprocess.list2cmdline([launcher, *options, MINIMIZED])


def _entry() -> str | None:
    if sys.platform == "win32":
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
                return str(winreg.QueryValueEx(key, ENTRY)[0])
        except FileNotFoundError:
            pass
    return None


def is_on() -> bool:
    return _entry() is not None


def turn_on() -> None:
    """Raises OSError when the registry refuses it."""
    wanted = command()
    if sys.platform == "win32" and wanted is not None:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.SetValueEx(key, ENTRY, 0, winreg.REG_SZ, wanted)


def turn_off() -> None:
    """Raises OSError when the registry refuses it."""
    if sys.platform == "win32" and is_on():
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, access=winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, ENTRY)


def refresh() -> None:
    """Points an existing entry at the executable that runs now: the user moved or updated it."""
    wanted = command()
    if wanted is None:
        return
    try:
        if _entry() not in (None, wanted):
            logger.info("Starting with Windows now uses this copy of Chronicler")
            turn_on()
    except OSError:
        logger.warning("Could not correct the entry that starts Chronicler", exc_info=True)

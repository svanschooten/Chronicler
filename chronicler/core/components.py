"""
The optional features of a release: finding, installing, removing and activating them.

A set of components is one folder of packages, named after a hash of the locks it came from.
Only one is active. See docs/runtime-build.md.
"""

import hashlib
import importlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path

import platformdirs

from chronicler.core.extras import COMPONENT_LOCKS, EXTRAS, InstallResult, is_component, tail
from chronicler.core.file_lock import HELD_ELSEWHERE, lock, lock_shared, unlock

logger = logging.getLogger(__name__)

ACTIVE_FILE_NAME = "active"
RECORD_FILE_NAME = "installed.json"
LOCK_FILE_NAME = ".install.lock"
IN_USE_FILE_NAME = ".in-use"
"""Inside a set. Every process that uses the set keeps it open, with a shared lock."""

STAGING_PREFIX = ".staging-"
OLD_PREFIX = ".old-"
_SET_NAME = re.compile(r"cp\d+-[0-9a-f]{16}")

_loaded: set[str] = set()
"""The components this process can import. A removed one stays here until the restart."""

_loaded_outdated: set[str] = set()
"""Those of `_loaded` that came from an outdated set. An update only works after a restart."""

_held: dict[Path, int] = {}
"""The open `.in-use` file of each set this process uses."""


class _ChangeRunningError(Exception):
    """Another install or removal is running, in this process or another one."""


def components_root() -> Path:
    return platformdirs.user_data_path("Chronicler", appauthor=False) / "components"


def lock_files(names: Iterable[str]) -> list[Path]:
    folder = Path(sys.prefix) / COMPONENT_LOCKS
    return [folder / f"component-{name}.lock" for name in sorted(set(names))]


def set_key(names: Iterable[str]) -> str:
    digest = hashlib.sha256()
    for path in lock_files(names):
        digest.update(path.name.encode() + path.read_bytes())
    return f"cp{sys.version_info.major}{sys.version_info.minor}-{digest.hexdigest()[:16]}"


def active_dir() -> Path | None:
    pointer = components_root() / ACTIVE_FILE_NAME
    if not pointer.is_file():
        return None
    target = components_root() / pointer.read_text().strip()
    return target if target.is_dir() else None


def activate() -> None:
    """
    Puts the active set on the import path, last: the runtime's own packages always win. It is
    marked as in use, so that no other process deletes it.
    """
    target = active_dir()
    while target is not None and not _hold(target) and (now := active_dir()) != target:
        # Replaced, and maybe deleted, between reading the name and marking it.
        target = now
    if target is None:
        return
    names = set(installed())
    if outdated():
        _loaded_outdated.update(names - _loaded)
    _loaded.update(names)
    if str(target) not in sys.path:
        sys.path.append(str(target))
        importlib.invalidate_caches()


def _hold(target: Path) -> bool:
    """Marks a set as in use by this process, until it ends. False when that did not work."""
    if target in _held:
        return True
    try:
        fd = os.open(target / IN_USE_FILE_NAME, os.O_RDWR | os.O_CREAT, 0o644)
    except OSError as error:
        logger.debug(f"Could not mark {target} as in use: {error}")
        return False
    try:
        lock_shared(fd)
    except OSError as error:
        logger.debug(f"Could not mark {target} as in use: {error}")
    if active_dir() != target:
        os.close(fd)
        return False
    _held[target] = fd
    return True


def installed() -> list[str]:
    """
    The components the user asked for, from the record next to the active set. A component
    this version has no lock for is left out, since it cannot be installed again.
    """
    target = active_dir()
    if target is None:
        return []
    names = _recorded(target)
    if names is None:
        names = _found_by_modules(target)
    return sorted(name for name in names if name in EXTRAS and is_component(name))


def available() -> list[str]:
    """The components that work in this process: also one that was removed since it started."""
    return sorted({*installed(), *_loaded})


def removed_after_restart() -> list[str]:
    """The removed components that this process still has: loaded code cannot be unloaded."""
    return sorted(_loaded.difference(installed()))


def outdated() -> bool:
    """
    Whether the active set came from older locks: installing the same components now would
    give another set. An update of Chronicler does that when it brings newer versions.
    """
    target = active_dir()
    names = installed()
    return target is not None and bool(names) and set_key(_needed(names)) != target.name


def updated_after_restart() -> list[str]:
    """The updated components of which this process still has the old version."""
    return [] if outdated() else sorted(_loaded_outdated.intersection(installed()))


def _recorded(target: Path) -> list[str] | None:
    """What the record says is in `target`, or None when it is missing or about another set."""
    try:
        record = json.loads((components_root() / RECORD_FILE_NAME).read_text(encoding="utf-8"))
        if record["set"] == target.name:
            return [str(name) for name in record["components"]]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def _found_by_modules(target: Path) -> list[str]:
    """
    For a set from a version that kept no record. It cannot tell transcription and
    normalization apart: transcription brings the packages of both.
    """
    return [
        name
        for name, extra in EXTRAS.items()
        if all(
            (target / module).is_dir() or (target / f"{module}.py").is_file()
            for module in extra.modules
        )
    ]


def _locked_packages(name: str) -> set[str]:
    """The `package==version` pins in a component's lock."""
    (path,) = lock_files([name])
    return set(re.findall(r"^[^\s#=]+==[^\s;\\]+", path.read_text(), re.MULTILINE))


def _without_covered(names: list[str]) -> list[str]:
    """
    `names` without the components that another one brings in full, as transcription does
    normalization. They would add nothing but a different set name, and so a second copy.
    """
    packages = {name: _locked_packages(name) for name in names}
    kept: list[str] = []
    covered: set[str] = set()
    for name in sorted(names, key=lambda name: (-len(packages[name]), name)):
        if not packages[name] <= covered:
            kept.append(name)
            covered |= packages[name]
    return kept


def _needed(names: list[str]) -> list[str]:
    """The components to install for a set that offers `names`."""
    # Earlier versions named the set after every component; one that is there is still good.
    if (components_root() / set_key(names)).is_dir():
        return names
    return _without_covered(names)


def install(names: Iterable[str], show_output: bool = False) -> InstallResult:
    """
    Adds `names` to the components that are installed, reporting rather than raising when it
    does not work. The new ones can be imported right away. `show_output` leaves pip's
    progress to the terminal instead of returning it.
    """
    wanted = set(names)
    unknown = sorted(name for name in wanted if not is_component(name))
    if unknown:
        return InstallResult(ok=False, output=f"unknown component(s): {', '.join(unknown)}")
    result = _change(lambda: _switch_to(sorted({*wanted, *installed()}), show_output))
    if result.ok:
        activate()
    return result


def remove(names: Iterable[str], show_output: bool = False) -> InstallResult:
    """
    Makes a set of the components that are left and makes that the active one. A process that
    runs keeps what it has until it is started again. `clean_up()` deletes the old set.
    """
    unwanted = set(names)

    def change() -> InstallResult:
        now = installed()
        absent = sorted(unwanted.difference(now))
        if absent:
            return InstallResult(ok=False, output=f"not installed: {', '.join(absent)}")
        return _switch_to([name for name in now if name not in unwanted], show_output)

    return _change(change)


def _change(change: Callable[[], InstallResult]) -> InstallResult:
    try:
        components_root().mkdir(parents=True, exist_ok=True)
        with _one_at_a_time():
            return change()
    except _ChangeRunningError:
        return InstallResult(
            ok=False, output="Components are already being installed or removed. Try again later."
        )
    except (OSError, subprocess.SubprocessError) as error:
        logger.warning("Changing the components failed", exc_info=True)
        return InstallResult(ok=False, output=str(error))


def clean_up() -> None:
    """
    Deletes the sets that are not active, and what an interrupted install or clean-up left. A
    set that another running Chronicler uses stays: it may still load a module from it.

    A set is renamed before it is deleted. One that is there is used as it is, so an
    interrupted deletion must not leave half of one under its own name.
    """
    root = components_root()
    if not root.is_dir():
        return
    try:
        with _one_at_a_time():
            active = active_dir()
            for path in list(root.iterdir()):
                if path.name.startswith(STAGING_PREFIX):
                    _rename_old(path)
                elif _SET_NAME.fullmatch(path.name) and path.is_dir() and path != active:
                    _retire(path)
        # Can take a while, so an install does not have to wait for it.
        for path in list(root.iterdir()):
            if path.name.startswith(OLD_PREFIX):
                shutil.rmtree(path, ignore_errors=True)
    except _ChangeRunningError:
        logger.debug("Not cleaning up the components: they are being changed")
    except OSError as error:
        logger.warning(f"Could not clean up the components: {error}")


def _retire(target: Path) -> None:
    """Puts a set away to be deleted, unless a process uses it."""
    try:
        if sys.platform == "win32":
            # Refused while a process has a file in it open.
            _rename_old(target)
        else:
            fd = os.open(target / IN_USE_FILE_NAME, os.O_RDWR | os.O_CREAT, 0o644)
            try:
                lock(fd)
                _rename_old(target)
            finally:
                os.close(fd)
        logger.info(f"Deleting components that are no longer used: {target.name}")
    except OSError as error:
        logger.debug(f"Keeping {target.name}: {error}")


def _rename_old(path: Path) -> None:
    path.rename(path.with_name(f"{OLD_PREFIX}{path.name}-{os.getpid()}"))


def _switch_to(names: list[str], show_output: bool) -> InstallResult:
    """Makes a set of exactly `names` the active one, installing it if it is not there."""
    root = components_root()
    if not names:
        (root / ACTIVE_FILE_NAME).unlink(missing_ok=True)
        return InstallResult(ok=True, output="no components are installed")
    needed = _needed(names)
    final = root / set_key(needed)
    if not final.is_dir():
        staging = root / f"{STAGING_PREFIX}{final.name}"
        shutil.rmtree(staging, ignore_errors=True)
        returncode, output = _pip_install(needed, staging, show_output)
        if returncode != 0:
            shutil.rmtree(staging, ignore_errors=True)
            logger.warning(f"Installing {', '.join(names)} failed: {output}")
            return InstallResult(ok=False, output=output or "pip could not install them.")
        staging.rename(final)

    # The record first: until the pointer follows, it is about another set and is ignored.
    _replace(
        root / RECORD_FILE_NAME, json.dumps({"set": final.name, "components": names}, indent=2)
    )
    _replace(root / ACTIVE_FILE_NAME, final.name)
    logger.info(f"Installed components: {', '.join(names)}")
    return InstallResult(ok=True, output=f"installed components: {', '.join(names)}")


def _pip_install(names: list[str], target: Path, show_output: bool) -> tuple[int, str]:
    command = [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--isolated",
        "--disable-pip-version-check",
        "--no-warn-script-location",
        "--require-hashes",
        "--no-deps",
        "--only-binary",
        ":all:",
        "--target",
        str(target),
    ]
    for path in lock_files(names):
        command += ["-r", str(path)]
    if show_output:
        return subprocess.run(command).returncode, ""
    completed = subprocess.run(
        command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        errors="replace",
        # The Windows desktop has no console, so pip would open one.
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    return completed.returncode, tail(completed.stdout)


def _replace(path: Path, text: str) -> None:
    """Writes a file in one step, so an interrupted write leaves the old one."""
    partial = path.with_name(f"{path.name}.part")
    partial.write_text(text, encoding="utf-8")
    os.replace(partial, path)


@contextmanager
def _one_at_a_time() -> Iterator[None]:
    fd = os.open(components_root() / LOCK_FILE_NAME, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        try:
            lock(fd)
        except OSError as error:
            if error.errno in HELD_ELSEWHERE:
                raise _ChangeRunningError from error
            raise
        try:
            yield
        finally:
            unlock(fd)
    finally:
        os.close(fd)

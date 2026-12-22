"""
The optional features of a release: finding, installing and activating them.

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
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path

import platformdirs

from chronicler.core.extras import COMPONENT_LOCKS, EXTRAS, InstallResult, is_component, tail
from chronicler.core.file_lock import HELD_ELSEWHERE, lock, unlock

logger = logging.getLogger(__name__)

ACTIVE_FILE_NAME = "active"
RECORD_FILE_NAME = "installed.json"
LOCK_FILE_NAME = ".install.lock"


class _InstallRunningError(Exception):
    """Another install is running, in this process or another one."""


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
    """Puts the active set on the import path, last: the runtime's own packages always win."""
    target = active_dir()
    if target is not None and str(target) not in sys.path:
        sys.path.append(str(target))
        importlib.invalidate_caches()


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
    try:
        components_root().mkdir(parents=True, exist_ok=True)
        with _one_at_a_time():
            result = _install(sorted({*wanted, *installed()}), show_output)
        if result.ok:
            activate()
        return result
    except _InstallRunningError:
        return InstallResult(ok=False, output="Components are already being installed.")
    except (OSError, subprocess.SubprocessError) as error:
        logger.warning("Installing components failed", exc_info=True)
        return InstallResult(ok=False, output=str(error))


def _install(names: list[str], show_output: bool) -> InstallResult:
    root = components_root()
    # Earlier versions named the set after every component; one that is there is still good.
    needed = names if (root / set_key(names)).is_dir() else _without_covered(names)
    final = root / set_key(needed)
    if not final.is_dir():
        staging = root / f".staging-{final.name}"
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
                raise _InstallRunningError from error
            raise
        try:
            yield
        finally:
            unlock(fd)
    finally:
        os.close(fd)

"""The optional extras, what each one needs, and installing one on demand."""

import ctypes.util
import importlib
import logging
import os
import shlex
import subprocess
import sys
import sysconfig
from dataclasses import dataclass, field
from pathlib import Path

from chronicler.i18n import t

logger = logging.getLogger(__name__)

INSTALL_TIMEOUT_SECONDS = 900
COMPONENT_LOCKS = Path("share") / "chronicler" / "locks"


@dataclass(frozen=True)
class Extra:
    """
    One optional dependency group, as declared in pyproject.toml. `modules` are what its
    guard imports, one per package the feature imports directly; `requirements` are the
    group's entries exactly as pyproject.toml lists them.
    """

    name: str
    modules: tuple[str, ...]
    requirements: tuple[str, ...]
    download_mb: int
    system_packages: tuple[str, ...] = ()
    system_library: str = ""
    has_note: bool = False
    apt_hint: str = field(default="", repr=False)

    @property
    def purpose(self) -> str:
        """What the extra is for, in the interface language - `extras.purposes.<name>`."""
        return t(f"extras.purposes.{self.name}")

    @property
    def note(self) -> str:
        """An aside shown with the install prompt, or "" - `extras.notes.<name>`."""
        return t(f"extras.notes.{self.name}") if self.has_note else ""

    @property
    def pip_extra(self) -> str:
        return f"chronicler[{self.name}]"

    @property
    def requirements_text(self) -> str:
        """The requirements on one line, for messages."""
        return ", ".join(self.requirements)


EXTRAS: dict[str, Extra] = {
    "transcription": Extra(
        name="transcription",
        modules=("faster_whisper",),
        requirements=("faster-whisper>=1.1,<2", "av>=12,<19"),
        download_mb=120,
        has_note=True,
    ),
    "normalization": Extra(
        name="normalization",
        modules=("av", "numpy"),
        requirements=("av>=12,<19", "numpy>=1.26,<3"),
        download_mb=50,
    ),
    "llm": Extra(
        name="llm",
        modules=("llama_cpp",),
        requirements=("llama-cpp-python>=0.3,<1",),
        download_mb=30,
    ),
    "recording": Extra(
        name="recording",
        modules=("sounddevice",),
        requirements=("sounddevice>=0.4,<1",),
        download_mb=1,
        system_packages=("libportaudio2",),
        system_library="portaudio",
        apt_hint="sudo apt install libportaudio2",
    ),
    "server": Extra(
        name="server",
        modules=("fastapi", "uvicorn", "python_multipart"),
        requirements=(
            "fastapi>=0.141.1,<1",
            "uvicorn[standard]>=0.30,<1",
            "python-multipart>=0.0.13",
        ),
        download_mb=10,
    ),
}


SETTINGS_COMPONENTS = ("transcription", "normalization", "recording", "server")
"""What the settings page can install. `llm` has no wheels to install."""

refers_to_settings = False
"""
Whether messages refer to the settings page. The desktop turns it on when it starts; a server
and the command line have no such page, so there they name a command.
"""


@dataclass(frozen=True)
class InstallResult:
    ok: bool
    output: str


def get_extra(name: str) -> Extra:
    try:
        return EXTRAS[name]
    except KeyError as error:
        raise KeyError(f"Unknown extra {name!r}") from error


def is_available(name: str) -> bool:
    """
    Whether all of `name`'s modules can actually be imported right now.

    A real import, not a find_spec check: a binding whose system library is absent
    imports and then raises. See docs/optional-extras.md.
    """
    return import_error(name) is None


def import_error(name: str) -> Exception | None:
    """
    What importing `name`'s modules raises right now, or None when they all import.

    In a release a component also has to be one the user installed: transcription brings
    everything normalization imports, and they are separate components.
    """
    if is_component(name):
        # Here, because that module needs this one.
        from chronicler.core import components

        if name not in components.available():
            return ImportError(f"The {name} component is not installed")
    try:
        for module in get_extra(name).modules:
            importlib.import_module(module)
    except Exception as error:
        logger.debug(f"Extra {name!r} is unavailable", exc_info=True)
        return error
    return None


def download_estimate(name: str) -> str:
    return f"~{get_extra(name).download_mb} MB"


def missing_message(name: str, error: BaseException | None = None) -> str:
    """What to tell the user when `name` is needed and not there."""
    extra = get_extra(name)

    if extra.system_packages and error is not None and not isinstance(error, ImportError):
        return (
            f"{extra.purpose} needs the system library "
            f"{', '.join(extra.system_packages)}, which is not installed "
            f"({extra.apt_hint})."
        )

    if refers_to_settings and name in SETTINGS_COMPONENTS:
        if error is None or isinstance(error, ImportError):
            return _not_installed(name)
        return _not_possible(name, error)

    if is_embedded_runtime():
        if not is_component(name):
            return f"{extra.purpose} is not included in this build of Chronicler."
        # The names the release workflow gives the files. The Windows desktop executable
        # has no console, so there the command needs the other one.
        program = "Chronicler-cli.exe" if sys.platform == "win32" else "./Chronicler"
        system = ""
        if extra.system_packages and sys.platform != "win32":
            system = f"It also needs {', '.join(extra.system_packages)} ({extra.apt_hint}). "
        return (
            f"{extra.purpose} is a downloadable component. {system}Install it from a "
            f"terminal, then start Chronicler again: {program} components install {extra.name}"
        )

    message = f"{extra.purpose} requires the '{extra.name}' extra ({extra.pip_extra})."
    if extra.system_packages:
        message += f" On Linux it also needs {', '.join(extra.system_packages)} ({extra.apt_hint})."
    return message


def _not_installed(name: str) -> str:
    return t("extras.not_installed", name=t(f"extras.names.{name}"))


def _not_possible(name: str, error: BaseException) -> str:
    return f"{get_extra(name).purpose} is not possible here: {error}"


def unavailable_message(name: str, error: BaseException | None = None) -> str:
    """
    Why `name` does not work on this machine, for a control that is greyed out: that cannot be
    clicked, so its tooltip is the only place to say what to do. `error` is what
    `import_error()` returned; without it the component is simply not there.
    """
    if error is None or isinstance(error, ImportError):
        message = _not_installed(name)
        if lacks_system_library(name):
            message += f" {t('extras.system_library')} {get_extra(name).apt_hint}"
        return message
    if isinstance(error, OSError):
        return missing_message(name, error)
    # Installed, and its library too: PortAudio without a sound server, for one.
    return _not_possible(name, error)


def is_embedded_runtime() -> bool:
    """
    Whether this is the embedded-runtime build, recognised by the component locks it ships.
    See docs/runtime-build.md.
    """
    return (Path(sys.prefix) / COMPONENT_LOCKS).is_dir()


def is_component(name: str) -> bool:
    """Whether the embedded runtime can download `name` as a component."""
    return (Path(sys.prefix) / COMPONENT_LOCKS / f"component-{name}.lock").is_file()


def can_install() -> bool:
    """
    Whether this interpreter's environment can be written to by pip.

    Not in the embedded runtime: pip works there, but an unpinned package installed into it
    is gone after the next update. Components install from the locks it ships instead.
    """
    if is_embedded_runtime():
        return False
    if sys.prefix != sys.base_prefix:
        return True
    purelib = sysconfig.get_paths().get("purelib")
    return purelib is not None and os.access(purelib, os.W_OK)


def is_installable(name: str) -> bool:
    """Whether `install(name)` can work here: as a component in a release, else with pip."""
    return is_component(name) if is_embedded_runtime() else can_install()


def lacks_system_library(name: str) -> bool:
    """
    Whether `name` needs a library of the operating system that is not there. Only on Linux:
    the Windows and macOS packages bring it along. It works before `name` is installed too,
    and starts a process to look, so call it off the event loop.
    """
    library = get_extra(name).system_library
    return (
        sys.platform.startswith("linux")
        and bool(library)
        and ctypes.util.find_library(library) is None
    )


def install_command(name: str) -> list[str]:
    """
    The requirement is installed directly rather than as `chronicler[<name>]`: Chronicler
    is not published, so resolving itself from an index would fail. See
    docs/optional-extras.md.
    """
    return [sys.executable, "-m", "pip", "install", *get_extra(name).requirements]


def install_command_text(name: str) -> str:
    """The same command, to type in a terminal."""
    command = install_command(name)
    return subprocess.list2cmdline(command) if sys.platform == "win32" else shlex.join(command)


def _install_component(name: str) -> InstallResult:
    # Here, because that module needs this one.
    from chronicler.core import components

    result = components.install([name])
    if not result.ok:
        return result
    error = import_error(name)
    if error is None:
        return result
    if isinstance(error, ImportError):
        return InstallResult(ok=False, output=str(error))
    return InstallResult(ok=False, output=unavailable_message(name, error))


def install(name: str) -> InstallResult:
    """Installs one extra, reporting rather than raising when it does not work."""
    extra = get_extra(name)
    if is_component(name):
        return _install_component(name)
    command = install_command(name)
    logger.info(f"Installing the {extra.name} extra: {' '.join(command)}")

    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=INSTALL_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.SubprocessError) as error:
        return InstallResult(ok=False, output=str(error))

    output = tail(completed.stdout, completed.stderr)
    if completed.returncode != 0:
        logger.warning(f"Installing {extra.name} failed: {output}")
        return InstallResult(ok=False, output=output)

    importlib.invalidate_caches()
    if not is_available(name):
        return InstallResult(ok=False, output=missing_message(name, OSError(output)))

    logger.info(f"The {extra.name} extra is now available")
    return InstallResult(ok=True, output=output)


def tail(stdout: str | None, stderr: str | None = None, lines: int = 8) -> str:
    """The last few lines of pip's own output, which is where its reason lives."""
    combined = "\n".join(part.strip() for part in (stdout, stderr) if part and part.strip())
    return "\n".join(combined.splitlines()[-lines:])

"""Installing components in the embedded runtime, with pip replaced by one that makes modules."""

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from chronicler.core import components, extras

# What each lock holds, as modules. Transcription brings all of normalization, as the real
# locks do.
LOCKED = {
    "transcription": ("faster_whisper", "av", "numpy"),
    "normalization": ("av", "numpy"),
    "recording": ("sounddevice",),
    "server": ("fastapi", "uvicorn", "python_multipart"),
}


def _write_lock(locks: Path, component: str, version: int = 1) -> None:
    lines = [f"{module}=={version} \\\n    --hash=sha256:0\n" for module in LOCKED[component]]
    (locks / f"component-{component}.lock").write_text("".join(lines))


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    """A runtime with a lock per component, and the pip commands that were run in it."""
    locks = tmp_path / extras.COMPONENT_LOCKS
    locks.mkdir(parents=True)
    for name in LOCKED:
        _write_lock(locks, name)
    monkeypatch.setattr(sys, "prefix", str(tmp_path))
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(components, "components_root", lambda: tmp_path / "components")
    state = SimpleNamespace(locks=locks, commands=[], options=[], returncode=0, output="")

    def pip(command, **options):
        state.commands.append(command)
        state.options.append(options)
        target = Path(command[command.index("--target") + 1])
        target.mkdir(parents=True)
        for lock in (Path(part) for part in command if part.endswith(".lock")):
            for module in LOCKED[lock.stem.removeprefix("component-")]:
                # A package or a single file: sounddevice is one file.
                if module == "sounddevice":
                    (target / f"{module}.py").touch()
                else:
                    (target / module).mkdir(exist_ok=True)
        return SimpleNamespace(returncode=state.returncode, stdout=state.output)

    monkeypatch.setattr(components.subprocess, "run", pip)
    return state


def _active() -> set[str]:
    target = components.active_dir()
    assert target is not None
    return {path.stem for path in target.iterdir()}


def test_installing_one_more_component_keeps_the_others(runtime):
    """Ticket 100: following the app's message for a second feature turned off the first."""
    for name in ("normalization", "recording", "server"):
        assert components.install([name]).ok

    assert _active() == {"av", "numpy", "sounddevice", "fastapi", "uvicorn", "python_multipart"}


def test_a_component_that_is_there_is_not_installed_again(runtime):
    components.install(["normalization", "server"])
    components.install(["server"])

    assert len(runtime.commands) == 1
    assert "av" in _active()


@pytest.mark.parametrize("again", ["transcription", "normalization"])
def test_nothing_is_installed_when_transcription_already_brought_it(runtime, again):
    """Transcription brings normalization's packages."""
    components.install(["transcription"])
    components.install([again])

    assert len(runtime.commands) == 1
    assert _active() == set(LOCKED["transcription"])


def test_a_set_that_was_installed_with_both_is_used_as_it_is(runtime):
    """Earlier versions named the set after every component on the command line."""
    both = components.components_root() / components.set_key(["normalization", "transcription"])
    for module in LOCKED["transcription"]:
        (both / module).mkdir(parents=True)
    (components.components_root() / "active").write_text(both.name)

    components.install(["transcription"])

    assert runtime.commands == []
    assert components.active_dir() == both


def test_adding_normalization_to_transcription_with_newer_locks_installs_again(runtime):
    components.install(["transcription"])
    _write_lock(runtime.locks, "transcription", version=2)
    _write_lock(runtime.locks, "normalization", version=2)

    components.install(["normalization"])

    assert len(runtime.commands) == 2
    assert _active() == set(LOCKED["transcription"])


def test_the_others_are_also_kept_after_an_update_with_newer_locks(runtime):
    """The set's name is a hash of its locks, so it no longer says what is in it."""
    components.install(["normalization"])
    _write_lock(runtime.locks, "normalization", version=2)

    components.install(["recording"])

    assert _active() == {"av", "numpy", "sounddevice"}


def test_a_component_this_version_no_longer_has_does_not_block_an_install(runtime):
    components.install(["normalization"])
    (runtime.locks / "component-normalization.lock").unlink()

    assert components.install(["recording"]).ok
    assert _active() == {"sounddevice"}


def test_an_install_that_fails_says_why_and_leaves_the_active_set_alone(runtime):
    components.install(["normalization"])
    runtime.returncode = 1
    runtime.output = "ERROR: No space left on device"

    result = components.install(["server"])

    assert not result.ok
    assert "No space left on device" in result.output
    assert _active() == {"av", "numpy"}
    assert components.installed() == ["normalization"]


def test_an_unknown_component_is_refused(runtime):
    result = components.install(["nonsense"])

    assert not result.ok
    assert "nonsense" in result.output
    assert runtime.commands == []


def test_a_folder_that_cannot_be_written_to_is_an_error_and_not_a_crash(runtime, monkeypatch):
    def refuse(*args, **kwargs):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(components.subprocess, "run", refuse)

    result = components.install(["server"])

    assert not result.ok
    assert "Permission denied" in result.output


class TestWhatIsInstalled:
    """Ticket 102: what was asked for is written down, since the packages cannot tell."""

    def test_transcription_does_not_count_as_normalization(self, runtime):
        components.install(["transcription"])

        assert components.installed() == ["transcription"]

    def test_adding_normalization_to_transcription_downloads_nothing(self, runtime):
        components.install(["transcription"])
        components.install(["normalization"])

        assert len(runtime.commands) == 1
        assert components.installed() == ["normalization", "transcription"]

    def test_a_set_from_an_earlier_version_is_read_by_its_modules(self, runtime):
        components.install(["transcription"])
        (components.components_root() / "installed.json").unlink()

        assert components.installed() == ["normalization", "transcription"]

    def test_a_record_of_another_set_is_not_believed(self, runtime):
        """An earlier version of the app changes the active set without writing the record."""
        components.install(["recording"])
        components.install(["recording", "server"])
        root = components.components_root()
        (root / "active").write_text(components.set_key(["recording"]))

        assert components.installed() == ["recording"]

    @pytest.mark.parametrize("content", ["", "{", "[]", '{"set": 1}', "\xff"])
    def test_a_damaged_record_falls_back_to_the_modules(self, runtime, content):
        components.install(["recording"])
        record = components.components_root() / "installed.json"
        record.write_bytes(content.encode("latin-1"))

        assert components.installed() == ["recording"]

    def test_nothing_is_installed_at_first(self, runtime):
        assert components.installed() == []


def test_a_new_component_can_be_imported_without_a_restart(runtime):
    with pytest.raises(ImportError):
        __import__("python_multipart_probe")
    LOCKED["server"] += ("python_multipart_probe",)
    try:
        components.install(["server"])

        assert __import__("python_multipart_probe")
    finally:
        LOCKED["server"] = LOCKED["server"][:-1]
        sys.modules.pop("python_multipart_probe", None)


def test_a_second_install_at_the_same_time_is_refused(runtime):
    """Another process: the app and a terminal would use the same staging folder."""
    root = components.components_root()
    root.mkdir(parents=True)
    code = (
        "import os, sys\n"
        "from chronicler.core.file_lock import lock\n"
        "fd = os.open(sys.argv[1], os.O_RDWR | os.O_CREAT)\n"
        "lock(fd)\n"
        "print('locked', flush=True)\n"
        "sys.stdin.read()\n"
    )
    holder = subprocess.Popen(
        [sys.executable, "-c", code, str(root / components.LOCK_FILE_NAME)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert holder.stdout.readline().strip() == "locked"
        refused = components.install(["server"])
    finally:
        holder.communicate("")

    assert not refused.ok
    assert "already" in refused.output
    assert runtime.commands == []
    assert components.install(["server"]).ok


class TestPipOutput:
    def test_it_is_captured_without_a_console_window(self, runtime, monkeypatch):
        """The Windows desktop has no console, so pip would open one."""
        monkeypatch.setattr(components.subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)

        components.install(["server"])

        assert runtime.options[0]["stdout"] == subprocess.PIPE
        assert runtime.options[0]["creationflags"] == 0x08000000

    def test_a_terminal_shows_it_as_it_comes(self, runtime):
        components.install(["server"], show_output=True)

        assert runtime.options[0].get("stdout") is None
        assert runtime.options[0].get("creationflags", 0) == 0

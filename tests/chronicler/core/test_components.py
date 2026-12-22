"""Installing components in the embedded runtime, with pip replaced by one that makes modules."""

import os
import shutil
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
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
    monkeypatch.setattr(components, "_loaded", set())
    monkeypatch.setattr(components, "_loaded_outdated", set())
    monkeypatch.setattr(components, "_held", {})
    yield state
    _exit()


def _exit() -> None:
    """What the end of the process does."""
    for fd in components._held.values():
        os.close(fd)
    components._held.clear()
    components._loaded.clear()
    components._loaded_outdated.clear()


def _active_name() -> str:
    target = components.active_dir()
    assert target is not None
    return target.name


def _restart() -> None:
    _exit()
    components.activate()
    components.clean_up()


def _sets() -> set[str]:
    """Every folder in the components folder, also the hidden ones."""
    return {path.name for path in components.components_root().iterdir() if path.is_dir()}


@contextmanager
def _another_process(code: str, *args) -> Iterator[None]:
    """Runs `code` in a child that stays until the block ends."""
    child = subprocess.Popen(
        [sys.executable, "-c", f"{code}\nprint('ready', flush=True)\nsys.stdin.read()", *args],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert child.stdout is not None
        assert child.stdout.readline().strip() == "ready"
        yield
    finally:
        child.communicate("")


USING_A_SET = """
import sys
from pathlib import Path
from chronicler.core import components
components.components_root = lambda: Path(sys.argv[1])
components.activate()
"""


def _active() -> set[str]:
    target = components.active_dir()
    assert target is not None
    return {path.stem for path in target.iterdir() if not path.name.startswith(".")}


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
        "lock(fd)"
    )
    with _another_process(code, str(root / components.LOCK_FILE_NAME)):
        refused = components.install(["server"])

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


class TestRemoving:
    """Ticket 105."""

    def test_the_others_stay_installed(self, runtime):
        components.install(["normalization", "recording", "server"])

        assert components.remove(["recording"]).ok

        assert components.installed() == ["normalization", "server"]
        assert _active() == {"av", "numpy", "fastapi", "uvicorn", "python_multipart"}

    def test_it_can_be_used_until_the_restart(self, runtime):
        components.install(["recording", "server"])
        components.remove(["recording"])

        assert components.available() == ["recording", "server"]
        assert components.removed_after_restart() == ["recording"]

        _restart()
        assert components.available() == ["server"]
        assert components.removed_after_restart() == []

    def test_removing_the_last_one(self, runtime):
        components.install(["recording"])

        assert components.remove(["recording"]).ok
        assert components.installed() == []

        _restart()
        assert components.active_dir() is None
        assert _sets() == set()

    def test_transcription_and_normalization_are_removed_separately(self, runtime):
        components.install(["transcription", "normalization"])

        components.remove(["normalization"])
        assert components.installed() == ["transcription"]
        assert len(runtime.commands) == 1

        components.install(["normalization"])
        components.remove(["transcription"])
        assert components.installed() == ["normalization"]
        assert _active() == {"av", "numpy"}

    def test_it_can_be_brought_back_without_a_download(self, runtime):
        components.install(["recording", "server"])
        components.remove(["recording"])
        downloads = len(runtime.commands)

        components.install(["recording"])

        assert len(runtime.commands) == downloads
        assert components.removed_after_restart() == []

    def test_a_failure_leaves_everything_as_it_was(self, runtime):
        components.install(["recording", "server"])
        runtime.returncode, runtime.output = 1, "ERROR: No matching distribution"

        result = components.remove(["recording"])

        assert not result.ok
        assert "No matching distribution" in result.output
        assert components.installed() == ["recording", "server"]

    def test_one_that_is_not_installed_is_refused(self, runtime):
        components.install(["server"])

        result = components.remove(["recording", "nonsense"])

        assert not result.ok
        assert "nonsense" in result.output and "recording" in result.output
        assert components.installed() == ["server"]


class TestCleaningUp:
    """Ticket 105: every change left a full copy behind, up to 400 MB each."""

    def _two_sets(self) -> tuple[str, str]:
        components.install(["recording"])
        old = _active_name()
        components.install(["server"])
        return old, _active_name()

    def test_only_the_active_set_is_left_after_a_restart(self, runtime):
        old, active = self._two_sets()
        assert _sets() == {old, active}

        _restart()

        assert _sets() == {active}
        assert components.installed() == ["recording", "server"]

    def test_not_what_this_process_still_uses(self, runtime):
        """It started with the old set, and may still have to load a module from it."""
        old, active = self._two_sets()

        components.clean_up()

        assert _sets() == {old, active}

    def test_not_what_another_process_uses(self, runtime):
        components.install(["recording"])
        old = _active_name()
        with _another_process(USING_A_SET, str(components.components_root())):
            components.install(["server"])
            _restart()
            assert old in _sets()

        _restart()
        assert _sets() == {_active_name()}

    def test_what_an_interrupted_install_or_clean_up_left(self, runtime):
        components.install(["recording"])
        for name in (".staging-cp312-0123456789abcdef", ".old-cp312-0123456789abcdef"):
            (components.components_root() / name / "av").mkdir(parents=True)

        _restart()

        assert _sets() == {_active_name()}

    def test_nothing_else_in_the_folder(self, runtime):
        components.install(["recording"])
        (components.components_root() / "mine").mkdir()

        _restart()

        assert "mine" in _sets()

    def test_an_interrupted_deletion_does_not_leave_half_a_set(self, runtime, monkeypatch):
        """A set that is there is used as it is, so a half-deleted one must not have its name."""
        old, _ = self._two_sets()
        monkeypatch.setattr(components.shutil, "rmtree", lambda *args, **kwargs: None)

        _restart()

        assert old not in _sets()

    def test_not_while_an_install_runs(self, runtime):
        """Its staging folder looks like a leftover."""
        components.install(["recording"])
        staging = components.components_root() / ".staging-cp312-0123456789abcdef"
        staging.mkdir()

        with components._one_at_a_time():
            _restart()

        assert staging.is_dir()

    def test_without_any_component_nothing_happens(self, runtime):
        components.clean_up()

        assert not components.components_root().exists()


def test_a_set_that_was_replaced_while_starting_is_not_used(runtime, monkeypatch):
    """Another process can change the set, and a third delete the old one, in between."""
    components.install(["recording"])
    old = components.active_dir()
    components.install(["server"])
    new = components.active_dir()
    _exit()
    sys.path[:] = [entry for entry in sys.path if entry not in (str(old), str(new))]
    shutil.rmtree(old)
    answers = [old]
    real = components.active_dir
    monkeypatch.setattr(components, "active_dir", lambda: answers.pop() if answers else real())

    components.activate()

    assert str(new) in sys.path
    assert str(old) not in sys.path


def test_a_folder_that_cannot_be_written_to_can_still_be_used(runtime, monkeypatch):
    components.install(["recording"])
    target = components.active_dir()
    _exit()
    sys.path.remove(str(target))

    def refuse(*args, **kwargs):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(components.os, "open", refuse)
    components.activate()

    assert str(target) in sys.path


class TestNewerLocks:
    """Ticket 107: an update of Chronicler brings newer locks, and the old set stays in use."""

    @pytest.fixture
    def updated_app(self, runtime):
        components.install(["normalization", "server"])
        _write_lock(runtime.locks, "normalization", version=2)
        _restart()
        return runtime

    def test_the_set_is_out_of_date(self, updated_app):
        assert components.outdated() is True
        assert components.updated_after_restart() == []

    def test_installing_updates_all_and_works_after_a_restart(self, updated_app):
        assert components.install(["server"]).ok

        assert components.outdated() is False
        assert components.updated_after_restart() == ["normalization", "server"]

        _restart()
        assert components.updated_after_restart() == []
        assert components.installed() == ["normalization", "server"]

    def test_a_failed_update_leaves_it_out_of_date(self, updated_app):
        updated_app.returncode = 1

        assert not components.install(["server"]).ok
        assert components.outdated() is True

    def test_a_component_that_is_new_needs_no_restart(self, updated_app):
        components.install(["recording"])

        assert "recording" not in components.updated_after_restart()

    @pytest.mark.parametrize("names", [["server"], ["transcription", "normalization"], []])
    def test_a_set_from_the_same_locks_is_not(self, runtime, names):
        for name in names:
            components.install([name])

        assert components.outdated() is False

    def test_nor_is_one_an_earlier_version_named_after_every_component(self, runtime):
        both = components.components_root() / components.set_key(["normalization", "transcription"])
        for module in LOCKED["transcription"]:
            (both / module).mkdir(parents=True)
        (components.components_root() / "active").write_text(both.name)

        assert components.outdated() is False

    def test_a_newer_lock_of_something_else_does_not_count(self, runtime):
        components.install(["server"])
        _write_lock(runtime.locks, "recording", version=2)

        assert components.outdated() is False

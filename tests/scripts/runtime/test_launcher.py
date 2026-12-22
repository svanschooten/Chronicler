"""The embedded runtime's `components install`, with pip replaced by one that makes modules."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts.runtime import launcher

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
    locks = tmp_path / "locks"
    locks.mkdir()
    for name in LOCKED:
        _write_lock(locks, name)
    monkeypatch.setattr(launcher, "LOCKS", locks)
    monkeypatch.setattr(launcher, "components_root", lambda: tmp_path / "components")
    state = SimpleNamespace(locks=locks, commands=[], returncode=0)

    def pip(command):
        state.commands.append(command)
        target = Path(command[command.index("--target") + 1])
        target.mkdir(parents=True)
        for lock in (Path(part) for part in command if part.endswith(".lock")):
            for module in LOCKED[lock.stem.removeprefix("component-")]:
                # A package or a single file: sounddevice is one file.
                if module == "sounddevice":
                    (target / f"{module}.py").touch()
                else:
                    (target / module).mkdir(exist_ok=True)
        return SimpleNamespace(returncode=state.returncode)

    monkeypatch.setattr(launcher.subprocess, "run", pip)
    return state


def _active() -> set[str]:
    target = launcher.active_dir()
    assert target is not None
    return {path.stem for path in target.iterdir()}


def test_installing_one_more_component_keeps_the_others(runtime):
    """Ticket 100: following the app's message for a second feature turned off the first."""
    for name in ("normalization", "recording", "server"):
        assert launcher.install([name]) == 0

    assert _active() == {"av", "numpy", "sounddevice", "fastapi", "uvicorn", "python_multipart"}


def test_a_component_that_is_there_is_not_installed_again(runtime):
    launcher.install(["normalization", "server"])
    launcher.install(["server"])

    assert len(runtime.commands) == 1
    assert "av" in _active()


@pytest.mark.parametrize("again", ["transcription", "normalization"])
def test_nothing_is_installed_when_transcription_already_brought_it(runtime, again):
    """Transcription holds normalization's modules, so that shows up as installed too."""
    launcher.install(["transcription"])
    launcher.install([again])

    assert len(runtime.commands) == 1
    assert _active() == set(LOCKED["transcription"])


def test_a_set_that_was_installed_with_both_is_used_as_it_is(runtime):
    """Earlier versions named the set after every component on the command line."""
    both = launcher.components_root() / launcher.set_key(["normalization", "transcription"])
    for module in LOCKED["transcription"]:
        (both / module).mkdir(parents=True)
    (launcher.components_root() / "active").write_text(both.name)

    launcher.install(["transcription"])

    assert runtime.commands == []
    assert launcher.active_dir() == both


def test_adding_normalization_to_transcription_with_newer_locks_installs_again(runtime):
    launcher.install(["transcription"])
    _write_lock(runtime.locks, "transcription", version=2)
    _write_lock(runtime.locks, "normalization", version=2)

    launcher.install(["normalization"])

    assert len(runtime.commands) == 2
    assert _active() == set(LOCKED["transcription"])


def test_the_others_are_also_kept_after_an_update_with_newer_locks(runtime):
    """The set's name is a hash of its locks, so it no longer says what is in it."""
    launcher.install(["normalization"])
    _write_lock(runtime.locks, "normalization", version=2)

    launcher.install(["recording"])

    assert _active() == {"av", "numpy", "sounddevice"}


def test_a_component_this_version_no_longer_has_does_not_block_an_install(runtime):
    launcher.install(["normalization"])
    (runtime.locks / "component-normalization.lock").unlink()

    assert launcher.install(["recording"]) == 0
    assert _active() == {"sounddevice"}


def test_an_install_that_fails_leaves_the_active_set_alone(runtime):
    launcher.install(["normalization"])
    runtime.returncode = 1

    assert launcher.install(["server"]) == 1
    assert _active() == {"av", "numpy"}


def test_an_unknown_component_is_refused(runtime):
    with pytest.raises(SystemExit, match="unknown component"):
        launcher.install(["nonsense"])

"""The embedded runtime's `components install`, with pip replaced by one that makes modules."""

from pathlib import Path
from types import SimpleNamespace

import pytest

from chronicler.core import extras
from scripts.runtime import launcher
from scripts.runtime.pins import COMPONENTS


@pytest.fixture
def runtime(tmp_path, monkeypatch):
    """A runtime with a lock per component, and the pip commands that were run in it."""
    locks = tmp_path / "locks"
    locks.mkdir()
    for name in COMPONENTS:
        (locks / f"component-{name}.lock").write_text(f"{name}==1\n")
    monkeypatch.setattr(launcher, "LOCKS", locks)
    monkeypatch.setattr(launcher, "components_root", lambda: tmp_path / "components")
    state = SimpleNamespace(locks=locks, commands=[], returncode=0)

    def pip(command):
        state.commands.append(command)
        target = Path(command[command.index("--target") + 1])
        target.mkdir(parents=True)
        for lock in (Path(part) for part in command if part.endswith(".lock")):
            for module in extras.get_extra(lock.stem.removeprefix("component-")).modules:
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


def test_the_others_are_also_kept_after_an_update_with_newer_locks(runtime):
    """The set's name is a hash of its locks, so it no longer says what is in it."""
    launcher.install(["normalization"])
    (runtime.locks / "component-normalization.lock").write_text("normalization==2\n")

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

"""Starting with Windows. The tests with a registry run in the Windows jobs of CI."""

import sys

import pytest

from chronicler.desktop import autostart

LAUNCHER = r"C:\Users\Kim de Vries\Downloads\Chronicler.exe"
windows = pytest.mark.skipif(sys.platform != "win32", reason="requires the Windows registry")


@pytest.fixture
def release(monkeypatch):
    """A released Chronicler.exe, as its own process sees it."""
    monkeypatch.setenv("PYAPP", LAUNCHER)
    monkeypatch.setattr(sys, "executable", r"C:\pyapp\python\pythonw.exe")
    # Every test has a configuration file of its own, which would be in the command.
    monkeypatch.setattr(autostart, "config_file_override", lambda: None)


@pytest.fixture
def registry(monkeypatch, release):
    """A key of our own: the real one decides what starts on this computer."""
    import winreg

    key = r"Software\ChroniclerTests"
    monkeypatch.setattr(autostart, "RUN_KEY", key)
    winreg.CreateKey(winreg.HKEY_CURRENT_USER, key).Close()
    yield
    winreg.DeleteKey(winreg.HKEY_CURRENT_USER, key)


@windows
def test_it_runs_the_started_file_minimized(release):
    assert autostart.command() == f'"{LAUNCHER}" --minimized'


@windows
def test_it_keeps_the_config_file_that_was_named(release, monkeypatch, tmp_path):
    monkeypatch.setattr(autostart, "config_file_override", lambda: tmp_path / "my config.toml")

    assert autostart.command().endswith(rf'"{tmp_path}\my config.toml" --minimized')


@pytest.mark.parametrize("launcher", ["", "1"])
def test_it_is_not_offered_when_the_file_is_unknown(release, monkeypatch, launcher):
    """Up to 1.2.6 a release only passed on a 1. From source there is nothing."""
    monkeypatch.setenv("PYAPP", launcher)

    assert autostart.command() is None


def test_it_is_not_offered_with_a_console(release, monkeypatch):
    monkeypatch.setattr(sys, "executable", r"C:\pyapp\python\python.exe")

    assert autostart.command() is None


@pytest.mark.skipif(sys.platform == "win32", reason="requires another system than Windows")
def test_nothing_happens_on_another_system(release):
    assert autostart.command() is None
    autostart.turn_on()
    autostart.refresh()
    autostart.turn_off()
    assert not autostart.is_on()


@windows
def test_turning_it_on_and_off(registry):
    assert not autostart.is_on()
    autostart.turn_on()
    assert autostart.is_on()
    autostart.turn_off()
    assert not autostart.is_on()
    autostart.turn_off()


@windows
def test_a_moved_or_updated_file_corrects_the_entry(registry, monkeypatch):
    autostart.turn_on()
    monkeypatch.setenv("PYAPP", r"C:\New\Chronicler.exe")
    autostart.refresh()

    assert autostart._entry() == r"C:\New\Chronicler.exe --minimized"


@pytest.mark.parametrize("launcher", [r"C:\Chronicler.exe", f'"{LAUNCHER}"'])
def test_an_entry_belongs_to_the_configuration_it_starts(release, monkeypatch, tmp_path, launcher):
    assert autostart._is_ours(f"{launcher} --minimized")
    assert not autostart._is_ours(f"{launcher} --config other.yaml --minimized")
    assert not autostart._is_ours(None)

    monkeypatch.setattr(autostart, "config_file_override", lambda: tmp_path / "my config.yaml")
    assert not autostart._is_ours(f"{launcher} --minimized")
    assert autostart._is_ours(f"{launcher} {autostart._arguments()}")


@windows
def test_another_configuration_leaves_the_entry_alone(registry, monkeypatch, tmp_path):
    autostart.turn_on()
    before = autostart._entry()
    with monkeypatch.context() as second:
        second.setattr(autostart, "config_file_override", lambda: tmp_path / "second.yaml")
        autostart.refresh()
        assert not autostart.is_on()
        autostart.turn_off()

    assert autostart._entry() == before
    assert autostart.is_on()


@windows
def test_a_start_does_not_turn_it_on(registry):
    autostart.refresh()

    assert not autostart.is_on()

"""The `components` command line, a thin layer over `chronicler.core.components`."""

import sys
import threading
from types import SimpleNamespace

import pytest

from chronicler.core import components
from chronicler.core.extras import InstallResult
from scripts.runtime import launcher


@pytest.fixture
def install(monkeypatch):
    """The names given to `components.install`, and the result it gives back."""
    state = SimpleNamespace(names=None, show_output=None, result=InstallResult(True, "done"))

    def fake(names, show_output=False):
        state.names, state.show_output = names, show_output
        return state.result

    monkeypatch.setattr(components, "install", fake)
    return state


def _run(monkeypatch, *args: str) -> object:
    monkeypatch.setattr(sys, "argv", ["chronicler", *args])
    with pytest.raises(SystemExit) as exit:
        launcher.main()
    return exit.value.code


def test_install_shows_the_download_and_succeeds(install, monkeypatch, capsys):
    assert _run(monkeypatch, "components", "install", "server", "recording") == 0

    assert install.names == ["server", "recording"]
    assert install.show_output is True
    assert "done" in capsys.readouterr().out


def test_an_install_that_fails_says_why_and_exits_with_an_error(install, monkeypatch, capsys):
    install.result = InstallResult(False, "unknown component: nonsense")

    assert _run(monkeypatch, "components", "install", "nonsense") == 1
    assert "unknown component: nonsense" in capsys.readouterr().err


@pytest.mark.parametrize("args", [["install"], ["remove"], ["nonsense"]])
def test_a_command_it_does_not_know_shows_the_usage(install, monkeypatch, args):
    assert "usage" in str(_run(monkeypatch, "components", *args))
    assert install.names is None


def test_starting_the_app_activates_the_components_first(monkeypatch):
    order = []
    cleaned = threading.Event()
    monkeypatch.setattr(components, "activate", lambda: order.append("activate"))
    monkeypatch.setattr(components, "clean_up", cleaned.set)
    monkeypatch.setattr("chronicler.__main__.main", lambda: order.append("main"))
    monkeypatch.setattr(sys, "argv", ["chronicler"])

    launcher.main()

    assert order == ["activate", "main"]
    assert cleaned.wait(5)


def test_remove_says_what_is_left_and_when_it_takes_effect(monkeypatch, capsys):
    """Ticket 105."""
    removed = []

    def fake(names, show_output=False):
        removed.extend(names)
        return InstallResult(True, "installed components: server")

    monkeypatch.setattr(components, "remove", fake)

    assert _run(monkeypatch, "components", "remove", "recording") == 0

    assert removed == ["recording"]
    shown = capsys.readouterr().out
    assert "installed components: server" in shown
    assert "started again" in shown


def test_a_removal_that_fails_exits_with_an_error(monkeypatch, capsys):
    result = InstallResult(False, "not installed: recording")
    monkeypatch.setattr(components, "remove", lambda names, show_output=False: result)

    assert _run(monkeypatch, "components", "remove", "recording") == 1

    printed = capsys.readouterr()
    assert "not installed: recording" in printed.err
    assert "started again" not in printed.out


@pytest.mark.parametrize("outdated", [True, False])
def test_where_says_when_the_components_are_out_of_date(monkeypatch, capsys, outdated):
    """Ticket 107: a server has no settings page to see it on."""
    monkeypatch.setattr(components, "outdated", lambda: outdated)
    monkeypatch.setattr(components, "installed", lambda: ["recording", "server"])

    assert _run(monkeypatch, "components", "where") == 0

    shown = capsys.readouterr().out
    assert ("components install recording server" in shown) is outdated

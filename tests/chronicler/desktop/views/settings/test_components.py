"""The list of optional components on the settings page."""

import asyncio
from unittest.mock import AsyncMock, MagicMock

import flet as ft
import pytest

from chronicler.core import extras
from chronicler.core.config import Settings
from chronicler.desktop.component_installs import ComponentInstalls, State, Status
from chronicler.desktop.views.settings import SettingsView
from chronicler.desktop.views.settings.components import ComponentList


def _controls(control) -> list:
    found = [control]
    for child in [getattr(control, "content", None), *(getattr(control, "controls", None) or [])]:
        if isinstance(child, ft.Control):
            found.extend(_controls(child))
    return found


def _text(control) -> str:
    return "\n".join(c.value for c in _controls(control) if isinstance(c, ft.Text) and c.value)


def _buttons(control) -> list[ft.FilledButton]:
    return [c for c in _controls(control) if isinstance(c, ft.FilledButton)]


@pytest.fixture
def build(isolated_config, monkeypatch):
    monkeypatch.setattr(extras, "is_installable", lambda name: True)

    def _build(statuses, settings=None):
        settings = settings or Settings()
        installs = ComponentInstalls(tuple(statuses), AsyncMock(), MagicMock())
        for name, status in statuses.items():
            installs._statuses[name] = status
        installs.start = MagicMock()
        view = SettingsView(settings, components=installs)
        (listed,) = [c for c in view.controls if isinstance(c, ComponentList)]
        return listed, installs

    return _build


def test_a_missing_component_shows_its_size_and_a_button(build):
    listed, _ = build({"transcription": Status(State.MISSING)})

    assert "Transcription" in _text(listed)
    assert "120 MB" in _text(listed)
    assert [button.content for button in _buttons(listed)] == ["Install"]


@pytest.mark.parametrize(
    ("state", "shown"),
    [
        (State.CHECKING, "Checking"),
        (State.WAITING, "Waiting"),
        (State.INSTALLING, "Installing"),
        (State.INSTALLED, "Installed"),
    ],
)
def test_the_other_states_have_no_button(build, state, shown):
    listed, _ = build({"server": Status(state)})

    assert shown in _text(listed)
    assert _buttons(listed) == []


def test_transcription_and_normalization_are_separate(build):
    listed, _ = build(
        {"transcription": Status(State.INSTALLED), "normalization": Status(State.MISSING)}
    )

    assert len(listed.controls) == 2
    assert len(_buttons(listed)) == 1


def test_a_failure_shows_why_and_keeps_the_button(build):
    listed, _ = build({"server": Status(State.MISSING, error="No space left on device")})

    assert "No space left on device" in _text(listed)
    assert len(_buttons(listed)) == 1


def test_a_missing_system_library_shows_the_command(build):
    listed, _ = build({"recording": Status(State.INSTALLED, lacks_library=True)})

    assert "sudo apt install libportaudio2" in _text(listed)


def test_where_nothing_can_be_installed_the_command_is_shown(build, monkeypatch):
    monkeypatch.setattr(extras, "is_installable", lambda name: False)
    listed, _ = build({"server": Status(State.MISSING)})

    assert _buttons(listed) == []
    assert "pip install" in _text(listed)


async def _click(listed, monkeypatch, choice: int | None):
    """Clicks Install; `choice` is the dialog button to answer with, None expects no dialog."""
    page = MagicMock(spec=ft.Page)
    monkeypatch.setattr(ComponentList, "page", page)
    (button,) = _buttons(listed)
    assert button.on_click == listed._install_clicked
    task = asyncio.ensure_future(listed._install_clicked(MagicMock(control=button)))
    if choice is None:
        await asyncio.wait_for(task, 1)
        page.show_dialog.assert_not_called()
        return None
    async with asyncio.timeout(1):
        while page.show_dialog.call_args is None:
            await asyncio.sleep(0.001)
    (dialog,), _ = page.show_dialog.call_args
    await dialog.actions[choice].on_click(MagicMock())
    await asyncio.wait_for(task, 1)
    return dialog


@pytest.mark.asyncio
async def test_install_asks_first_with_the_size(build, monkeypatch):
    listed, installs = build({"transcription": Status(State.MISSING)})

    dialog = await _click(listed, monkeypatch, choice=1)

    assert "120 MB" in _text(dialog)
    installs.start.assert_called_once_with("transcription")


@pytest.mark.asyncio
async def test_not_now_installs_nothing(build, monkeypatch):
    listed, installs = build({"transcription": Status(State.MISSING)})

    await _click(listed, monkeypatch, choice=0)

    installs.start.assert_not_called()


@pytest.mark.asyncio
async def test_install_without_asking_starts_at_once(build, monkeypatch):
    settings = Settings()
    listed, installs = build({"transcription": Status(State.MISSING)}, settings)
    settings.extras.auto_install = True

    await _click(listed, monkeypatch, choice=None)

    installs.start.assert_called_once_with("transcription")


def test_a_change_repaints_the_rows_until_the_page_is_left(build, monkeypatch):
    monkeypatch.setattr(ComponentList, "page", MagicMock(spec=ft.Page))
    listed, installs = build({"server": Status(State.MISSING)})
    listed.did_mount()

    installs._set("server", Status(State.INSTALLING))
    assert "Installing" in _text(listed)

    listed.will_unmount()
    installs._set("server", Status(State.INSTALLED))
    assert "Installing" in _text(listed)


def test_opening_the_page_checks_what_is_installed(build, monkeypatch):
    listed, installs = build({"server": Status(State.CHECKING)})
    page = MagicMock(spec=ft.Page)
    monkeypatch.setattr(ComponentList, "page", page)

    listed.did_mount()

    page.run_task.assert_called_once_with(installs.check)

"""The list of optional components on the settings page."""

import asyncio
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import flet as ft
import pytest

from chronicler.core import extras
from chronicler.core.config import Mode, Settings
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


def _remove_buttons(control) -> list[ft.TextButton]:
    return [c for c in _controls(control) if isinstance(c, ft.TextButton)]


@pytest.fixture
def build(isolated_config, monkeypatch):
    monkeypatch.setattr(extras, "is_installable", lambda name: True)

    def _build(statuses, settings=None):
        settings = settings or Settings()
        installs = ComponentInstalls(settings, tuple(statuses), AsyncMock(), MagicMock())
        for name, status in statuses.items():
            installs._statuses[name] = status
        installs.start = MagicMock()
        installs.remove = MagicMock()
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
        (State.REMOVING, "Removing"),
        (State.REMOVED, "Removed after a restart"),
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
    (button,) = _buttons(listed) or _remove_buttons(listed)
    handler: Any = button.on_click
    task = asyncio.ensure_future(handler(MagicMock(control=button)))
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


class TestNormalizeFirst:
    """Ticket 104: the switch needs normalization, and follows the same rule as the buttons."""

    @pytest.fixture
    def page(self, isolated_config, monkeypatch):
        monkeypatch.setattr(extras, "is_installable", lambda name: True)

        def _build(state, auto_install=False, **transcription):
            settings = Settings(
                mode=Mode.FULL_STACK,
                extras={"auto_install": auto_install},
                transcription=transcription,
            )
            installs = ComponentInstalls(settings, ["normalization"], AsyncMock(), MagicMock())
            installs._statuses["normalization"] = Status(state)
            view = SettingsView(settings, components=installs)
            view.show_snackbar = MagicMock()
            return view, installs

        return _build

    async def _turn(self, view, on):
        view.normalize_first.value = on
        await view.normalize_first.on_change(MagicMock(control=view.normalize_first))

    def test_it_is_greyed_out_and_refers_to_the_component(self, page):
        view, _ = page(State.MISSING)

        assert view.normalize_first.disabled is True
        assert "Normalization is not installed" in view.normalize_first.tooltip

    @pytest.mark.parametrize("state", [State.INSTALLED, State.CHECKING, State.REMOVED])
    def test_it_works_when_installed_or_not_known_yet(self, page, state):
        view, _ = page(state)

        assert view.normalize_first.disabled is False
        assert view.normalize_first.tooltip is None

    def test_a_thin_client_leaves_it_to_the_server(self, isolated_config):
        settings = Settings(mode=Mode.THIN_CLIENT)
        installs = ComponentInstalls(settings, ["recording"], AsyncMock(), MagicMock())

        assert SettingsView(settings, components=installs).normalize_first.disabled is False

    def test_it_follows_an_install_on_the_same_page(self, page):
        view, installs = page(State.MISSING)

        installs._statuses["normalization"] = Status(State.INSTALLED)
        view._show_normalize_first()

        assert view.normalize_first.disabled is False

    @pytest.mark.asyncio
    async def test_it_follows_install_without_asking(self, page):
        view, _ = page(State.MISSING)

        await view._switch_changed(
            MagicMock(control=MagicMock(data="extras.auto_install", value=True))
        )

        assert view.normalize_first.disabled is False

    @pytest.mark.asyncio
    async def test_turning_it_on_installs_first(self, page):
        view, installs = page(State.MISSING, auto_install=True)
        installs.ensure = AsyncMock(return_value=True)

        await self._turn(view, True)

        installs.ensure.assert_awaited_once_with("normalization")
        assert view.settings.transcription.normalize_first is True

    @pytest.mark.asyncio
    async def test_a_failed_install_turns_it_back_off(self, page):
        view, installs = page(State.MISSING, auto_install=True)
        installs.ensure = AsyncMock(return_value=False)

        await self._turn(view, True)

        assert view.settings.transcription.normalize_first is False
        assert view.normalize_first.value is False

    @pytest.mark.asyncio
    async def test_turning_it_off_never_installs(self, page):
        view, installs = page(State.MISSING, auto_install=True, normalize_first=True)
        installs.ensure = AsyncMock()

        await self._turn(view, False)

        installs.ensure.assert_not_awaited()
        assert view.settings.transcription.normalize_first is False

    @pytest.mark.asyncio
    async def test_turned_off_again_during_the_install_it_stays_off(self, page):
        view, installs = page(State.MISSING, auto_install=True)

        async def ensure(_name):
            view.normalize_first.value = False
            return True

        installs.ensure = ensure
        await self._turn(view, True)

        assert view.settings.transcription.normalize_first is False


class TestRemoving:
    """Ticket 105."""

    @pytest.fixture(autouse=True)
    def release(self, monkeypatch):
        monkeypatch.setattr(extras, "is_component", lambda name: True)

    def test_an_installed_component_can_be_removed(self, build):
        listed, _ = build({"server": Status(State.INSTALLED)})

        assert [button.content for button in _remove_buttons(listed)] == ["Remove"]
        assert "Installed" in _text(listed)

    def test_not_when_running_from_source(self, build, monkeypatch):
        """There the packages belong to the user's own Python environment."""
        monkeypatch.setattr(extras, "is_component", lambda name: False)
        listed, _ = build({"server": Status(State.INSTALLED)})

        assert _remove_buttons(listed) == []

    @pytest.mark.parametrize("auto_install", [False, True])
    @pytest.mark.asyncio
    async def test_it_always_asks_first(self, build, monkeypatch, auto_install):
        settings = Settings(extras={"auto_install": auto_install})
        listed, installs = build({"server": Status(State.INSTALLED)}, settings)

        dialog = await _click(listed, monkeypatch, choice=1)

        assert "Remove Server?" in dialog.title.value
        assert "starts again" in _text(dialog)
        installs.remove.assert_called_once_with("server")

    @pytest.mark.asyncio
    async def test_cancel_removes_nothing(self, build, monkeypatch):
        listed, installs = build({"server": Status(State.INSTALLED)})

        await _click(listed, monkeypatch, choice=0)

        installs.remove.assert_not_called()

    @pytest.mark.asyncio
    async def test_until_the_restart_it_can_be_undone_without_asking(self, build, monkeypatch):
        """Mostly nothing is downloaded: the old set is still there."""
        listed, installs = build({"server": Status(State.REMOVED)})
        assert [button.content for button in _remove_buttons(listed)] == ["Undo"]

        await _click(listed, monkeypatch, choice=None)

        installs.start.assert_called_once_with("server")


class TestUpdating:
    """Ticket 107."""

    @pytest.fixture(autouse=True)
    def release(self, monkeypatch):
        monkeypatch.setattr(extras, "is_component", lambda name: True)

    def test_an_old_component_offers_an_update(self, build):
        listed, _ = build({"server": Status(State.OUTDATED)})

        assert "Update available" in _text(listed)
        assert [button.content for button in _buttons(listed)] == ["Update"]
        assert [button.content for button in _remove_buttons(listed)] == ["Remove"]

    def test_after_it_a_restart_is_needed(self, build):
        listed, _ = build({"server": Status(State.UPDATED)})

        assert "Updated after a restart" in _text(listed)
        assert _buttons(listed) == []

    @pytest.mark.asyncio
    async def test_it_asks_first_with_the_size_of_all(self, build, monkeypatch):
        listed, installs = build(
            {"recording": Status(State.MISSING), "server": Status(State.OUTDATED)}
        )
        installs._statuses["recording"] = Status(State.UPDATED)
        listed._changed()

        dialog = await _click(listed, monkeypatch, choice=1)

        assert "~10 MB" in _text(dialog)
        assert "restart" in _text(dialog)
        installs.start.assert_called_once_with("server")

    @pytest.mark.asyncio
    async def test_install_without_asking_updates_at_once(self, build, monkeypatch):
        settings = Settings(extras={"auto_install": True})
        listed, installs = build({"server": Status(State.OUTDATED)}, settings)

        await _click(listed, monkeypatch, choice=None)

        installs.start.assert_called_once_with("server")

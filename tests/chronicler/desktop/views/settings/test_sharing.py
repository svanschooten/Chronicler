"""The sharing switch and what it shows."""

from unittest.mock import AsyncMock, MagicMock

import flet as ft
import pytest

from chronicler.core import extras
from chronicler.core.config import Mode, Settings
from chronicler.desktop.theme import theme_colors
from chronicler.desktop.views.settings import SettingsView, sharing
from chronicler.desktop.views.settings import view as view_module
from chronicler.desktop.views.settings.sharing import SharingCard
from chronicler.i18n import t
from tests.chronicler.desktop.controls import find_controls, text_values


@pytest.fixture
def shared():
    state = MagicMock(
        running=False, wanted=False, addresses=["192.168.1.10"], address="192.168.1.10"
    )
    state.settings = Settings(api_key="the-key")
    state.key_is_fixed = False
    state.url_for = lambda address: f"http://{address}:8000"

    async def start():
        state.running = True

    async def stop():
        state.running = False

    state.start, state.stop = AsyncMock(side_effect=start), AsyncMock(side_effect=stop)
    return state


@pytest.fixture
def make_card(shared, attach_page):
    def make(installs=None) -> SharingCard:
        card = lambda title, text, action, description_control=None: ft.Row(  # noqa: E731
            [ft.Text(title), description_control or ft.Text(text), action]
        )
        built = SharingCard(shared, installs, theme_colors(True), card, MagicMock())  # type: ignore[arg-type]
        attach_page(SharingCard).clipboard.set = AsyncMock()
        return built

    return make


@pytest.fixture
def installed(monkeypatch):
    answers = MagicMock(return_value=True)
    monkeypatch.setattr(extras, "is_available", answers)
    monkeypatch.setattr(extras, "is_installable", lambda _name: True)
    return answers


async def turn(card: SharingCard, on: bool) -> None:
    (switch,) = find_controls(card, lambda c: isinstance(c, ft.Switch))
    switch.value = on
    await switch.on_change(MagicMock(control=switch))


def switch_of(card) -> ft.Switch:
    return find_controls(card, lambda c: isinstance(c, ft.Switch))[0]


@pytest.mark.asyncio
async def test_turning_it_on_shows_what_to_enter_on_the_other_computer(
    make_card, shared, installed
):
    card = make_card()
    assert "http://192.168.1.10:8000" not in text_values(card)

    await turn(card, True)

    assert "http://192.168.1.10:8000" in text_values(card)
    (key,) = find_controls(card, lambda c: isinstance(c, ft.TextField))
    assert key.value == "the-key" and key.password and key.read_only
    assert switch_of(card).value is True

    await turn(card, False)
    shared.stop.assert_awaited_once()
    assert [c.args[0] for c in shared.remember.call_args_list] == [True, False]
    assert "http://192.168.1.10:8000" not in text_values(card)


@pytest.mark.asyncio
async def test_sharing_that_did_not_come_back_can_be_turned_off(make_card, shared):
    """The switch is off by then, so it cannot do that."""
    shared.wanted = True
    shared.remember.side_effect = lambda wanted: setattr(shared, "wanted", wanted)
    card = make_card()
    assert t("settings.sharing.not_now") in text_values(card)

    (forget,) = find_controls(card, lambda c: isinstance(c, ft.TextButton))
    await forget.on_click(None)

    shared.remember.assert_called_once_with(False)
    shared.stop.assert_awaited_once()
    assert t("settings.sharing.not_now") not in text_values(card)


def test_the_warning_is_there_before_it_is_turned_on(make_card):
    assert t("settings.sharing.warning") in text_values(make_card())


@pytest.mark.asyncio
@pytest.mark.parametrize("agrees", [True, False])
async def test_a_missing_component_is_installed_after_asking(
    make_card, shared, installed, monkeypatch, agrees
):
    installed.side_effect = [False, True]
    monkeypatch.setattr(sharing, "install_confirmed", AsyncMock(return_value=agrees))
    installs = MagicMock(settings=Settings(), start=AsyncMock())
    card = make_card(installs)

    await turn(card, True)

    assert installs.start.await_count == agrees
    assert shared.start.await_count == agrees
    assert switch_of(card).value is agrees


@pytest.mark.asyncio
async def test_a_failure_is_told_and_turns_the_switch_back(make_card, shared, installed):
    shared.start.side_effect = OSError("no port")
    card = make_card()

    await turn(card, True)

    assert "no port" in card.notify.call_args[0][0]
    assert switch_of(card).value is False


@pytest.mark.asyncio
async def test_the_address_and_the_key_can_be_copied(make_card, shared):
    shared.running = True
    card = make_card()
    copy = find_controls(card, lambda c: isinstance(c, ft.IconButton))
    for button in copy:
        await button.on_click(None)

    copied = [call.args[0] for call in card.page.clipboard.set.await_args_list]
    assert copied == ["http://192.168.1.10:8000", "the-key"]


@pytest.mark.asyncio
async def test_another_address_can_be_picked(make_card, shared, isolated_config):
    shared.running, shared.addresses = True, ["192.168.1.10", "10.0.0.2"]
    (field,) = find_controls(make_card(), lambda c: isinstance(c, ft.Dropdown))
    field.value = "10.0.0.2"
    await field.on_select(MagicMock(control=field))

    assert Settings().server.share_address == "10.0.0.2"


@pytest.mark.asyncio
@pytest.mark.parametrize("sure", [True, False])
async def test_a_new_key_is_asked_about(make_card, shared, monkeypatch, sure):
    monkeypatch.setattr(sharing, "confirm", AsyncMock(return_value=sure))
    shared.running = True

    await make_card()._new_key_clicked(None)

    assert shared.new_key.call_count == sure


@pytest.mark.asyncio
async def test_a_key_from_the_environment_is_explained(make_card, shared, monkeypatch):
    asked = AsyncMock()
    monkeypatch.setattr(sharing, "confirm", asked)
    shared.running = shared.key_is_fixed = True
    card = make_card()

    await card._new_key_clicked(None)

    asked.assert_not_awaited()
    shared.new_key.assert_not_called()
    assert "CHRONICLER_API_KEY" in card.notify.call_args[0][0]


@pytest.mark.parametrize("running", [True, False])
def test_opening_the_page_looks_the_addresses_up_again(make_card, shared, running):
    shared.running = running
    card = make_card()
    card.did_mount()

    looked_up = [call.args[0] for call in card.page.run_task.call_args_list]
    assert looked_up == ([shared.refresh_addresses] if running else [])


def test_the_settings_page_shows_it_only_with_a_workspace(shared, tmp_path):
    def cards(**options) -> list:
        view = SettingsView(Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK), **options)
        return [c for c in view.controls if isinstance(c, SharingCard)]

    assert len(cards(sharing=shared)) == 1
    assert cards() == []


@pytest.fixture
def autostart(monkeypatch):
    fake = MagicMock()
    fake.command.return_value = "Chronicler.exe"
    fake.is_on.return_value = False
    monkeypatch.setattr(view_module, "autostart", fake)
    return fake


def autostart_switch(attach_page, **options) -> ft.Switch | None:
    attach_page(SettingsView)
    view = SettingsView(Settings(mode=Mode.FULL_STACK), **options)
    found = find_controls(
        view, lambda c: isinstance(c, ft.Switch) and c.on_change == view._autostart_toggled
    )
    return found[0] if found else None


@pytest.mark.asyncio
async def test_starting_with_windows_can_be_switched(shared, autostart, attach_page):
    switch = autostart_switch(attach_page, sharing=shared)
    switch.value = True
    await switch.on_change(MagicMock(control=switch))
    autostart.turn_on.assert_called_once()

    autostart.turn_off.side_effect = OSError("refused")
    switch.value = False
    await switch.on_change(MagicMock(control=switch))
    assert switch.value is True, "it is still on"


def test_starting_with_windows_shows_where_it_makes_sense(shared, autostart, attach_page):
    assert autostart_switch(attach_page) is None, "a thin client has nothing to share"
    autostart.is_on.return_value = True
    assert autostart_switch(attach_page) is not None, "but can turn off what is on"
    autostart.command.return_value = None
    assert autostart_switch(attach_page, sharing=shared) is None

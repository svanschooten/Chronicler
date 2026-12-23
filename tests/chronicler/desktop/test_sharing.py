"""Sharing the open workspace, over real sockets on this computer."""

import asyncio
import signal
import socket
from contextlib import closing
from unittest.mock import AsyncMock, MagicMock

import flet as ft
import httpx
import pytest
import pytest_asyncio

from chronicler.core.config import Mode, Settings
from chronicler.core.handshake import HandshakeError, Refusal, perform_handshake
from chronicler.core.services.services import remote_services
from chronicler.desktop import app as app_module
from chronicler.desktop import sharing as sharing_module
from chronicler.desktop.app import DesktopApp
from chronicler.desktop.runtime import build_runtime
from chronicler.desktop.sharing import SharingError, WorkspaceSharing, local_addresses
from tests.extras import require_extra

require_extra("server")


@pytest.fixture(autouse=True)
def free_ports(monkeypatch):
    """Ports nobody else has: tests run in parallel, and 8000 can be in use."""
    with closing(socket.socket()) as probe:
        probe.bind(("127.0.0.1", 0))
        monkeypatch.setattr(sharing_module, "FIRST_PORT", min(probe.getsockname()[1], 65000))


@pytest_asyncio.fixture
async def app(tmp_path, isolated_config):
    app = DesktopApp(build_runtime(Settings(workspace_path=tmp_path, mode=Mode.FULL_STACK)))
    await app.db_manager.init_archive()
    yield app
    await app.cleanup(None)


@pytest.fixture
def sharing(app) -> WorkspaceSharing:
    return app.sharing


async def connect(port: int, key: str):
    async with httpx.AsyncClient() as client:
        services = remote_services(f"http://127.0.0.1:{port}", key, client)
        await perform_handshake(services.system)
        return await services.chronicles.create_chronicle("From the other computer")


@pytest.mark.asyncio
async def test_another_computer_works_in_the_open_workspace(app, sharing):
    await sharing.start()

    created = await connect(sharing.port, sharing.settings.api_key)

    services = app.runtime.new_services()
    assert [c.id for c in await services.chronicles.list_chronicles()] == [created.id]
    await services.close()


@pytest.mark.asyncio
async def test_the_first_start_saves_a_key_and_the_port(sharing):
    await sharing.start()

    saved = Settings()
    assert saved.api_key == sharing.settings.api_key
    assert len(saved.api_key) == 43
    assert saved.server.share_port == sharing.port


@pytest.mark.asyncio
async def test_an_existing_key_is_kept(sharing):
    sharing.settings.api_key = "mine"
    await sharing.start()

    assert sharing.settings.api_key == "mine"
    await connect(sharing.port, "mine")


@pytest.mark.asyncio
async def test_it_starts_again_on_the_same_port(sharing):
    await sharing.start()
    port = sharing.port
    await connect(port, sharing.settings.api_key)
    await sharing.stop()
    assert not sharing.running
    with pytest.raises(HandshakeError):
        await connect(port, sharing.settings.api_key)

    await sharing.start()
    assert sharing.port == port


@pytest.mark.asyncio
async def test_a_taken_port_is_passed_over_and_not_forgotten(sharing):
    with closing(socket.socket()) as other:
        other.bind(("0.0.0.0", 0))
        other.listen()
        taken = sharing.settings.server.share_port = other.getsockname()[1]
        await sharing.start()

    assert sharing.port != taken
    assert sharing.settings.server.share_port == taken, "the other computers have this one"


@pytest.mark.asyncio
async def test_no_free_port_is_an_error_and_not_an_exit(sharing, monkeypatch):
    """Uvicorn itself calls sys.exit() when it cannot have its port."""
    monkeypatch.setattr(sharing_module, "PORTS_TO_TRY", 1)
    with closing(socket.socket()) as other:
        other.bind(("0.0.0.0", 0))
        other.listen()
        monkeypatch.setattr(sharing_module, "FIRST_PORT", other.getsockname()[1])
        with pytest.raises(SharingError):
            await sharing.start()

    assert not sharing.running


@pytest.mark.asyncio
async def test_a_new_key_counts_at_once(sharing):
    await sharing.start()
    old = sharing.settings.api_key
    sharing.new_key()

    with pytest.raises(HandshakeError) as refused:
        await connect(sharing.port, old)
    assert refused.value.reason is Refusal.KEY
    await connect(sharing.port, sharing.settings.api_key)
    assert Settings().api_key == sharing.settings.api_key != old


@pytest.mark.asyncio
async def test_a_key_that_cannot_be_saved_does_not_change(sharing, monkeypatch):
    await sharing.start()
    old = sharing.settings.api_key

    def full(_self):
        raise OSError("disk full")

    monkeypatch.setattr(Settings, "save", full)
    with pytest.raises(OSError):
        sharing.new_key()

    assert sharing.settings.api_key == old
    await connect(sharing.port, old)


@pytest.mark.asyncio
async def test_a_first_key_that_cannot_be_saved_is_not_shared_later(sharing, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(Settings, "save", MagicMock(side_effect=PermissionError("in use")))
        with pytest.raises(PermissionError):
            await sharing.start()
    assert (sharing.settings.api_key, sharing.settings.server.share_port) == (None, None)

    await sharing.start()
    assert Settings().api_key == sharing.settings.api_key is not None
    assert Settings().server.share_port == sharing.port


@pytest.mark.asyncio
@pytest.mark.parametrize("dotenv", [False, True])
async def test_a_key_from_the_environment_is_not_replaced(sharing, monkeypatch, tmp_path, dotenv):
    if dotenv:
        (tmp_path / ".env").write_text("CHRONICLER_API_KEY=fixed")
        monkeypatch.chdir(tmp_path)
    else:
        monkeypatch.setenv("CHRONICLER_API_KEY", "fixed")
    sharing.settings.api_key = "fixed"

    with pytest.raises(SharingError):
        sharing.new_key()
    assert sharing.settings.api_key == "fixed"


@pytest.mark.asyncio
async def test_another_network_shows_its_own_address(sharing, monkeypatch):
    monkeypatch.setattr(sharing_module, "local_addresses", lambda: ["192.168.1.10"])
    await sharing.start()
    changes = MagicMock()
    sharing.listen(changes)
    await sharing.refresh_addresses()
    changes.assert_not_called()

    monkeypatch.setattr(sharing_module, "local_addresses", lambda: ["10.0.0.7"])
    await sharing.refresh_addresses()

    assert sharing.address == "10.0.0.7"
    changes.assert_called_once()


@pytest.mark.asyncio
async def test_the_stop_signals_stay_with_the_app(sharing):
    before = signal.getsignal(signal.SIGINT)
    await sharing.start()

    assert signal.getsignal(signal.SIGINT) is before


@pytest.mark.asyncio
async def test_closing_the_app_stops_it(app, sharing):
    changes = []
    await sharing.start()
    sharing.listen(lambda: changes.append(sharing.running))
    port = sharing.port

    await asyncio.wait_for(app.cleanup(None), timeout=10)

    assert changes == [False]
    with closing(socket.socket()) as probe:
        assert probe.connect_ex(("127.0.0.1", port)) != 0


def test_a_thin_client_has_nothing_to_share(isolated_config):
    settings = Settings(server_url="http://x", server_api_key="k", mode=Mode.THIN_CLIENT)

    assert DesktopApp(build_runtime(settings)).sharing is None


# -- the next start (ticket 120) ----------------------------------------------


@pytest.fixture
def window(app, sharing):
    """The app with a window, as `run` leaves it."""
    app.page = MagicMock()
    app.page.window.destroy = AsyncMock()
    app.page.window.to_front = AsyncMock()
    app.page.window.minimized = False
    sharing.listen(app._on_sharing_changed)
    return app.page.window


def press_close():
    return MagicMock(type=ft.WindowEventType.CLOSE)


def answer(monkeypatch, choice) -> AsyncMock:
    asked = AsyncMock(return_value=choice)
    monkeypatch.setattr(app_module, "ask_choice", asked)
    return asked


def test_only_the_workspace_that_was_shared_is_shared_again(sharing, tmp_path):
    assert not sharing.wanted
    sharing.remember(True)
    assert sharing.wanted
    assert Settings().server.share_workspace == tmp_path

    sharing.settings.server.share_workspace = tmp_path / "another"
    assert not sharing.wanted

    sharing.remember(False)
    assert Settings().server.share_workspace is None


def test_what_could_not_be_remembered_is_saved_by_the_next_try(sharing, monkeypatch):
    with monkeypatch.context() as broken:
        broken.setattr(Settings, "save", MagicMock(side_effect=OSError("disk full")))
        with pytest.raises(OSError):
            sharing.remember(True)

    sharing.remember(True)
    assert Settings().server.share_workspace == sharing.db_manager.workspace_path


@pytest.mark.asyncio
async def test_closing_the_app_does_not_forget_it(app, sharing):
    await sharing.start()
    sharing.remember(True)
    await app.cleanup(None)

    assert sharing.wanted


@pytest.mark.asyncio
async def test_it_is_shared_again_or_says_why_not(app, sharing, window, monkeypatch):
    app._notify = MagicMock()
    sharing.remember(True)
    window.minimized = True
    await app._share_again()
    assert sharing.running
    assert window.minimized is True
    app._notify.assert_not_called()

    await sharing.stop()
    monkeypatch.setattr(sharing, "start", AsyncMock(side_effect=SharingError("no port")))
    await app._share_again()
    assert "no port" in app._notify.call_args[0][0]
    assert window.minimized is False, "or nobody sees it"


@pytest.mark.asyncio
async def test_it_is_not_shared_again_when_turned_off_in_the_meantime(app, sharing):
    app._notify = MagicMock()
    await app._share_again()

    assert not sharing.running
    app._notify.assert_not_called()


@pytest.mark.asyncio
async def test_a_minimized_window_is_restored_before_it_asks(app, sharing, window, monkeypatch):
    seen = []

    async def ask(*_args, **_options):
        seen.append(window.minimized)
        return "cancel"

    monkeypatch.setattr(app_module, "ask_choice", ask)
    await sharing.start()
    window.minimized = True
    await app._on_window_event(press_close())

    assert seen == [False]
    window.to_front.assert_awaited_once()


@pytest.mark.asyncio
async def test_the_window_only_holds_back_while_sharing(sharing, window):
    await sharing.start()
    assert window.prevent_close is True
    await sharing.stop()
    assert window.prevent_close is False


@pytest.mark.asyncio
@pytest.mark.parametrize("choice", ["cancel", "minimize", "close"])
async def test_closing_the_window_asks_first(app, sharing, window, monkeypatch, choice):
    asked = answer(monkeypatch, choice)
    await sharing.start()

    await app._on_window_event(press_close())

    asked.assert_awaited_once()
    assert sharing.running is (choice != "close")
    assert window.minimized is (choice == "minimize")
    assert window.destroy.await_count == (choice == "close")


@pytest.mark.asyncio
async def test_other_window_events_ask_nothing(app, sharing, window, monkeypatch):
    asked = answer(monkeypatch, "close")
    await sharing.start()
    await app._on_window_event(MagicMock(type=ft.WindowEventType.RESIZE))

    asked.assert_not_awaited()


@pytest.mark.asyncio
async def test_a_window_that_shares_nothing_closes_without_a_question(app, window, monkeypatch):
    """The switch can go off between the click and the event."""
    asked = answer(monkeypatch, "cancel")
    await app._on_window_event(press_close())

    asked.assert_not_awaited()
    window.destroy.assert_awaited_once()


# -- addresses ----------------------------------------------------------------


def test_only_addresses_another_computer_could_use_are_offered(monkeypatch):
    hosts = ["127.0.1.1", "169.254.3.4", "172.20.0.1", "192.168.1.10", "172.20.0.1"]
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *_: [(0, 0, 0, "", (host, 0)) for host in hosts]
    )

    class Route:
        def __init__(self, *_):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def connect(self, _address):
            pass

        def getsockname(self):
            return ("192.168.1.10", 5)

    monkeypatch.setattr(socket, "socket", Route)

    assert local_addresses() == ["192.168.1.10", "172.20.0.1"], "the one in use comes first"


def test_the_picked_address_is_shown_while_the_computer_has_it(sharing):
    sharing.addresses = ["192.168.1.10", "10.0.0.2"]
    assert sharing.address == "192.168.1.10"

    sharing.settings.server.share_address = "10.0.0.2"
    assert sharing.address == "10.0.0.2"

    sharing.addresses = ["192.168.1.11"]
    assert sharing.address == "192.168.1.11"

"""Sharing the open workspace, over real sockets on this computer."""

import asyncio
import signal
import socket
from contextlib import closing
from unittest.mock import MagicMock

import httpx
import pytest
import pytest_asyncio

from chronicler.core.config import Mode, Settings
from chronicler.core.handshake import HandshakeError, Refusal, perform_handshake
from chronicler.core.services.services import remote_services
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

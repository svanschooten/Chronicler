"""
Serving the workspace this app has open to other computers. See docs/deployment-and-rpc.md.

The app holds this, not the settings page, so sharing goes on when the page is left.
"""

import asyncio
import ipaddress
import logging
import secrets
import socket
import sys
from collections.abc import Callable
from typing import TYPE_CHECKING

from chronicler.core.config import Settings
from chronicler.core.database_manager import DatabaseManager

if TYPE_CHECKING:
    from uvicorn import Server

    from chronicler.core.rpc import RpcServer

logger = logging.getLogger(__name__)

FIRST_PORT = 8000
PORTS_TO_TRY = 20


class SharingError(RuntimeError):
    """The workspace could not be shared, in words from the system."""


def local_addresses() -> list[str]:
    """
    This computer's IPv4 addresses, the one it reaches the internet with first. The others
    can be of a VPN, WSL or Hyper-V, which another computer cannot always reach.
    """
    found: list[str] = []
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            # Sends nothing: connecting a UDP socket only picks the route.
            probe.connect(("192.0.2.1", 9))
            found.append(probe.getsockname()[0])
        except OSError:
            logger.info("This computer has no route to a network")
    try:
        for *_, address in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(str(address[0]))
    except OSError:
        logger.info("Could not look up this computer's own addresses", exc_info=True)

    def reachable(address: str) -> bool:
        ip = ipaddress.ip_address(address)
        return not (ip.is_loopback or ip.is_link_local or ip.is_unspecified)

    return [address for address in dict.fromkeys(found) if reachable(address)]


def _listen(preferred: int | None) -> socket.socket:
    """A socket on the preferred port, or on the first free one."""
    ports = [*([preferred] if preferred else []), *range(FIRST_PORT, FIRST_PORT + PORTS_TO_TRY)]
    refusal: OSError | None = None
    for port in ports:
        listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        # On Windows SO_REUSEADDR would let two programs have the same port. Elsewhere it
        # only lets a port be used again right after it was closed.
        if sys.platform == "win32":
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        else:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind(("0.0.0.0", port))
            # Some systems only refuse a port that is taken here.
            listener.listen()
        except OSError as error:
            listener.close()
            refusal = error
            continue
        listener.setblocking(False)
        return listener
    raise SharingError(str(refusal))


class WorkspaceSharing:
    def __init__(self, db_manager: DatabaseManager, settings: Settings):
        self.db_manager = db_manager
        self.settings = settings
        self.port: int | None = None
        self.addresses: list[str] = []
        self._server: Server | None = None
        self._rpc: RpcServer | None = None
        self._task: asyncio.Task[None] | None = None
        self._one_at_a_time = asyncio.Lock()
        self._listeners: list[Callable[[], None]] = []

    @property
    def running(self) -> bool:
        return self._task is not None

    @property
    def wanted(self) -> bool:
        """Whether this workspace was being shared when the app was last used."""
        return self.settings.server.share_workspace == self.db_manager.workspace_path

    def remember(self, shared: bool) -> None:
        """Whether the next start shares this workspace again. Raises OSError."""
        workspace = self.db_manager.workspace_path if shared else None
        before = self.settings.server.share_workspace
        if before == workspace:
            return
        self.settings.server.share_workspace = workspace
        try:
            self.settings.save()
        except BaseException:
            # As in `_remember`: the next try has to save it.
            self.settings.server.share_workspace = before
            raise

    @property
    def address(self) -> str | None:
        """The address to show: the one picked before if this computer still has it."""
        picked = self.settings.server.share_address
        if picked in self.addresses:
            return picked
        return self.addresses[0] if self.addresses else None

    def url_for(self, address: str) -> str:
        return f"http://{address}:{self.port}"

    def listen(self, listener: Callable[[], None]) -> Callable[[], None]:
        """Calls `listener` after every change, until the returned function is called."""
        self._listeners.append(listener)
        return lambda: self._listeners.remove(listener)

    def _changed(self) -> None:
        for listener in list(self._listeners):
            listener()

    async def start(self) -> None:
        """
        Starts serving. Needs the `server` component. Raises SharingError when no port is
        free, and OSError when a new key or port cannot be saved.
        """
        async with self._one_at_a_time:
            if self.running:
                return
            from chronicler.server.main import build_rpc_server, embedded_server

            listener = _listen(self.settings.server.share_port)
            task: asyncio.Task[None] | None = None
            try:
                self._remember(listener.getsockname()[1])
                self.addresses = await asyncio.to_thread(local_addresses)
                self._rpc = build_rpc_server(self.db_manager, self.settings)
                self._server = embedded_server(self._rpc.build())
                task = asyncio.create_task(self._server.serve(sockets=[listener]))
                # Uvicorn has no event for this.
                while not self._server.started and not task.done():  # noqa: ASYNC110
                    await asyncio.sleep(0.02)
                if task.done():
                    # Its own exception when it has one.
                    await task
                    raise SharingError("The server stopped while it was starting")
            except BaseException:
                if task is not None:
                    task.cancel()
                listener.close()
                raise
            self.port = listener.getsockname()[1]
            self._task = task
            task.add_done_callback(self._ended)
            logger.info(f"Sharing the workspace on port {self.port}")
        self._changed()

    def _remember(self, port: int) -> None:
        """
        Saves the port and a key when there are none yet. A saved port that is taken now is
        kept: it is the one other computers have, and it may be free again next time.
        """
        before = self.settings.server.share_port, self.settings.api_key
        if self.settings.server.share_port is None:
            self.settings.server.share_port = port
        if not self.settings.api_key:
            self.settings.api_key = secrets.token_urlsafe(32)
        if before == (self.settings.server.share_port, self.settings.api_key):
            return
        try:
            self.settings.save()
        except BaseException:
            # Left in place, the next try would find nothing to save and share a key that is
            # gone after a restart.
            self.settings.server.share_port, self.settings.api_key = before
            raise

    async def refresh_addresses(self) -> None:
        """Looks the addresses up again: a laptop may be on another network by now, and
        right after signing in there may have been none."""
        found = await asyncio.to_thread(local_addresses)
        if self.running and found != self.addresses:
            self.addresses = found
            self._changed()

    def _ended(self, task: asyncio.Task[None]) -> None:
        if not task.cancelled() and task.exception() is not None:
            logger.error("Sharing stopped by itself", exc_info=task.exception())
        if self._task is task:
            self._task = None
            self._changed()

    async def stop(self) -> None:
        """Stops serving, after giving requests that are being answered a few seconds."""
        async with self._one_at_a_time:
            task = self._task
            if task is None or self._server is None:
                return
            self._server.should_exit = True
            await asyncio.wait({task})
            logger.info("Stopped sharing the workspace")

    @property
    def key_is_fixed(self) -> bool:
        """Whether the environment sets the key: a new one would be undone at the next start."""
        return self.settings.is_from_environment("api_key")

    def new_key(self) -> None:
        """
        Replaces the key at once, so every other computer has to enter the new one. Raises
        SharingError when `key_is_fixed`.
        """
        if self.key_is_fixed:
            raise SharingError("CHRONICLER_API_KEY sets the key")
        old = self.settings.api_key
        self.settings.api_key = secrets.token_urlsafe(32)
        try:
            self.settings.save()
        except OSError:
            self.settings.api_key = old
            raise
        if self._rpc is not None:
            self._rpc.api_key = self.settings.api_key
        self._changed()

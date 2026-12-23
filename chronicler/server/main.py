import asyncio
import logging
import secrets
import signal
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import uvicorn
from uvicorn.server import HANDLED_SIGNALS

from chronicler.core.config import Settings, get_settings
from chronicler.core.database_manager import DatabaseManager
from chronicler.core.rpc import RpcServer
from chronicler.core.schema import NewerSchemaError
from chronicler.core.services.services import local_services
from chronicler.core.worker_wiring import build_worker_manager
from chronicler.core.workers import WorkerManager
from chronicler.core.workspace_lock import (
    WorkspaceLockedError,
    WorkspaceLockUnavailableError,
    WorkspaceNotWritableError,
)

logger = logging.getLogger(__name__)


def run_server(host: str = "0.0.0.0", port: int = 8000):
    logger.info("Chronicler Server starting...")
    settings = get_settings()

    if not settings.workspace_path:
        settings.workspace_path = Path.home() / "ChroniclerWorkspace"
        settings.save()

    if not settings.api_key:
        # Saved, not just generated: the key is never logged, so a key that lived only in
        # this process could not be given to any client. See docs/security.md.
        settings.api_key = secrets.token_urlsafe(32)
        saved_to = settings.save()
        logger.warning(f"No API key was configured; generated one and saved it to {saved_to}")

    db_manager = DatabaseManager(settings.workspace_path)

    try:
        asyncio.run(db_manager.init_archive())
    except (
        WorkspaceLockedError,
        WorkspaceLockUnavailableError,
        WorkspaceNotWritableError,
        NewerSchemaError,
    ) as error:
        # A plain message and exit status 1, not a traceback. See docs/storage.md.
        raise SystemExit(str(error)) from error

    rpc_server = build_rpc_server(db_manager, settings)
    app = rpc_server.build()
    # Never the key itself: logs get shared. The last characters are enough to tell which
    # key a server expects. See docs/security.md.
    logger.info(f"RPC server API key configured (ends in ...{rpc_server.api_key[-4:]})")

    worker_manager = build_worker_manager(db_manager)

    asyncio.run(_serve_and_work(app, worker_manager, db_manager, host, port))


def served_services() -> list[type]:
    """The service classes a server publishes. `RpcServer` serves only what it is given."""
    from chronicler.core.services.services import service_classes

    return list(service_classes().values())


def build_rpc_server(db_manager: DatabaseManager, settings: Settings) -> RpcServer:
    """The server's services over one workspace, as `run_server` serves them."""
    from chronicler.core.services.chronicle_service import LinkPolicy

    # Every caller of a server is remote, so a chronicle's database may only be named
    # inside the configured folders. See docs/security.md.
    link_policy = LinkPolicy(settings.server.linked_chronicle_dirs)

    return RpcServer(
        lambda: local_services(db_manager, settings, link_policy),
        db_manager,
        services=served_services(),
        api_key=settings.api_key,
    )


class _EmbeddedServer(uvicorn.Server):
    """Leaves the stop signals alone: they belong to the program it runs in."""

    @contextmanager
    def capture_signals(self) -> Iterator[None]:
        yield


def embedded_server(app) -> uvicorn.Server:
    """
    A server for a program that has a life of its own, as the desktop has. It serves on
    sockets its caller opened, because on a taken port Uvicorn itself would exit the process.
    """
    # Without a limit, one stuck download would keep the window from closing.
    return _EmbeddedServer(uvicorn.Config(app, log_config=None, timeout_graceful_shutdown=5))


@contextmanager
def _outlive_stop_signals() -> Iterator[None]:
    """
    Uvicorn shuts down on a stop signal, puts back the handlers it found and raises the
    signal again. The default handler for SIGTERM would end the process right there, before
    the running task is back in the queue, so while serving there is one that does nothing.
    Restored afterwards, so a second SIGTERM still ends a shutdown that takes too long.
    """
    previous = {stop: signal.signal(stop, lambda *_: None) for stop in HANDLED_SIGNALS}
    try:
        yield
    finally:
        for stop, handler in previous.items():
            signal.signal(stop, handler)


async def _serve_and_work(
    app, worker_manager: WorkerManager, db_manager: DatabaseManager, host: str, port: int
) -> None:
    """
    Runs the HTTP server and the worker loop together on one event loop. Once the server
    has stopped, waits for the worker to put its task back in the queue. See docs/tasks.md.
    """
    config = uvicorn.Config(app, host=host, port=port, log_config=None)
    uvicorn_server = uvicorn.Server(config)
    # A task of its own, cancelled once and waited for: gather would leave it behind, or
    # cancel it again halfway through returning its task to the queue.
    worker = asyncio.create_task(worker_manager.run_forever())
    try:
        with _outlive_stop_signals():
            await uvicorn_server.serve()
    finally:
        worker_manager.stop()
        worker.cancel()
        await asyncio.wait({worker})
        await db_manager.close_all()

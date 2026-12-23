import gc
from collections.abc import AsyncIterator
from dataclasses import dataclass
from unittest.mock import MagicMock

import flet
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from chronicler.core import extras
from chronicler.core.config import CONFIG_FILE_ENV_VAR, get_settings
from chronicler.core.database import Base
from chronicler.core.database_manager import DatabaseManager
from tests.isolation import isolate_home

LOCK_TIMEOUT = 0.2
"""Seconds `two_sessions` waits on a lock, so contention tests fail fast instead of in 5s."""


@pytest.fixture(autouse=True)
def mock_flet_app(monkeypatch):
    """
    Keeps any accidental attempt to actually launch a Flet window from opening one during a
    test run.
    """
    monkeypatch.setattr(flet, "app", MagicMock())
    if hasattr(flet, "run"):
        monkeypatch.setattr(flet, "run", MagicMock())


@pytest.fixture(scope="session", autouse=True)
def report_the_last_leaks():
    """
    Finds what the last tests leaked while pytest can still fail for it.

    Under `pytest -n`, an error raised while a worker shuts down is lost, and the run passes.
    """
    yield
    gc.collect()


@pytest.fixture(autouse=True)
def messages_for_a_terminal(monkeypatch):
    """Starting the desktop makes messages refer to its settings page, for the whole process."""
    monkeypatch.setattr(extras, "refers_to_settings", False)


@pytest_asyncio.fixture
async def async_session():
    """An in-memory archive database session."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session

    await engine.dispose()


@dataclass
class TwoSessions:
    """A file-backed workspace and two independent connections to its `chronicler.db`."""

    db_manager: DatabaseManager
    first: AsyncSession
    second: AsyncSession


@pytest_asyncio.fixture
async def two_sessions(tmp_path) -> AsyncIterator[TwoSessions]:
    """
    Two sessions on one real workspace database, for tests that need a write lock.

    `async_session` is a single in-memory connection, where nothing can ever wait on a
    lock. Here a flushed, uncommitted write in `first` makes a write in `second` raise
    "database is locked" after `LOCK_TIMEOUT`. `db_manager` uses the same timeout, so
    code under test that opens its own sessions fails just as fast.
    """
    db_manager = DatabaseManager(tmp_path / "workspace", busy_timeout=LOCK_TIMEOUT)
    await db_manager.init_archive()
    async with (
        db_manager.get_archive_session() as first,
        db_manager.get_archive_session() as second,
    ):
        yield TwoSessions(db_manager, first, second)
    await db_manager.close_all()


REAL_HOME = "real_home"


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        f"{REAL_HOME}: keep the real home directory; `isolated_config` does nothing. Only for "
        "tests that start a child Python, which needs HOME to find a user-site install.",
    )


@pytest.fixture(autouse=True)
def isolated_config(request, monkeypatch, tmp_path_factory):
    """
    Keeps Settings() away from the developer's real configuration, in every test.

    Without this, any test that reads or writes settings passes or fails depending on
    whose machine it runs on. Autouse, because opting in was forgotten more than once.
    Yields the config file's directory, or None for a test marked `real_home`.
    """
    if request.node.get_closest_marker(REAL_HOME):
        yield None
        return
    # Its own directory, so a test's `tmp_path` stays as empty as the test left it.
    home = tmp_path_factory.mktemp("home")
    isolate_home(monkeypatch, home)
    monkeypatch.setenv(CONFIG_FILE_ENV_VAR, str(home / "settings.yaml"))
    get_settings.cache_clear()
    yield home
    get_settings.cache_clear()

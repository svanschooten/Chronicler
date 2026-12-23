import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import UUID
from weakref import WeakKeyDictionary

from sqlalchemy import select
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from chronicler.core.database import DBChronicle, DBTask
from chronicler.core.file_staging import STAGED_ID_LENGTH, is_staged_name
from chronicler.core.models import TaskStatus
from chronicler.core.schema import behind_head, run_alembic_upgrade
from chronicler.core.workspace_lock import WorkspaceLock

logger = logging.getLogger(__name__)

EXPORTS_DIR = "exports"

_migration_locks: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = WeakKeyDictionary()


def _migration_lock() -> asyncio.Lock:
    """
    The one lock every migration takes, whichever workspace it is for: Alembic goes through
    a process-global proxy, and the desktop tries a second workspace while the first is open.
    One per event loop, since an asyncio lock cannot be shared between them.
    """
    return _migration_locks.setdefault(asyncio.get_running_loop(), asyncio.Lock())


def _clear_files(directory: Path, leftover: Callable[[str], bool] = lambda name: True) -> None:
    """
    Removes the files directly in `directory`, if it exists, whose name is `leftover`. Ones
    in use are skipped.
    """
    if not directory.is_dir():
        return
    for path in directory.iterdir():
        if path.is_file() and leftover(path.name):
            try:
                path.unlink()
            except OSError:
                logger.warning(f"Could not remove leftover file {path}")


class DatabaseManager:
    def __init__(self, workspace_path: Path, busy_timeout: float = 5.0):
        """
        `busy_timeout` is how many seconds a connection waits on another one's write lock
        before raising "database is locked". Tests lower it so contention fails fast.
        """
        self.workspace_path = workspace_path
        self.archive_db_path = workspace_path / "chronicler.db"
        self._connect_args = {"timeout": busy_timeout}
        self.archive_engine = create_async_engine(
            f"sqlite+aiosqlite:///{self.archive_db_path}", connect_args=self._connect_args
        )
        self.archive_session_factory = async_sessionmaker(
            self.archive_engine, expire_on_commit=False
        )
        self._project_engines: dict[str, AsyncEngine] = {}
        self._linked_paths: dict[str, Path | None] = {}
        # Bumped by `close_project`, so a lookup that read the row before a close cannot
        # remember what it read after it.
        self._closes: dict[str, int] = {}
        self._chronicle_locks: dict[str, asyncio.Lock] = {}
        self._write_locks: dict[str, asyncio.Lock] = {}
        self._workspace_lock = WorkspaceLock(workspace_path)

    async def init_archive(self):
        """
        Opens the workspace for this process. Raises WorkspaceLockedError if another
        process has it open: one workspace belongs to one process. Raises
        WorkspaceLockUnavailableError if its filesystem cannot take the lock at all, and
        WorkspaceNotWritableError if the folder cannot be written to. See docs/storage.md.
        """
        self._workspace_lock.acquire()
        try:
            (self.workspace_path / "imports").mkdir(parents=True, exist_ok=True)
            _clear_files(self.workspace_path / EXPORTS_DIR)
            async with _migration_lock():
                async with self.archive_engine.begin() as conn:
                    await conn.run_sync(run_alembic_upgrade, "archive")
            await self._clear_imports()
        except Exception:
            await self.archive_engine.dispose()
            self._workspace_lock.release()
            raise

    async def _clear_imports(self) -> None:
        """
        Removes staged files that no task needs any more: from an import that never got
        queued, or whose task or chronicle was deleted. A task that is not DONE keeps its
        file, since it can still run or be run again. A staged name starts with a random
        id, so looking for that in the payloads' text is enough, also after the workspace
        was moved. Not the whole name: JSON escapes a suffix that is not ASCII.
        """
        async with self.get_archive_session() as session:
            payloads = await session.scalars(
                select(DBTask.data).where(
                    DBTask.status != TaskStatus.DONE, DBTask.data.is_not(None)
                )
            )
            needed = "\n".join(data for data in payloads if data)
        await asyncio.to_thread(
            _clear_files,
            self.workspace_path / "imports",
            lambda name: is_staged_name(name) and name[:STAGED_ID_LENGTH] not in needed,
        )

    @property
    def imports_path(self) -> Path:
        """Where files are staged. A pure lookup: `init_archive` makes the folder."""
        return self.workspace_path / "imports"

    def get_imports_path(self) -> Path:
        path = self.imports_path
        path.mkdir(parents=True, exist_ok=True)
        return path

    def get_exports_path(self) -> Path:
        """
        Where an archive is built before it is handed over: on the workspace's disk, since a
        system temporary directory can be memory. Each file there belongs to one export in
        flight, so whatever is left when the workspace opens was abandoned and is removed.
        """
        path = self.workspace_path / EXPORTS_DIR
        path.mkdir(parents=True, exist_ok=True)
        return path

    def sources_path_for(self, chronicle_id: str, project_path: Path | None = None) -> Path:
        """
        A chronicle's audio directory: beside a linked project.db, otherwise in the
        workspace. A linked chronicle's files were never in the workspace, so looking
        there made every one of its sources read as missing. See docs/storage.md.

        A pure lookup: reading must not create folders. Use `ensure_sources_path_for`
        when about to write audio.
        """
        return self._chronicle_root(chronicle_id, project_path) / "sources"

    def ensure_sources_path_for(self, chronicle_id: str, project_path: Path | None = None) -> Path:
        path = self.sources_path_for(chronicle_id, project_path)
        path.mkdir(parents=True, exist_ok=True)
        return path

    def snapshots_path_for(self, chronicle_id: str, project_path: Path | None = None) -> Path:
        """
        Where copies of a chronicle's database go before a destructive change. A pure lookup:
        `SnapshotStore` makes the folder when it writes one.
        """
        return self._chronicle_root(chronicle_id, project_path) / "snapshots"

    def project_file_for(self, chronicle_id: str, project_path: Path | None = None) -> Path:
        """A chronicle's database file: the linked one, or its place in the workspace."""
        return project_path or self._chronicle_root(chronicle_id, None) / "project.db"

    def _chronicle_root(self, chronicle_id: str, project_path: Path | None) -> Path:
        """The directory a chronicle's project.db lives in, linked or not."""
        if project_path is not None:
            return project_path.parent
        return self.workspace_path / "chronicles" / chronicle_id

    def get_archive_session(self) -> AsyncSession:
        return self.archive_session_factory()

    async def project_path_for(
        self, chronicle_id: UUID | str, must_exist: bool = False
    ) -> Path | None:
        """
        A linked chronicle's project.db, wherever the user put it; None is the default
        location in the workspace. Read through a short archive session of its own, so a
        caller's open session is never touched, and remembered until `close_project`.

        With `must_exist`, a chronicle with no row raises LookupError (deleted while a task
        waited, or never there), and a linked one whose file has moved FileNotFoundError:
        reading must not create a new empty database. Without it an unknown chronicle is
        simply not linked.
        """
        key = str(chronicle_id)
        if key in self._linked_paths:
            path = self._linked_paths[key]
        else:
            closes = self._closes.get(key, 0)
            async with self.get_archive_session() as session:
                row = (
                    await session.execute(
                        select(DBChronicle.project_path).where(DBChronicle.id == key)
                    )
                ).first()
            if row is None:
                if must_exist:
                    raise LookupError(f"No chronicle {key}")
                return None
            path = Path(row[0]) if row[0] else None
            # Not remembered if `close_project` ran while the row was read: the row may
            # have gone or changed since, and the next lookup reads it again.
            if self._closes.get(key, 0) == closes:
                self._linked_paths[key] = path
        if must_exist and path and not path.is_file():
            raise FileNotFoundError(f"The linked project database {path} was not found")
        return path

    async def would_upgrade_linked(self, chronicle_id: UUID | str) -> bool:
        """
        Whether opening this chronicle would migrate a linked project.db that this process
        has not opened yet. Its file may be shared, and once upgraded an older Chronicler
        cannot open it, so only an explicit open should do that - not, say, a search
        across the workspace. A chronicle in the workspace is never "linked" here. See
        docs/storage.md.
        """
        key = str(chronicle_id)
        if key in self._project_engines:
            return False
        path = await self.project_path_for(key)
        if path is None:
            return False
        return await asyncio.to_thread(behind_head, path)

    async def get_project_session(
        self, chronicle_id: UUID | str, must_exist: bool = False
    ) -> AsyncSession:
        """
        A session on one chronicle's project database. The caller closes it, with
        `async with`. Prefer `transaction` to write; `must_exist` is described on
        `project_path_for`.
        """
        key = str(chronicle_id)
        path = await self.project_path_for(key, must_exist=must_exist)
        engine = await self._project_engine(key, path)
        return async_sessionmaker(engine, expire_on_commit=False)()

    @asynccontextmanager
    async def transaction(
        self, chronicle_id: UUID | str, must_exist: bool = True
    ) -> AsyncIterator[AsyncSession]:
        """
        One project database transaction: committed when the block ends, rolled back if it
        raises. Do not call `commit` inside it.

        Holds the chronicle's write lock from before the database is opened until after the
        commit, so a restore cannot replace the file in between. Never open a second one on
        the same chronicle inside it: that would wait for itself. See docs/storage.md.
        """
        async with self._write_lock(str(chronicle_id)):
            session = await self.get_project_session(chronicle_id, must_exist=must_exist)
            async with session, session.begin():
                yield session

    async def _project_engine(
        self, chronicle_id: str, custom_path: Path | None = None
    ) -> AsyncEngine:
        """
        The engine for one chronicle, creating and migrating it at most once.

        `NullPool`: a connection lives only as long as its session, so a cached engine holds
        no thread and no open file. The cache is what remembers that a database is migrated.

        One lock for every chronicle, not one per chronicle: Alembic drives migrations
        through a process-global proxy, so two chains running concurrently corrupt each
        other's context even when they target different files. See docs/storage.md.
        """
        # The chronicle's own lock first: a restore holds it while it swaps the file, so
        # nothing reopens the database between closing it and the swap.
        async with self._chronicle_lock(chronicle_id):
            return await self._open_project_engine(chronicle_id, custom_path)

    @asynccontextmanager
    async def replacing_project(self, chronicle_id: str) -> AsyncIterator[None]:
        """
        Closes a chronicle's database and keeps it closed while the block replaces its file. A
        write that is still running is waited for first.

        `_project_engine` takes the chronicle's own lock too: the transcript view loads three
        panels at once, and any of them would otherwise reopen the file before it is replaced.
        """
        # Always in this order: `transaction` opens the engine, which takes the second lock,
        # while it holds the first.
        async with self._write_lock(chronicle_id), self._chronicle_lock(chronicle_id):
            await self.close_project(chronicle_id)
            yield

    def _chronicle_lock(self, chronicle_id: str) -> asyncio.Lock:
        return self._chronicle_locks.setdefault(chronicle_id, asyncio.Lock())

    def _write_lock(self, chronicle_id: str) -> asyncio.Lock:
        return self._write_locks.setdefault(chronicle_id, asyncio.Lock())

    async def _open_project_engine(
        self, chronicle_id: str, custom_path: Path | None
    ) -> AsyncEngine:
        engine = self._project_engines.get(chronicle_id)
        if engine is not None:
            return engine

        async with _migration_lock():
            engine = self._project_engines.get(chronicle_id)
            if engine is not None:
                return engine

            project_db_path = self.project_file_for(chronicle_id, custom_path)
            project_db_path.parent.mkdir(parents=True, exist_ok=True)

            engine = create_async_engine(
                f"sqlite+aiosqlite:///{project_db_path}",
                connect_args=self._connect_args,
                poolclass=NullPool,
            )
            try:
                async with engine.begin() as conn:
                    await conn.run_sync(run_alembic_upgrade, "project")
            except Exception:
                await engine.dispose()
                raise

            self._project_engines[chronicle_id] = engine
            return engine

    async def close_project(self, chronicle_id: str) -> None:
        """
        Forgets one chronicle's project database: where it is linked, and that it was
        migrated. The next open looks the chronicle up afresh and migrates whatever file is
        at that path. Call it whenever the row's `project_path` changes or the row goes.

        Connections are not pooled, so none outlive their session; a session still open
        when this runs keeps its file open until it closes. See docs/storage.md.
        """
        self._closes[chronicle_id] = self._closes.get(chronicle_id, 0) + 1
        self._linked_paths.pop(chronicle_id, None)
        engine = self._project_engines.pop(chronicle_id, None)
        if engine is not None:
            await engine.dispose()

    async def close_all(self):
        await self.archive_engine.dispose()
        for engine in self._project_engines.values():
            await engine.dispose()
        self._project_engines.clear()
        self._linked_paths.clear()
        self._workspace_lock.release()

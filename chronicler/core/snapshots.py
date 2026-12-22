"""Copies of a chronicle's database, kept from before a change that replaces text."""

import asyncio
import logging
import os
import re
import shutil
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from uuid import UUID

from chronicler.core.database_manager import DatabaseManager
from chronicler.core.models import Snapshot
from chronicler.core.schema import check_linkable_project

logger = logging.getLogger(__name__)

SNAPSHOTS_KEPT = 3
"""
How many snapshots of one kind a chronicle keeps: the oldest, which holds the transcript
as it was before the first such change, and the newest of the rest.
"""

SNAPSHOT_STAMP = "%Y%m%d-%H%M%S-%f"
SWAP_ATTEMPTS = 5
SWAP_BACKOFF_SECONDS = 0.1


def _snapshot_pattern(chronicle_id: str) -> re.Pattern[str]:
    """`before-<kind>-<chronicle id>-<stamp>.db`; the id keeps linked chronicles apart."""
    return re.compile(
        rf"^before-(?P<kind>[a-z]+)-{re.escape(chronicle_id)}-(?P<stamp>\d{{8}}-\d{{6}}-\d{{6}})\.db$"
    )


def _vacuum_statement(destination: Path) -> str:
    literal = str(destination).replace("'", "''")
    return f"VACUUM INTO '{literal}'"


def _vacuum_into(source: Path, destination: Path) -> None:
    connection = sqlite3.connect(source)
    try:
        connection.execute(_vacuum_statement(destination))
    finally:
        connection.close()


def _rebuild_search_index(path: Path) -> None:
    """
    Rebuilds a chronicle's FTS index from its lines. The index is keyed on the implicit
    rowid of `transcript_lines`, which SQLite may renumber when it copies the table; a stale
    index finds the wrong lines rather than failing. See docs/search.md.
    """
    connection = sqlite3.connect(path)
    try:
        has_index = connection.execute(
            "SELECT 1 FROM sqlite_master WHERE name = 'transcript_search'"
        ).fetchone()
        if has_index:
            connection.execute(
                "INSERT INTO transcript_search(transcript_search) VALUES ('rebuild')"
            )
            connection.commit()
    finally:
        connection.close()


def _swap_in(snapshot: Path, live: Path) -> None:
    """
    Puts a copy of `snapshot` where `live` is, indexed and ready. The copy is made beside the
    live file and renamed over it, so the swap is one step: a crash leaves the old file or the
    new one, never half of either. The snapshot itself stays, so a restore can be repeated.
    """
    staged = live.with_name(live.name + ".restoring")
    try:
        shutil.copyfile(snapshot, staged)
        _rebuild_search_index(staged)
        for attempt in range(SWAP_ATTEMPTS):
            try:
                os.replace(staged, live)
                return
            except PermissionError:
                # Windows refuses to replace a file something still has open; a virus
                # scanner does the same for a moment.
                if attempt == SWAP_ATTEMPTS - 1:
                    raise
                time.sleep(SWAP_BACKOFF_SECONDS * (attempt + 1))
    finally:
        staged.unlink(missing_ok=True)


class SnapshotStore:
    """
    Makes, lists, prunes and restores a chronicle's snapshots. It holds no state: every store
    over one `DatabaseManager` is the same. See docs/storage.md.
    """

    def __init__(self, db_manager: DatabaseManager):
        self.db_manager = db_manager

    async def snapshot_project(
        self, chronicle_id: UUID | str, destination: Path, must_exist: bool = True
    ) -> Path:
        """
        Writes a consistent copy of one chronicle's database to `destination`.

        `VACUUM INTO` rather than a file copy: another session may be writing to the file,
        so copying it could catch a write half-made. SQLite builds the copy from committed
        pages instead, without disturbing that session. See docs/storage.md.

        `must_exist` as on `project_path_for`: copying a linked database that has moved
        must not create an empty one in its place.
        """
        if destination.exists():  # noqa: ASYNC240 - one stat
            raise FileExistsError(f"Refusing to overwrite {destination}")

        key = str(chronicle_id)
        # Checked before a folder is made beside a linked file that has moved.
        await self.db_manager.project_path_for(key, must_exist=must_exist)
        destination.parent.mkdir(parents=True, exist_ok=True)
        async with await self.db_manager.get_project_session(key, must_exist=must_exist) as session:
            connection = await session.connection()
            await connection.exec_driver_sql(_vacuum_statement(destination))
        return destination

    async def snapshot_before(
        self, chronicle_id: UUID | str, kind: str, must_exist: bool = True
    ) -> Path:
        """
        Copies the chronicle's database to `snapshots/before-<kind>-<id>-<time>.db` beside its
        project.db, then prunes that kind to `SNAPSHOTS_KEPT`. Call it before a change that
        drops or replaces text, outside any transaction: VACUUM INTO cannot run inside one.
        See docs/storage.md.
        """
        key = str(chronicle_id)
        # Checked before the snapshots folder is made beside a linked file that has moved.
        path = await self.db_manager.project_path_for(key, must_exist=must_exist)
        directory = self.db_manager.snapshots_path_for(key, path)
        prefix = f"before-{kind}-{key}-"
        destination = directory / f"{prefix}{datetime.now().strftime(SNAPSHOT_STAMP)}.db"
        await self.snapshot_project(key, destination, must_exist=must_exist)
        self._prune_snapshots(directory, prefix)
        return destination

    @staticmethod
    def _prune_snapshots(directory: Path, prefix: str, spare: Path | None = None) -> None:
        """
        Keeps `SNAPSHOTS_KEPT` of one kind, and `spare` on top of that. One that cannot be
        removed is logged and left for the next time: the copy itself was made.
        """
        snapshots = sorted(directory.glob(f"{prefix}*.db"))
        oldest, rest = snapshots[:1], snapshots[1:]
        for old in rest[: max(len(rest) - (SNAPSHOTS_KEPT - len(oldest)), 0)]:
            if old == spare:
                continue
            try:
                old.unlink()
            except OSError as error:
                logger.warning(f"Could not remove the old snapshot {old}: {error}")

    async def list_snapshots(self, chronicle_id: UUID | str) -> list[Snapshot]:
        """This chronicle's snapshots, newest first. Reads only: no folder is created."""
        key = str(chronicle_id)
        path = await self.db_manager.project_path_for(key, must_exist=True)
        directory = self.db_manager.snapshots_path_for(key, path)
        if not directory.is_dir():
            return []
        pattern = _snapshot_pattern(key)
        found = []
        for file in directory.iterdir():
            match = pattern.match(file.name)
            if match and file.is_file():
                found.append(
                    Snapshot(
                        name=file.name,
                        kind=match["kind"],
                        created_at=datetime.strptime(match["stamp"], SNAPSHOT_STAMP),
                        size_bytes=file.stat().st_size,
                    )
                )
        return sorted(found, key=lambda s: s.created_at, reverse=True)

    async def restore_project(self, chronicle_id: UUID | str, snapshot_name: str) -> None:
        """
        Replaces the chronicle's database with one of its snapshots.

        The state being replaced is snapshotted first (kind `restore`), so a restore can be undone
        like anything else. Older ones are pruned only once the file is replaced, and never the one
        being restored, so it can be restored again. A write that is still running is waited for,
        and so is in that snapshot; see `DatabaseManager.replacing_project`. The restored file is
        indexed before anything can open it. Raises LookupError for a name that is not one of this
        chronicle's snapshots, and LinkRefusedError for one a newer Chronicler wrote. Whatever
        still has a session open on the file can make the swap fail on Windows, after a few
        retries.
        """
        key = str(chronicle_id)
        path = await self.db_manager.project_path_for(key, must_exist=True)
        live = self.db_manager.project_file_for(key, path)
        directory = self.db_manager.snapshots_path_for(key, path)
        snapshot = directory / snapshot_name
        if (
            Path(snapshot_name).name != snapshot_name
            or not _snapshot_pattern(key).match(snapshot_name)
            or not snapshot.is_file()
        ):
            raise LookupError(f"No snapshot {snapshot_name!r} for chronicle {key}")
        await asyncio.to_thread(check_linkable_project, snapshot)

        async with self.db_manager.replacing_project(key):
            prefix = f"before-restore-{key}-"
            if live.is_file():
                safety = directory / f"{prefix}{datetime.now().strftime(SNAPSHOT_STAMP)}.db"
                await asyncio.to_thread(_vacuum_into, live, safety)
            await asyncio.to_thread(_swap_in, snapshot, live)
            # Not before the swap: the snapshot being restored could be the one to go.
            self._prune_snapshots(directory, prefix, spare=snapshot)
        logger.info(f"Restored chronicle {key} from {snapshot_name}")

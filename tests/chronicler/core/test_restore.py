"""Undoing a clean, an overwriting import or a re-transcription from its snapshot."""

import asyncio
import json
import time
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
import pytest_asyncio

from chronicler.core.database_manager import DatabaseManager
from chronicler.core.models import Task, TaskType, TranscriptLine
from chronicler.core.processing.handlers import CleanHandler, ImportHandler
from chronicler.core.snapshots import SnapshotStore, _swap_in
from chronicler.core.sqlite import SQLiteTranscriptRepository
from tests.projects import register_chronicle


async def _noop(_progress: int) -> None:
    pass


def _handlers(db_manager):
    return SimpleNamespace(
        handle_import=ImportHandler(db_manager).handle_import,
        handle_clean=CleanHandler(db_manager).handle_clean,
    )


async def _import(handlers, db_manager, chronicle_id, text, append=False):
    file = db_manager.get_imports_path() / f"{uuid4().hex}.txt"
    file.write_text(text)
    data = {"file_path": str(file)}
    if append:
        data["append"] = True
    await handlers.handle_import(
        Task(type=TaskType.IMPORT, chronicle_id=chronicle_id, data=json.dumps(data)), _noop
    )


async def _texts(db_manager, chronicle_id):
    async with await db_manager.get_project_session(str(chronicle_id)) as session:
        return [line.text for line in await SQLiteTranscriptRepository(session).get_lines()]


async def _found(db_manager, chronicle_id, query):
    async with await db_manager.get_project_session(str(chronicle_id)) as session:
        return [line.text for line in await SQLiteTranscriptRepository(session).search(query)]


@pytest_asyncio.fixture
async def workspace(tmp_path):
    db_manager = DatabaseManager(tmp_path)
    chronicle_id = uuid4()
    await register_chronicle(db_manager, chronicle_id)
    yield db_manager, _handlers(db_manager), chronicle_id
    await db_manager.close_all()


@pytest.mark.asyncio
async def test_a_clean_can_be_undone(workspace):
    db_manager, handlers, chronicle_id = workspace
    await _import(handlers, db_manager, chronicle_id, "Alice: Um\nAlice: We ride at dawn\n")
    await handlers.handle_clean(Task(type=TaskType.CLEAN, chronicle_id=chronicle_id), _noop)
    cleaned = await _texts(db_manager, chronicle_id)

    (snapshot,) = await SnapshotStore(db_manager).list_snapshots(chronicle_id)
    await SnapshotStore(db_manager).restore_project(chronicle_id, snapshot.name)

    assert snapshot.kind == "clean"
    assert await _texts(db_manager, chronicle_id) == ["Um", "We ride at dawn"]
    assert cleaned != ["Um", "We ride at dawn"]


@pytest.mark.asyncio
async def test_an_overwriting_import_can_be_undone_but_the_first_import_needs_no_copy(workspace):
    db_manager, handlers, chronicle_id = workspace
    await _import(handlers, db_manager, chronicle_id, "Alice: First transcript\n")
    assert await SnapshotStore(db_manager).list_snapshots(chronicle_id) == []

    await _import(handlers, db_manager, chronicle_id, "Bob: Something else\n")
    (snapshot,) = await SnapshotStore(db_manager).list_snapshots(chronicle_id)
    await SnapshotStore(db_manager).restore_project(chronicle_id, snapshot.name)

    assert snapshot.kind == "import"
    assert await _texts(db_manager, chronicle_id) == ["First transcript"]


@pytest.mark.asyncio
async def test_appending_keeps_everything_so_it_makes_no_copy(workspace):
    db_manager, handlers, chronicle_id = workspace
    await _import(handlers, db_manager, chronicle_id, "Alice: One\n")

    await _import(handlers, db_manager, chronicle_id, "Alice: Two\n", append=True)

    assert await SnapshotStore(db_manager).list_snapshots(chronicle_id) == []


@pytest.mark.asyncio
async def test_a_restore_can_itself_be_undone_and_repeated(workspace):
    db_manager, handlers, chronicle_id = workspace
    await _import(handlers, db_manager, chronicle_id, "Alice: Original\n")
    await _import(handlers, db_manager, chronicle_id, "Alice: Replacement\n")
    (overwritten,) = await SnapshotStore(db_manager).list_snapshots(chronicle_id)

    await SnapshotStore(db_manager).restore_project(chronicle_id, overwritten.name)
    restores = [
        s
        for s in await SnapshotStore(db_manager).list_snapshots(chronicle_id)
        if s.kind == "restore"
    ]
    await SnapshotStore(db_manager).restore_project(chronicle_id, restores[0].name)

    assert await _texts(db_manager, chronicle_id) == ["Replacement"]
    await SnapshotStore(db_manager).restore_project(chronicle_id, overwritten.name)
    assert await _texts(db_manager, chronicle_id) == ["Original"]


async def _three_restores(db_manager, handlers, chronicle_id):
    """The texts One, Two and Three, each kept in a snapshot from before a restore."""
    store = SnapshotStore(db_manager)
    await _import(handlers, db_manager, chronicle_id, "Alice: One\n")
    base = await store.snapshot_before(chronicle_id, "clean")
    for text in ("One", "Two", "Three"):
        await _import(handlers, db_manager, chronicle_id, f"Alice: {text}\n")
        await store.restore_project(chronicle_id, base.name)
    return [s for s in await store.list_snapshots(chronicle_id) if s.kind == "restore"]


@pytest.mark.asyncio
@pytest.mark.parametrize("position, text", [(0, "Three"), (1, "Two"), (2, "One")])
async def test_every_snapshot_of_a_restore_can_be_restored_twice(workspace, position, text):
    """The restore's own snapshot is one more of that kind, so pruning took the middle one."""
    db_manager, handlers, chronicle_id = workspace
    chosen = (await _three_restores(db_manager, handlers, chronicle_id))[position]
    store = SnapshotStore(db_manager)

    for _ in range(2):
        await _import(handlers, db_manager, chronicle_id, "Alice: Something else\n")
        await store.restore_project(chronicle_id, chosen.name)
        assert await _texts(db_manager, chronicle_id) == [text]


@pytest.mark.asyncio
async def test_a_restore_that_fails_costs_no_snapshot(workspace):
    db_manager, handlers, chronicle_id = workspace
    before = await _three_restores(db_manager, handlers, chronicle_id)
    store = SnapshotStore(db_manager)

    with (
        patch("chronicler.core.snapshots._swap_in", side_effect=PermissionError("in use")),
        pytest.raises(PermissionError),
    ):
        await store.restore_project(chronicle_id, before[1].name)

    left = {s.name for s in await store.list_snapshots(chronicle_id)}
    assert {s.name for s in before} <= left


@pytest.mark.asyncio
async def test_an_old_snapshot_that_cannot_be_removed_does_not_fail_the_restore(workspace):
    """By then the file is replaced, so an error would say it was not."""
    db_manager, handlers, chronicle_id = workspace
    newest, *_ = await _three_restores(db_manager, handlers, chronicle_id)

    unlink = Path.unlink

    def in_use(path, **options):
        if path.name.startswith("before-restore-"):
            raise PermissionError("in use")
        unlink(path, **options)

    with patch("pathlib.Path.unlink", in_use):
        await SnapshotStore(db_manager).restore_project(chronicle_id, newest.name)

    assert await _texts(db_manager, chronicle_id) == ["Three"]


@pytest.mark.asyncio
async def test_search_finds_the_restored_lines_not_the_replaced_ones(workspace):
    db_manager, handlers, chronicle_id = workspace
    await _import(handlers, db_manager, chronicle_id, "Alice: dragons everywhere\n")
    await _import(handlers, db_manager, chronicle_id, "Alice: only goblins here\n")
    (snapshot,) = await SnapshotStore(db_manager).list_snapshots(chronicle_id)

    await SnapshotStore(db_manager).restore_project(chronicle_id, snapshot.name)

    assert await _found(db_manager, chronicle_id, "dragons") == ["dragons everywhere"]
    assert await _found(db_manager, chronicle_id, "goblins") == []


@pytest.mark.asyncio
async def test_snapshots_are_listed_newest_first(workspace):
    db_manager, handlers, chronicle_id = workspace
    await _import(handlers, db_manager, chronicle_id, "Alice: One\n")
    for _ in range(2):
        await _import(handlers, db_manager, chronicle_id, "Alice: Again\n")

    snapshots = await SnapshotStore(db_manager).list_snapshots(chronicle_id)

    assert [s.created_at for s in snapshots] == sorted(
        (s.created_at for s in snapshots), reverse=True
    )
    assert len(snapshots) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "name",
    ["../../etc/passwd", "project.db", "before-clean-someone-else-20260101-000000-000000.db"],
)
async def test_only_this_chronicles_snapshots_can_be_restored(workspace, name):
    db_manager, handlers, chronicle_id = workspace
    await _import(handlers, db_manager, chronicle_id, "Alice: Kept\n")

    with pytest.raises(LookupError):
        await SnapshotStore(db_manager).restore_project(chronicle_id, name)

    assert await _texts(db_manager, chronicle_id) == ["Kept"]


@pytest.mark.asyncio
async def test_another_chronicles_snapshot_in_a_shared_folder_is_refused(tmp_path):
    db_manager = DatabaseManager(tmp_path)
    first, second = uuid4(), uuid4()
    folder = tmp_path / "shared"
    await register_chronicle(db_manager, first, folder / "a.db")
    await register_chronicle(db_manager, second, folder / "b.db")
    handlers = _handlers(db_manager)
    try:
        for chronicle_id in (first, second):  # a linked project is opened, never created
            async with await db_manager.get_project_session(str(chronicle_id)):
                pass
        await _import(handlers, db_manager, second, "Bob: Other\n")
        await _import(handlers, db_manager, first, "Alice: One\n")
        await _import(handlers, db_manager, first, "Alice: Two\n")
        (snapshot,) = await SnapshotStore(db_manager).list_snapshots(first)
        assert await SnapshotStore(db_manager).list_snapshots(second) == []

        with pytest.raises(LookupError):
            await SnapshotStore(db_manager).restore_project(second, snapshot.name)
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_panels_opening_during_a_restore_wait_and_then_see_the_restored_file(workspace):
    """The transcript view loads three panels at once; none may reopen the old file mid-swap."""
    db_manager, handlers, chronicle_id = workspace
    await _import(handlers, db_manager, chronicle_id, "Alice: Original\n")
    await _import(handlers, db_manager, chronicle_id, "Alice: Replacement\n")
    (snapshot,) = await SnapshotStore(db_manager).list_snapshots(chronicle_id)

    async def read():
        return await _texts(db_manager, chronicle_id)

    results = await asyncio.gather(
        SnapshotStore(db_manager).restore_project(chronicle_id, snapshot.name),
        read(),
        read(),
        read(),
    )

    assert await _texts(db_manager, chronicle_id) == ["Original"]
    assert all(texts in (["Original"], ["Replacement"]) for texts in results[1:])


@pytest.mark.asyncio
async def test_restoring_through_the_service_refreshes_the_workspace_record(tmp_path):
    from chronicler.core.models import Chronicle
    from chronicler.core.services.chronicle_service import ChronicleService
    from chronicler.core.services.transcript_service import TranscriptService
    from chronicler.core.sqlite import SQLiteChronicleRepository

    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    handlers = _handlers(db_manager)
    try:
        async with db_manager.get_archive_session() as session:
            repository = SQLiteChronicleRepository(session)
            chronicle = await repository.create(Chronicle(title="Restorable"))
            service = ChronicleService(
                repository, db_manager, TranscriptService(db_manager, repository)
            )
            await _import(handlers, db_manager, chronicle.id, "Alice: One\nBob: Two\n")
            await _import(handlers, db_manager, chronicle.id, "Carol: Only me\n")
            (snapshot,) = await service.list_snapshots(chronicle.id)

            restored = await service.restore_snapshot(chronicle.id, snapshot.name)

        assert restored.speakers_count == 2
    finally:
        await db_manager.close_all()


async def _add_line(repo, text):
    speaker = await repo.get_or_create_speaker("Alice")
    await repo.add_lines(
        [
            TranscriptLine(
                speaker_id=speaker.id,
                speaker_name="Alice",
                text=text,
                start_time=9.0,
                end_time=10.0,
            )
        ]
    )


@pytest.mark.asyncio
async def test_a_restore_waits_for_a_write_that_is_still_running(workspace):
    """Ticket 091: the write reported success, into a file that had been replaced."""
    db_manager, handlers, chronicle_id = workspace
    await _import(handlers, db_manager, chronicle_id, "Alice: Original\n")
    await _import(handlers, db_manager, chronicle_id, "Alice: Replacement\n")
    (snapshot,) = await SnapshotStore(db_manager).list_snapshots(chronicle_id)
    written, may_commit = asyncio.Event(), asyncio.Event()

    async def write():
        async with db_manager.transaction(chronicle_id) as session:
            await _add_line(SQLiteTranscriptRepository(session), "Just typed")
            written.set()
            await may_commit.wait()

    writing = asyncio.create_task(write())
    await written.wait()
    restoring = asyncio.create_task(
        SnapshotStore(db_manager).restore_project(chronicle_id, snapshot.name)
    )
    done, _ = await asyncio.wait({restoring}, timeout=0.5)
    waited = not done
    may_commit.set()
    await writing
    await restoring

    assert waited, "the restore replaced the file under a running write"
    assert await _texts(db_manager, chronicle_id) == ["Original"]
    [safety] = [
        s
        for s in await SnapshotStore(db_manager).list_snapshots(chronicle_id)
        if s.kind == "restore"
    ]
    await SnapshotStore(db_manager).restore_project(chronicle_id, safety.name)
    assert await _texts(db_manager, chronicle_id) == ["Replacement", "Just typed"]


@pytest.mark.asyncio
async def test_a_write_that_starts_during_a_restore_lands_in_the_restored_file(workspace):
    db_manager, handlers, chronicle_id = workspace
    await _import(handlers, db_manager, chronicle_id, "Alice: Original\n")
    await _import(handlers, db_manager, chronicle_id, "Alice: Replacement\n")
    (snapshot,) = await SnapshotStore(db_manager).list_snapshots(chronicle_id)
    writes = []

    async def write():
        async with db_manager.transaction(chronicle_id) as session:
            await _add_line(SQLiteTranscriptRepository(session), "Just typed")

    def swap(source, live):
        # Runs in a worker thread, at the moment nothing may write.
        writes.append(asyncio.run_coroutine_threadsafe(write(), loop))
        time.sleep(0.2)
        assert not writes[0].done()
        _swap_in(source, live)

    loop = asyncio.get_running_loop()
    with patch("chronicler.core.snapshots._swap_in", side_effect=swap):
        await SnapshotStore(db_manager).restore_project(chronicle_id, snapshot.name)
    await asyncio.wrap_future(writes[0])

    assert await _texts(db_manager, chronicle_id) == ["Original", "Just typed"]


@pytest.mark.asyncio
async def test_a_failed_write_does_not_block_the_next_one(workspace):
    db_manager, _handlers_, chronicle_id = workspace
    with pytest.raises(RuntimeError, match="broken"):
        async with db_manager.transaction(chronicle_id):
            raise RuntimeError("broken")

    async with asyncio.timeout(5), db_manager.transaction(chronicle_id) as session:
        await _add_line(SQLiteTranscriptRepository(session), "Second try")

    assert await _texts(db_manager, chronicle_id) == ["Second try"]

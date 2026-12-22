"""Tests for the IMPORT task handler."""

import asyncio
import json
import threading
from typing import Any
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest

from chronicler.core.database_manager import DatabaseManager
from chronicler.core.file_staging import sanitize_stage_name
from chronicler.core.models import Chronicle, Task, TaskType, TranscriptLine
from chronicler.core.processing.handlers import CleanHandler, ImportHandler
from chronicler.core.processing.importers import DefaultImporter, RegexImporter
from chronicler.core.sqlite import SQLiteChronicleRepository, SQLiteTranscriptRepository
from tests.chronicler.core.processing.handlers.helpers import read_chronicle
from tests.projects import register_chronicle


async def _noop_progress(_progress: int) -> None:
    pass


@pytest.mark.asyncio
async def test_handle_import_rejects_file_path_outside_imports_dir(tmp_path):
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        handlers = ImportHandler(db_manager)

        outside_file = tmp_path / "secrets.txt"
        outside_file.write_text("top secret")

        task = Task(
            type=TaskType.IMPORT,
            chronicle_id=uuid4(),
            data=json.dumps({"file_path": str(outside_file)}),
        )

        with pytest.raises(ValueError, match="imports directory"):
            await handlers.handle_import(task, _noop_progress)
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_handle_import_rejects_traversal_relative_to_imports_dir(tmp_path):
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        handlers = ImportHandler(db_manager)
        imports_dir = db_manager.get_imports_path()

        escaping_path = imports_dir / ".." / ".." / "secrets.txt"

        task = Task(
            type=TaskType.IMPORT,
            chronicle_id=uuid4(),
            data=json.dumps({"file_path": str(escaping_path)}),
        )

        with pytest.raises(ValueError, match="imports directory"):
            await handlers.handle_import(task, _noop_progress)
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_handle_import_accepts_file_path_inside_imports_dir(tmp_path):
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        handlers = ImportHandler(db_manager)
        imports_dir = db_manager.get_imports_path()

        good_file = imports_dir / "transcript.txt"
        good_file.write_text("Alice: Hello\nBob: Hi\n")

        chronicle_id = uuid4()
        await register_chronicle(db_manager, chronicle_id)
        task = Task(
            type=TaskType.IMPORT,
            chronicle_id=chronicle_id,
            data=json.dumps({"file_path": str(good_file)}),
        )

        await handlers.handle_import(task, _noop_progress)

        session = await db_manager.get_project_session(str(chronicle_id))
        async with session:
            repo = SQLiteTranscriptRepository(session)
            lines = await repo.get_lines()
            assert len(lines) == 2
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_handle_import_with_timestamp_group_uses_real_seconds(tmp_path):
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        handlers = ImportHandler(db_manager)
        imports_dir = db_manager.get_imports_path()

        transcript_file = imports_dir / "transcript.txt"
        transcript_file.write_text("[00:00:05] Alice: Hello\n[00:01:00] Bob: Hi Alice\n")

        chronicle_id = uuid4()
        await register_chronicle(db_manager, chronicle_id)
        task = Task(
            type=TaskType.IMPORT,
            chronicle_id=chronicle_id,
            data=json.dumps(
                {
                    "file_path": str(transcript_file),
                    "regex": r"^\[(\d\d:\d\d:\d\d)\] ([A-Za-z]+):\s*(.*)$",
                    "speaker_group": 2,
                    "text_group": 3,
                    "timestamp_group": 1,
                }
            ),
        )

        await handlers.handle_import(task, _noop_progress)

        session = await db_manager.get_project_session(str(chronicle_id))
        async with session:
            repo = SQLiteTranscriptRepository(session)
            lines = await repo.get_lines()

        assert [line.start_time for line in lines] == [5.0, 60.0]
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_handle_import_rolls_back_on_failure(tmp_path):
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        handlers = ImportHandler(db_manager)
        imports_dir = db_manager.get_imports_path()

        transcript_file = imports_dir / "transcript.txt"
        transcript_file.write_text("Alice: Original line\n")

        chronicle_id = uuid4()
        await register_chronicle(db_manager, chronicle_id)
        task = Task(
            type=TaskType.IMPORT,
            chronicle_id=chronicle_id,
            data=json.dumps({"file_path": str(transcript_file)}),
        )
        await handlers.handle_import(task, _noop_progress)

        transcript_file.write_text("Carol: Replacement line\n")
        second_task = Task(
            type=TaskType.IMPORT,
            chronicle_id=chronicle_id,
            data=json.dumps({"file_path": str(transcript_file)}),
        )

        with patch.object(
            SQLiteTranscriptRepository, "add_lines", AsyncMock(side_effect=Exception("boom"))
        ):
            with pytest.raises(Exception, match="boom"):
                await handlers.handle_import(second_task, _noop_progress)

        session = await db_manager.get_project_session(str(chronicle_id))
        async with session:
            repo = SQLiteTranscriptRepository(session)
            lines = await repo.get_lines()
            assert len(lines) == 1
            assert lines[0].text == "Original line"
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_handle_import_tags_chronicle_and_backfills_speaker_count(tmp_path):
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        archive_session = db_manager.get_archive_session()
        async with archive_session:
            chronicle_repo = SQLiteChronicleRepository(archive_session)
            chronicle = await chronicle_repo.create(Chronicle(title="Test Chronicle"))
            assert chronicle.speakers_count == 0

            handlers = ImportHandler(db_manager)
            imports_dir = db_manager.get_imports_path()
            transcript_file = imports_dir / "transcript.txt"
            transcript_file.write_text("Alice: Hello\nBob: Hi\nAlice: How are you?\n")

            task = Task(
                type=TaskType.IMPORT,
                chronicle_id=chronicle.id,
                data=json.dumps({"file_path": str(transcript_file)}),
            )
            await handlers.handle_import(task, _noop_progress)

            updated = await read_chronicle(db_manager, chronicle.id)
            assert updated.speakers_count == 2
            assert [t.name for t in updated.tags] == ["Transcript"]
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_handle_import_append_mode_keeps_existing_lines_and_orders_after(tmp_path):
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        handlers = ImportHandler(db_manager)
        imports_dir = db_manager.get_imports_path()
        chronicle_id = uuid4()
        await register_chronicle(db_manager, chronicle_id)

        first_file = imports_dir / "part1.txt"
        first_file.write_text("Alice: Hello\nBob: Hi\n")
        first_task = Task(
            type=TaskType.IMPORT,
            chronicle_id=chronicle_id,
            data=json.dumps({"file_path": str(first_file)}),
        )
        await handlers.handle_import(first_task, _noop_progress)

        second_file = imports_dir / "part2.txt"
        second_file.write_text("Carol: Later on\n")
        second_task = Task(
            type=TaskType.IMPORT,
            chronicle_id=chronicle_id,
            data=json.dumps({"file_path": str(second_file), "append": True}),
        )
        await handlers.handle_import(second_task, _noop_progress)

        session = await db_manager.get_project_session(str(chronicle_id))
        async with session:
            repo = SQLiteTranscriptRepository(session)
            lines = await repo.get_lines()

        assert [line.speaker_name for line in lines] == ["Alice", "Bob", "Carol"]
        assert [line.text for line in lines] == ["Hello", "Hi", "Later on"]
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_handle_import_without_append_still_overwrites(tmp_path):
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        handlers = ImportHandler(db_manager)
        imports_dir = db_manager.get_imports_path()
        chronicle_id = uuid4()
        await register_chronicle(db_manager, chronicle_id)

        first_file = imports_dir / "part1.txt"
        first_file.write_text("Alice: Original\n")
        first_task = Task(
            type=TaskType.IMPORT,
            chronicle_id=chronicle_id,
            data=json.dumps({"file_path": str(first_file)}),
        )
        await handlers.handle_import(first_task, _noop_progress)

        second_file = imports_dir / "part2.txt"
        second_file.write_text("Bob: Replacement\n")
        second_task = Task(
            type=TaskType.IMPORT,
            chronicle_id=chronicle_id,
            data=json.dumps({"file_path": str(second_file)}),
        )
        await handlers.handle_import(second_task, _noop_progress)

        session = await db_manager.get_project_session(str(chronicle_id))
        async with session:
            repo = SQLiteTranscriptRepository(session)
            lines = await repo.get_lines()

        assert [line.text for line in lines] == ["Replacement"]
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_handle_import_logs_parse_count_and_finish(tmp_path, caplog):
    """
    Regression test: previously the only log line was "Importing transcript from..." at the
    very start - nothing logged how many lines were parsed or that the import actually
    finished.
    """
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        handlers = ImportHandler(db_manager)
        imports_dir = db_manager.get_imports_path()
        transcript_file = imports_dir / "transcript.txt"
        transcript_file.write_text("Alice: Hello\nBob: Hi\n")

        chronicle_id = uuid4()
        await register_chronicle(db_manager, chronicle_id)
        task = Task(
            type=TaskType.IMPORT,
            chronicle_id=chronicle_id,
            data=json.dumps({"file_path": str(transcript_file)}),
        )

        with caplog.at_level("INFO", logger="chronicler.core.processing.handlers"):
            await handlers.handle_import(task, _noop_progress)

        assert "Parsed 2 lines" in caplog.text
        assert "Transcript import finished" in caplog.text
        assert "2 lines" in caplog.text
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_handle_import_append_hands_the_offset_to_the_importer(tmp_path):
    """
    Where an appended file starts on the chronicle's timeline is known before a single line
    is parsed - so it's a parse-time input, not a shift applied to every line after the
    fact.
    """
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        handlers = ImportHandler(db_manager)
        imports_dir = db_manager.get_imports_path()
        chronicle_id = uuid4()
        await register_chronicle(db_manager, chronicle_id)

        first_file = imports_dir / "part1.txt"
        first_file.write_text("Alice: Hello\nBob: Hi\n")
        await handlers.handle_import(
            Task(
                type=TaskType.IMPORT,
                chronicle_id=chronicle_id,
                data=json.dumps({"file_path": str(first_file)}),
            ),
            _noop_progress,
        )

        second_file = imports_dir / "part2.txt"
        second_file.write_text("Carol: Later on\n")
        second_task = Task(
            type=TaskType.IMPORT,
            chronicle_id=chronicle_id,
            data=json.dumps({"file_path": str(second_file), "append": True}),
        )

        seen: dict[str, float] = {}
        real_parse = RegexImporter.parse

        def _spy(self: Any, content: Any, start_offset: float = 0.0) -> Any:
            seen["start_offset"] = start_offset
            return real_parse(self, content, start_offset=start_offset)

        with patch.object(RegexImporter, "parse", _spy):
            await handlers.handle_import(second_task, _noop_progress)

        assert seen["start_offset"] == 2.0

        session = await db_manager.get_project_session(str(chronicle_id))
        async with session:
            repo = SQLiteTranscriptRepository(session)
            lines = await repo.get_lines()

        assert [line.start_time for line in lines] == [0.0, 1.0, 2.0]
        assert [line.end_time for line in lines] == [1.0, 2.0, 3.0]
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_handle_import_without_append_parses_from_zero(tmp_path):
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        handlers = ImportHandler(db_manager)
        imports_dir = db_manager.get_imports_path()
        chronicle_id = uuid4()
        await register_chronicle(db_manager, chronicle_id)

        first_file = imports_dir / "part1.txt"
        first_file.write_text("Alice: Hello\nBob: Hi\n")
        await handlers.handle_import(
            Task(
                type=TaskType.IMPORT,
                chronicle_id=chronicle_id,
                data=json.dumps({"file_path": str(first_file)}),
            ),
            _noop_progress,
        )

        second_file = imports_dir / "part2.txt"
        second_file.write_text("Carol: Replacement\n")
        await handlers.handle_import(
            Task(
                type=TaskType.IMPORT,
                chronicle_id=chronicle_id,
                data=json.dumps({"file_path": str(second_file)}),
            ),
            _noop_progress,
        )

        session = await db_manager.get_project_session(str(chronicle_id))
        async with session:
            repo = SQLiteTranscriptRepository(session)
            lines = await repo.get_lines()

        assert [(line.start_time, line.end_time) for line in lines] == [(0.0, 1.0)]
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_a_slow_pattern_does_not_stall_the_event_loop_during_an_import(tmp_path, monkeypatch):
    """
    Ticket 035: the handler parses on a worker thread and `regex` releases the GIL while it
    matches, so the window and other server clients keep running until the pattern times
    out. Drives `handle_import` itself, so losing its `to_thread` fails this.
    """
    import asyncio
    import time

    from chronicler.core.processing import regex_guard
    from chronicler.core.processing.regex_guard import PatternTimeoutError

    monkeypatch.setattr(regex_guard, "MATCH_TIMEOUT_SECONDS", 5.0)
    monkeypatch.setattr(regex_guard, "TOTAL_TIMEOUT_SECONDS", 0.5)
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        handlers = ImportHandler(db_manager)
        transcript_file = db_manager.get_imports_path() / "transcript.txt"
        transcript_file.write_text("\n".join(["a" * 5000 + "!"] * 50))
        chronicle_id = uuid4()
        await register_chronicle(db_manager, chronicle_id)
        # Opened here, so its migrations are not part of what is measured.
        async with await db_manager.get_project_session(chronicle_id):
            pass
        task = Task(
            type=TaskType.IMPORT,
            chronicle_id=chronicle_id,
            data=json.dumps({"file_path": str(transcript_file), "regex": r"(\w+\s?)*$"}),
        )

        longest_stall = 0.0

        async def ticker():
            nonlocal longest_stall
            last = time.monotonic()
            while True:
                await asyncio.sleep(0.01)
                now = time.monotonic()
                longest_stall = max(longest_stall, now - last)
                last = now

        ticking = asyncio.create_task(ticker())
        try:
            with pytest.raises(PatternTimeoutError):
                await handlers.handle_import(task, _noop_progress)
        finally:
            ticking.cancel()

        assert longest_stall < 0.3
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_handle_import_parses_without_holding_the_database(tmp_path):
    """
    A slow parse holds no lock, so the chronicle can still be written to meanwhile, and an
    appended file lands after whatever was added while it parsed.
    """
    # A short busy timeout: the write fails fast if the import still holds a lock.
    db_manager = DatabaseManager(tmp_path, busy_timeout=0.2)
    await db_manager.init_archive()
    try:
        handlers = ImportHandler(db_manager)
        imports_dir = db_manager.get_imports_path()
        chronicle_id = uuid4()
        await register_chronicle(db_manager, chronicle_id)
        first_file = imports_dir / "part1.txt"
        first_file.write_text("Alice: Hello\nBob: Hi\n")
        await handlers.handle_import(
            Task(
                type=TaskType.IMPORT,
                chronicle_id=chronicle_id,
                data=json.dumps({"file_path": str(first_file)}),
            ),
            _noop_progress,
        )

        second_file = imports_dir / "part2.txt"
        second_file.write_text("Carol: Later on\n")
        started, release = threading.Event(), threading.Event()
        real_parse = DefaultImporter.parse

        def slow_parse(self: Any, content: Any, start_offset: float = 0.0) -> Any:
            started.set()
            release.wait(5)
            return real_parse(self, content, start_offset=start_offset)

        with patch.object(DefaultImporter, "parse", slow_parse):
            importing = asyncio.create_task(
                handlers.handle_import(
                    Task(
                        type=TaskType.IMPORT,
                        chronicle_id=chronicle_id,
                        data=json.dumps({"file_path": str(second_file), "append": True}),
                    ),
                    _noop_progress,
                )
            )
            await asyncio.to_thread(started.wait, 5)
            async with db_manager.transaction(chronicle_id, must_exist=False) as session:
                await SQLiteTranscriptRepository(session).add_lines(
                    [TranscriptLine(text="Added meanwhile", start_time=2.0, end_time=10.0)]
                )
            release.set()
            await importing

        async with await db_manager.get_project_session(str(chronicle_id)) as session:
            lines = await SQLiteTranscriptRepository(session).get_lines()
        carol = next(line for line in lines if line.speaker_name == "Carol")
        assert carol.start_time == 10.0
    finally:
        await db_manager.close_all()


async def _append_task(db_manager: DatabaseManager) -> Task:
    """An append import of two lines, onto a chronicle that has one line."""
    chronicle_id = uuid4()
    async with db_manager.get_archive_session() as session:
        await SQLiteChronicleRepository(session).create(Chronicle(id=chronicle_id, title="Session"))
    async with db_manager.transaction(chronicle_id) as session:
        repo = SQLiteTranscriptRepository(session)
        speaker = await repo.get_or_create_speaker("Alice")
        await repo.add_lines(
            [
                TranscriptLine(
                    speaker_id=speaker.id,
                    speaker_name="Alice",
                    text="old",
                    start_time=0.0,
                    end_time=1.0,
                )
            ]
        )
    file = db_manager.get_imports_path() / "more.txt"
    file.write_text("Alice: hello\nBob: there\n")
    return Task(
        type=TaskType.IMPORT,
        chronicle_id=chronicle_id,
        data=json.dumps({"file_path": str(file), "append": True}),
    )


async def _texts(db_manager: DatabaseManager, task: Task) -> list[str]:
    async with await db_manager.get_project_session(str(task.chronicle_id)) as session:
        return [line.text for line in await SQLiteTranscriptRepository(session).get_lines()]


@pytest.mark.asyncio
async def test_retrying_an_append_that_failed_after_saving_adds_its_lines_once(tmp_path):
    """Ticket 087: the lines are committed before the archive row is updated."""
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        task = await _append_task(db_manager)
        handlers = ImportHandler(db_manager)
        with (
            patch.object(ImportHandler, "reconcile", side_effect=RuntimeError("locked")),
            pytest.raises(RuntimeError, match="locked"),
        ):
            await handlers.handle_import(task, _noop_progress)

        await handlers.handle_import(task, _noop_progress)

        assert await _texts(db_manager, task) == ["old", "hello", "there"]
        chronicle = await read_chronicle(db_manager, task.chronicle_id)
        assert chronicle.speakers_count == 2, "the retry still finishes the step that failed"
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_a_retried_append_is_recognised_after_one_of_its_lines_was_deleted(tmp_path):
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        task = await _append_task(db_manager)
        handlers = ImportHandler(db_manager)
        await handlers.handle_import(task, _noop_progress)
        async with db_manager.transaction(task.chronicle_id) as session:
            repo = SQLiteTranscriptRepository(session)
            [hello] = [line for line in await repo.get_lines() if line.text == "hello"]
            await repo.delete_line(hello.id)

        await handlers.handle_import(task, _noop_progress)

        assert await _texts(db_manager, task) == ["old", "there"]
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_a_retried_append_is_recognised_after_a_clean_merged_all_its_lines(tmp_path):
    """The clean folds them into the line before, so none of them is left to find."""
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        task = await _append_task(db_manager)
        file = db_manager.get_imports_path() / "more.txt"
        file.write_text("Alice: hello\nAlice: again\n")
        handlers = ImportHandler(db_manager)
        with (
            patch.object(ImportHandler, "reconcile", side_effect=RuntimeError("locked")),
            pytest.raises(RuntimeError, match="locked"),
        ):
            await handlers.handle_import(task, _noop_progress)
        await CleanHandler(db_manager).handle_clean(
            Task(type=TaskType.CLEAN, chronicle_id=task.chronicle_id), _noop_progress
        )
        assert await _texts(db_manager, task) == ["old hello again"]

        await handlers.handle_import(task, _noop_progress)

        assert await _texts(db_manager, task) == ["old hello again"]
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_running_a_finished_append_again_adds_its_lines_again(tmp_path):
    """*Run again* on a DONE task asks for a second result, not for a repeat to be skipped."""
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        task = await _append_task(db_manager)
        handlers = ImportHandler(db_manager)
        await handlers.handle_import(task, _noop_progress)

        task.data = json.dumps({**json.loads(task.data or "{}"), "run": 1})
        await handlers.handle_import(task, _noop_progress)

        assert await _texts(db_manager, task) == ["old", "hello", "there", "hello", "there"]
    finally:
        await db_manager.close_all()


async def _staged_task(db_manager: DatabaseManager, text: str = "Alice: hello\n", **data) -> Task:
    """An import of a file staged the way the app does it, into an empty chronicle."""
    chronicle_id = uuid4()
    await register_chronicle(db_manager, chronicle_id)
    staged = db_manager.get_imports_path() / sanitize_stage_name("notes.txt")
    staged.write_text(text)
    return Task(
        type=TaskType.IMPORT,
        chronicle_id=chronicle_id,
        data=json.dumps({"file_path": str(staged), **data}),
    )


@pytest.mark.asyncio
async def test_a_finished_import_deletes_its_staged_file(tmp_path):
    """Ticket 090: every imported transcript stayed in imports/ for good."""
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        task = await _staged_task(db_manager)

        await ImportHandler(db_manager).handle_import(task, _noop_progress)

        assert await _texts(db_manager, task) == ["hello"]
        assert list(db_manager.get_imports_path().iterdir()) == []
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_a_file_chronicler_did_not_stage_is_not_deleted(tmp_path):
    """Someone put it there by hand, so it may be their only copy."""
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        task = await _staged_task(db_manager)
        own = db_manager.get_imports_path() / "my notes.txt"
        own.write_text("Alice: hello\n")
        task.data = json.dumps({"file_path": str(own)})

        await ImportHandler(db_manager).handle_import(task, _noop_progress)

        assert own.exists()
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_a_failed_import_keeps_its_file_so_it_can_be_retried(tmp_path):
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        task = await _staged_task(db_manager)
        handlers = ImportHandler(db_manager)
        with (
            patch.object(ImportHandler, "attach_speakers", side_effect=RuntimeError("locked")),
            pytest.raises(RuntimeError, match="locked"),
        ):
            await handlers.handle_import(task, _noop_progress)

        await handlers.handle_import(task, _noop_progress)

        assert await _texts(db_manager, task) == ["hello"]
    finally:
        await db_manager.close_all()


@pytest.mark.asyncio
@pytest.mark.parametrize("append", [True, False])
async def test_an_import_cut_off_after_its_file_was_deleted_finishes(tmp_path, append):
    """A crash before the DONE write runs the task again, with nothing left to read."""
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    try:
        task = await _staged_task(db_manager, append=append)
        handlers = ImportHandler(db_manager)
        await handlers.handle_import(task, _noop_progress)

        await handlers.handle_import(task, _noop_progress)

        assert await _texts(db_manager, task) == ["hello"]
    finally:
        await db_manager.close_all()

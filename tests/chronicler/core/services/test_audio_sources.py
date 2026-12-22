import asyncio
import sqlite3
from contextlib import asynccontextmanager
from unittest.mock import patch

import pytest
import pytest_asyncio
from sqlalchemy.exc import OperationalError

from chronicler.core.database_manager import DatabaseManager
from chronicler.core.models import Chronicle, SourceState, TranscriptLine
from chronicler.core.sqlite import (
    SQLiteAudioSourceRepository,
    SQLiteChronicleRepository,
    SQLiteKnownSpeakerRepository,
    SQLiteTranscriptRepository,
)
from tests.services import build_services


async def _service(tmp_path, **options):
    db_manager = DatabaseManager(tmp_path, **options)
    await db_manager.init_archive()
    session = db_manager.get_archive_session()
    repo = SQLiteChronicleRepository(session)
    chronicle = await repo.create(Chronicle(title="Session"))
    await session.commit()
    return db_manager, session, build_services(db_manager, repo), chronicle


def _add_track(db_manager, chronicle_id, name, content=b"audio"):
    path = db_manager.ensure_sources_path_for(str(chronicle_id)) / name
    path.write_bytes(content)
    return path


@pytest.mark.asyncio
async def test_listing_registers_files_found_on_disk(tmp_path):
    db_manager, session, service, chronicle = await _service(tmp_path)
    try:
        _add_track(db_manager, chronicle.id, "gm.wav")
        _add_track(db_manager, chronicle.id, "player.wav")

        sources = await service.sources.list_audio_sources(chronicle.id)

        assert [s.filename for s in sources] == ["gm.wav", "player.wav"]
        assert all(s.transcription_state == SourceState.PENDING for s in sources)
        assert all(s.content_hash for s in sources)
        assert all(s.missing is False for s in sources)
    finally:
        await session.close()
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_files_that_are_not_audio_are_not_listed(tmp_path):
    db_manager, session, service, chronicle = await _service(tmp_path)
    try:
        names = ["gm.wav", "Player.OPUS", "call.MP4", "desktop.ini", ".DS_Store", ".hidden.wav"]
        for name in [*names, "notes"]:
            _add_track(db_manager, chronicle.id, name)

        sources = await service.sources.list_audio_sources(chronicle.id)

        assert [s.filename for s in sources] == ["Player.OPUS", "call.MP4", "gm.wav"]
    finally:
        await session.close()
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_rows_registered_before_the_audio_rule_are_tidied(tmp_path):
    """
    Listing used to register every file. A stray row would otherwise linger as a missing
    track; one that was transcribed stays, since its lines name it.
    """
    db_manager, session, service, chronicle = await _service(tmp_path)
    try:
        for name in ["gm.wav", "desktop.ini", "call.3gp"]:
            _add_track(db_manager, chronicle.id, name)
        async with db_manager.transaction(chronicle.id) as project:
            repo = SQLiteAudioSourceRepository(project)
            for name in ["desktop.ini", "call.3gp"]:
                await repo.register(name, content_hash="h", size_bytes=5)
            await repo.mark_transcribed("call.3gp", "h", "en", "base")

        sources = await service.sources.list_audio_sources(chronicle.id)

        assert [(s.filename, s.missing) for s in sources] == [
            ("call.3gp", False),
            ("gm.wav", False),
        ]
        assert [s.filename for s in await service.sources.list_audio_sources(chronicle.id)] == [
            "call.3gp",
            "gm.wav",
        ]
    finally:
        await session.close()
        await db_manager.close_all()


@asynccontextmanager
async def _another_connection_writing(db_manager, chronicle_id, lock="IMMEDIATE"):
    """
    A write that has not committed, from outside this DatabaseManager's own write lock. An
    EXCLUSIVE lock keeps readers out too, as SQLite does once a write outgrows its cache.
    """
    path = db_manager.workspace_path / "chronicles" / str(chronicle_id) / "project.db"
    connection = sqlite3.connect(path, isolation_level=None)
    try:
        connection.execute(f"BEGIN {lock}")
        yield
    finally:
        connection.close()


class TestWhileTheDatabaseIsBusy:
    """Ticket 096: one new file that could not be registered hid every track."""

    @pytest_asyncio.fixture
    async def workspace(self, tmp_path):
        db_manager, session, service, chronicle = await _service(tmp_path, busy_timeout=0.1)
        _add_track(db_manager, chronicle.id, "gm.wav")
        await service.sources.list_audio_sources(chronicle.id)
        await service.sources.assign_speaker(chronicle.id, "gm.wav", "GM")
        yield db_manager, service.sources, chronicle.id
        await session.close()
        await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_a_new_track_is_listed_as_not_registered_yet(self, workspace):
        db_manager, sources, chronicle_id = workspace
        added = _add_track(db_manager, chronicle_id, "a new one.wav")

        async with _another_connection_writing(db_manager, chronicle_id):
            new, known = await sources.list_audio_sources(chronicle_id)

        assert (new.filename, new.registered, new.missing) == ("a new one.wav", False, False)
        assert new.path == str(added)
        assert (known.filename, known.registered, known.speaker_name) == ("gm.wav", True, "GM")

    @pytest.mark.asyncio
    async def test_the_next_listing_registers_it(self, workspace):
        db_manager, sources, chronicle_id = workspace
        _add_track(db_manager, chronicle_id, "player.wav")
        async with _another_connection_writing(db_manager, chronicle_id):
            await sources.list_audio_sources(chronicle_id)

        first = await sources.list_audio_sources(chronicle_id)
        second = await sources.list_audio_sources(chronicle_id)

        assert [s.registered for s in first] == [True, True]
        assert [s.id for s in first] == [s.id for s in second]

    @pytest.mark.asyncio
    async def test_a_replaced_file_already_shows_its_new_content(self, workspace):
        """Otherwise a transcription of the old file would still read as done."""
        db_manager, sources, chronicle_id = workspace
        (before,) = await sources.list_audio_sources(chronicle_id)
        async with db_manager.transaction(chronicle_id) as project:
            await SQLiteAudioSourceRepository(project).mark_transcribed(
                "gm.wav", before.content_hash, "en", "base"
            )
        _add_track(db_manager, chronicle_id, "gm.wav", b"another recording")

        async with _another_connection_writing(db_manager, chronicle_id):
            (track,) = await sources.list_audio_sources(chronicle_id)

        assert track.id == before.id
        assert track.speaker_name == "GM"
        assert not track.is_transcribed

    @pytest.mark.asyncio
    async def test_a_row_that_should_go_is_not_shown(self, workspace):
        db_manager, sources, chronicle_id = workspace
        async with db_manager.transaction(chronicle_id) as project:
            await SQLiteAudioSourceRepository(project).register("desktop.ini", "h", 5)

        async with _another_connection_writing(db_manager, chronicle_id):
            listed = await sources.list_audio_sources(chronicle_id)

        assert [s.filename for s in listed] == ["gm.wav"]

    @pytest.mark.asyncio
    async def test_tracks_are_listed_when_the_rows_cannot_be_read(self, workspace):
        """Whether they are registered is not known then, so they do not claim either."""
        db_manager, sources, chronicle_id = workspace
        added = _add_track(db_manager, chronicle_id, "a new one.wav")

        async with _another_connection_writing(db_manager, chronicle_id, lock="EXCLUSIVE"):
            busy = await sources.list_audio_sources(chronicle_id)
        after = await sources.list_audio_sources(chronicle_id)

        assert [(s.filename, s.registered) for s in busy] == [
            ("a new one.wav", None),
            ("gm.wav", None),
        ]
        assert busy[0].path == str(added)
        assert not any(s.missing for s in busy)
        assert [(s.registered, s.speaker_name) for s in after] == [(True, None), (True, "GM")]

    @pytest.mark.asyncio
    async def test_a_failed_read_that_is_not_a_lock_is_raised(self, workspace):
        _, sources, chronicle_id = workspace
        failure = OperationalError("SELECT", {}, Exception("disk I/O error"))

        with (
            patch.object(SQLiteAudioSourceRepository, "list_sources", side_effect=failure),
            pytest.raises(OperationalError, match="disk I/O error"),
        ):
            await sources.list_audio_sources(chronicle_id)

    @pytest.mark.asyncio
    async def test_any_other_failure_is_still_raised(self, workspace):
        db_manager, sources, chronicle_id = workspace
        _add_track(db_manager, chronicle_id, "player.wav")
        failure = OperationalError("INSERT", {}, Exception("disk I/O error"))

        with (
            patch.object(SQLiteAudioSourceRepository, "register", side_effect=failure),
            pytest.raises(OperationalError, match="disk I/O error"),
        ):
            await sources.list_audio_sources(chronicle_id)


@pytest.mark.asyncio
async def test_listing_unchanged_tracks_does_not_wait_for_a_running_write(tmp_path):
    """Nothing has to be registered, so it only reads and needs no write lock."""
    db_manager, session, service, chronicle = await _service(tmp_path)
    try:
        _add_track(db_manager, chronicle.id, "gm.wav")
        await service.sources.list_audio_sources(chronicle.id)

        async with db_manager.transaction(chronicle.id):
            listed = await asyncio.wait_for(
                service.sources.list_audio_sources(chronicle.id), timeout=2
            )

        assert [s.filename for s in listed] == ["gm.wav"]
    finally:
        await session.close()
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_a_track_that_is_not_registered_yet_can_be_given_a_speaker(tmp_path):
    db_manager, session, service, chronicle = await _service(tmp_path)
    try:
        _add_track(db_manager, chronicle.id, "gm.wav")

        assigned = await service.sources.assign_speaker(chronicle.id, "gm.wav", "GM")
        (listed,) = await service.sources.list_audio_sources(chronicle.id)

        assert (assigned.id, assigned.speaker_name) == (listed.id, "GM")
        with pytest.raises(KeyError):
            await service.sources.assign_speaker(chronicle.id, "../elsewhere.wav", "GM")
    finally:
        await session.close()
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_listing_is_idempotent(tmp_path):
    db_manager, session, service, chronicle = await _service(tmp_path)
    try:
        _add_track(db_manager, chronicle.id, "gm.wav")

        first = await service.sources.list_audio_sources(chronicle.id)
        second = await service.sources.list_audio_sources(chronicle.id)

        assert [s.id for s in first] == [s.id for s in second]
    finally:
        await session.close()
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_state_survives_a_relisting(tmp_path):
    db_manager, session, service, chronicle = await _service(tmp_path)
    try:
        _add_track(db_manager, chronicle.id, "gm.wav")
        await service.sources.list_audio_sources(chronicle.id)
        await service.sources.assign_speaker(chronicle.id, "gm.wav", "GM")

        sources = await service.sources.list_audio_sources(chronicle.id)

        assert sources[0].speaker_name == "GM"
    finally:
        await session.close()
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_a_deleted_file_is_reported_as_missing_not_dropped(tmp_path):
    db_manager, session, service, chronicle = await _service(tmp_path)
    try:
        path = _add_track(db_manager, chronicle.id, "gm.wav")
        await service.sources.list_audio_sources(chronicle.id)
        await service.sources.assign_speaker(chronicle.id, "gm.wav", "GM")
        path.unlink()

        sources = await service.sources.list_audio_sources(chronicle.id)

        assert len(sources) == 1
        assert sources[0].missing is True
        assert sources[0].speaker_name == "GM"
    finally:
        await session.close()
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_normalized_outputs_are_not_listed_as_sources(tmp_path):
    db_manager, session, service, chronicle = await _service(tmp_path)
    try:
        _add_track(db_manager, chronicle.id, "gm.wav")
        _add_track(db_manager, chronicle.id, "gm.normalized.wav")

        sources = await service.sources.list_audio_sources(chronicle.id)

        assert [s.filename for s in sources] == ["gm.wav"]
    finally:
        await session.close()
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_assign_speaker_creates_the_speaker_row(tmp_path):
    db_manager, session, service, chronicle = await _service(tmp_path)
    try:
        _add_track(db_manager, chronicle.id, "gm.wav")
        await service.sources.list_audio_sources(chronicle.id)

        await service.sources.assign_speaker(chronicle.id, "gm.wav", "GM")

        project = await db_manager.get_project_session(str(chronicle.id))
        async with project:
            names = [s.name for s in await SQLiteTranscriptRepository(project).get_speakers()]
        assert names == ["GM"]
    finally:
        await session.close()
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_assigning_the_same_name_reuses_the_speaker(tmp_path):
    db_manager, session, service, chronicle = await _service(tmp_path)
    try:
        _add_track(db_manager, chronicle.id, "a.wav")
        _add_track(db_manager, chronicle.id, "b.wav")
        await service.sources.list_audio_sources(chronicle.id)

        await service.sources.assign_speaker(chronicle.id, "a.wav", "GM")
        await service.sources.assign_speaker(chronicle.id, "b.wav", "GM")

        sources = await service.sources.list_audio_sources(chronicle.id)
        assert sources[0].speaker_id == sources[1].speaker_id
    finally:
        await session.close()
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_listing_an_empty_chronicle(tmp_path):
    db_manager, session, service, chronicle = await _service(tmp_path)
    try:
        assert await service.sources.list_audio_sources(chronicle.id) == []
    finally:
        await session.close()
        await db_manager.close_all()


async def _registry_names(db_manager):
    """The registry as another connection sees it, so an uncommitted write does not count."""
    async with db_manager.get_archive_session() as other:
        return await SQLiteKnownSpeakerRepository(other).list_names()


async def _service_with_registry(tmp_path):
    db_manager = DatabaseManager(tmp_path)
    await db_manager.init_archive()
    session = db_manager.get_archive_session()
    repo = SQLiteChronicleRepository(session)
    registry = SQLiteKnownSpeakerRepository(session)
    chronicle = await repo.create(Chronicle(title="Session"))
    await session.commit()
    return db_manager, session, build_services(db_manager, repo, registry), chronicle


@pytest.mark.asyncio
async def test_assigning_a_speaker_records_it_workspace_wide(tmp_path):
    db_manager, session, service, chronicle = await _service_with_registry(tmp_path)
    try:
        _add_track(db_manager, chronicle.id, "gm.wav")
        await service.sources.list_audio_sources(chronicle.id)

        await service.sources.assign_speaker(chronicle.id, "gm.wav", "Alice")

        assert await _registry_names(db_manager) == ["Alice"]
    finally:
        await session.close()
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_suggestions_include_speakers_from_other_chronicles(tmp_path):
    db_manager, session, service, first = await _service_with_registry(tmp_path)
    try:
        repo = SQLiteChronicleRepository(session)
        second = await repo.create(Chronicle(title="Other session"))
        await session.commit()

        _add_track(db_manager, first.id, "a.wav")
        await service.sources.list_audio_sources(first.id)
        await service.sources.assign_speaker(first.id, "a.wav", "Alice")

        _add_track(db_manager, second.id, "b.wav")
        await service.sources.list_audio_sources(second.id)

        suggestions = await service.transcripts.speaker_suggestions(second.id)

        assert "Alice" in suggestions
    finally:
        await session.close()
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_suggestions_merge_local_and_global_without_duplicates(tmp_path):
    db_manager, session, service, chronicle = await _service_with_registry(tmp_path)
    try:
        _add_track(db_manager, chronicle.id, "gm.wav")
        await service.sources.list_audio_sources(chronicle.id)
        await service.sources.assign_speaker(chronicle.id, "gm.wav", "Alice")

        suggestions = await service.transcripts.speaker_suggestions(chronicle.id)

        assert suggestions.count("Alice") == 1
    finally:
        await session.close()
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_suggestions_are_empty_without_a_registry(tmp_path):
    db_manager, session, service, chronicle = await _service(tmp_path)
    try:
        assert await service.transcripts.list_known_speakers() == []
        assert await service.transcripts.speaker_suggestions(chronicle.id) == []
    finally:
        await session.close()
        await db_manager.close_all()


@pytest.mark.asyncio
async def test_identifying_speakers_backfills_the_workspace_registry(tmp_path):
    """
    The manual "Identify speakers" action is the reconciliation path for chronicles that
    predate the registry, so it has to populate it rather than only counting.
    """
    from chronicler.core.sqlite import SQLiteTranscriptRepository as Transcripts

    db_manager, session, service, chronicle = await _service_with_registry(tmp_path)
    try:
        project = await db_manager.get_project_session(str(chronicle.id))
        async with project:
            repo = Transcripts(project)
            for name in ("Alice", "Bob"):
                speaker = await repo.get_or_create_speaker(name)
                await repo.add_lines(
                    [
                        TranscriptLine(
                            speaker_id=speaker.id,
                            speaker_name=name,
                            text="Hi",
                            start_time=0.0,
                            end_time=1.0,
                        )
                    ]
                )
            await project.commit()

        assert await service.transcripts.list_known_speakers() == []

        count = await service.transcripts.refresh_speaker_count(chronicle.id)

        assert count == 2
        assert await service.transcripts.list_known_speakers() == ["Alice", "Bob"]
    finally:
        await session.close()
        await db_manager.close_all()

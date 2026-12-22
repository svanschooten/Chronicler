"""Tests for linking a project database that lives outside the workspace."""

import sqlite3
from contextlib import closing
from unittest.mock import patch

import pytest

from chronicler.core.database_manager import DatabaseManager
from chronicler.core.models import TranscriptLine
from chronicler.core.schema import LinkRefusedError
from chronicler.core.services.chronicle_service import ChronicleService
from chronicler.core.sqlite import (
    SQLiteChronicleRepository,
    SQLiteKnownSpeakerRepository,
    SQLiteTranscriptRepository,
)
from tests.projects import forget_chronicle, register_chronicle
from tests.services import build_services


async def _workspace(tmp_path):
    db_manager = DatabaseManager(tmp_path / "workspace")
    await db_manager.init_archive()
    session = db_manager.get_archive_session()
    chronicles = SQLiteChronicleRepository(session)
    speakers = SQLiteKnownSpeakerRepository(session)
    built = build_services(db_manager, chronicles, speakers)
    service = ChronicleService(chronicles, db_manager, built.transcripts)
    return db_manager, session, service, built


async def _external_project(db_manager, tmp_path, lines):
    """A project.db somewhere else entirely, with `lines` already in it."""
    directory = tmp_path / "elsewhere" / "campaign-three"
    directory.mkdir(parents=True)
    project_db = directory / "project.db"

    await register_chronicle(db_manager, "staging", project_db)
    session = await db_manager.get_project_session("staging")
    async with session:
        repo = SQLiteTranscriptRepository(session)
        for line in lines:
            speaker = await repo.get_or_create_speaker(line.speaker_name)
            line.speaker_id = speaker.id
        await repo.add_lines(lines)
        await session.commit()
    await forget_chronicle(db_manager, "staging")
    return project_db


def _line(speaker, text, start, end):
    return TranscriptLine(speaker_name=speaker, text=text, start_time=start, end_time=end)


class TestHydration:
    @pytest.mark.asyncio
    async def test_it_counts_the_speakers_it_finds(self, tmp_path):
        db_manager, session, service, _ = await _workspace(tmp_path)
        try:
            project_db = await _external_project(
                db_manager,
                tmp_path,
                [_line("Nyx", "We ride at dawn.", 0.0, 3.0), _line("Vale", "Again?", 3.0, 4.5)],
            )

            chronicle = await service.link_external_chronicle(str(project_db))

            assert chronicle.speakers_count == 2
        finally:
            await session.close()
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_it_reads_the_duration_off_the_last_line(self, tmp_path):
        db_manager, session, service, _ = await _workspace(tmp_path)
        try:
            project_db = await _external_project(
                db_manager, tmp_path, [_line("Nyx", "Hello.", 0.0, 3725.0)]
            )

            chronicle = await service.link_external_chronicle(str(project_db))

            assert chronicle.duration == "1h 2m"
        finally:
            await session.close()
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_a_linked_transcript_is_not_still_marked_imported(self, tmp_path):
        db_manager, session, service, _ = await _workspace(tmp_path)
        try:
            project_db = await _external_project(
                db_manager, tmp_path, [_line("Nyx", "Hello.", 0.0, 1.0)]
            )

            chronicle = await service.link_external_chronicle(str(project_db))

            assert chronicle.status == "Transcribed"
        finally:
            await session.close()
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_it_is_tagged_as_a_transcript(self, tmp_path):
        db_manager, session, service, _ = await _workspace(tmp_path)
        try:
            project_db = await _external_project(
                db_manager, tmp_path, [_line("Nyx", "Hello.", 0.0, 1.0)]
            )

            chronicle = await service.link_external_chronicle(str(project_db))
            reloaded = await service.get_chronicle(chronicle.id)

            assert "Transcript" in [tag.name for tag in reloaded.tags]
        finally:
            await session.close()
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_an_empty_project_claims_nothing(self, tmp_path):
        db_manager, session, service, _ = await _workspace(tmp_path)
        try:
            project_db = await _external_project(db_manager, tmp_path, [])

            chronicle = await service.link_external_chronicle(str(project_db))

            assert chronicle.speakers_count == 0
            assert chronicle.duration is None
            assert chronicle.status == "Imported"
        finally:
            await session.close()
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_the_title_comes_from_the_containing_directory(self, tmp_path):
        db_manager, session, service, _ = await _workspace(tmp_path)
        try:
            project_db = await _external_project(db_manager, tmp_path, [])

            chronicle = await service.link_external_chronicle(str(project_db))

            assert chronicle.title == "campaign-three"
        finally:
            await session.close()
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_a_generic_chronicles_directory_is_not_used_as_the_name(self, tmp_path):
        """ "chronicles" is the container directory, not a name worth showing."""
        db_manager, session, service, _ = await _workspace(tmp_path)
        try:
            directory = tmp_path / "elsewhere" / "chronicles"
            directory.mkdir(parents=True)
            project_db = directory / "session-14.db"
            await register_chronicle(db_manager, "staging2", project_db)
            inner = await db_manager.get_project_session("staging2")
            await inner.close()

            chronicle = await service.link_external_chronicle(str(project_db))

            assert chronicle.title == "session-14"
        finally:
            await session.close()
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_the_project_path_is_remembered(self, tmp_path):
        db_manager, session, service, _ = await _workspace(tmp_path)
        try:
            project_db = await _external_project(db_manager, tmp_path, [])

            chronicle = await service.link_external_chronicle(str(project_db))

            assert chronicle.project_path == str(project_db)
        finally:
            await session.close()
            await db_manager.close_all()


class TestSpeakerRegistry:
    @pytest.mark.asyncio
    async def test_linked_speakers_join_the_workspace_registry(self, tmp_path):
        """
        Read through the linking session. A second connection would not prove the registry
        commits: hydrating commits the shared session later anyway. That the registry
        commits its own write is `test_another_connection_sees_it_at_once` in
        test_known_speaker_repository.py.
        """
        db_manager, session, service, transcripts = await _workspace(tmp_path)
        try:
            project_db = await _external_project(
                db_manager,
                tmp_path,
                [_line("Nyx", "We ride.", 0.0, 1.0), _line("Vale", "Fine.", 1.0, 2.0)],
            )

            await service.link_external_chronicle(str(project_db))

            assert await SQLiteKnownSpeakerRepository(session).list_names() == ["Nyx", "Vale"]
        finally:
            await session.close()
            await db_manager.close_all()


class TestExternalSources:
    @pytest.mark.asyncio
    async def test_audio_beside_an_external_project_is_found(self, tmp_path):
        """
        A linked chronicle's audio lives next to its project.db, not in the workspace -
        looking in the workspace made every linked source read as missing.
        """
        db_manager, session, service, transcripts = await _workspace(tmp_path)
        try:
            project_db = await _external_project(db_manager, tmp_path, [])
            sources = project_db.parent / "sources"
            sources.mkdir()
            (sources / "gm.wav").write_bytes(b"audio")

            chronicle = await service.link_external_chronicle(str(project_db))
            found = await transcripts.sources.list_audio_sources(chronicle.id)

            assert [source.filename for source in found] == ["gm.wav"]
            assert found[0].missing is False
        finally:
            await session.close()
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_a_normal_chronicle_still_uses_the_workspace(self, tmp_path):
        db_manager, session, service, transcripts = await _workspace(tmp_path)
        try:
            chronicle = await service.create_chronicle("In the workspace")
            path = db_manager.ensure_sources_path_for(str(chronicle.id)) / "gm.wav"
            path.write_bytes(b"audio")

            found = await transcripts.sources.list_audio_sources(chronicle.id)

            assert [source.filename for source in found] == ["gm.wav"]
        finally:
            await session.close()
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_a_linked_chronicle_with_no_sources_directory_lists_nothing(self, tmp_path):
        db_manager, session, service, transcripts = await _workspace(tmp_path)
        try:
            project_db = await _external_project(db_manager, tmp_path, [])
            chronicle = await service.link_external_chronicle(str(project_db))

            assert await transcripts.sources.list_audio_sources(chronicle.id) == []
        finally:
            await session.close()
            await db_manager.close_all()


class TestHydrationDuration:
    @pytest.mark.asyncio
    async def test_flagged_synthetic_lines_give_no_duration(self, tmp_path):
        db_manager, session, service, _ = await _workspace(tmp_path)
        try:
            lines = [_line("Nyx", "a", 0.0, 1.0), _line("Vale", "b", 7.0, 8.0)]
            for line in lines:
                line.synthetic_timing = True
            project_db = await _external_project(db_manager, tmp_path, lines)

            chronicle = await service.link_external_chronicle(str(project_db))

            assert chronicle.status == "Transcribed"
            assert chronicle.duration in (None, "")
        finally:
            await session.close()
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_flagged_real_lines_give_a_duration(self, tmp_path):
        db_manager, session, service, _ = await _workspace(tmp_path)
        try:
            lines = [_line("Nyx", "a", 0.0, 61.5), _line("Vale", "b", 61.5, 125.0)]
            for line in lines:
                line.synthetic_timing = False
            project_db = await _external_project(db_manager, tmp_path, lines)

            chronicle = await service.link_external_chronicle(str(project_db))

            assert chronicle.duration
        finally:
            await session.close()
            await db_manager.close_all()


class TestFailedLink:
    async def _refused(self, tmp_path, path) -> tuple[LinkRefusedError, int]:
        db_manager, session, service, _ = await _workspace(tmp_path)
        try:
            with pytest.raises(LinkRefusedError) as refused:
                await service.link_external_chronicle(str(path))
            return refused.value, len(await service.list_chronicles())
        finally:
            await session.close()
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_a_missing_file_leaves_no_chronicle(self, tmp_path):
        error, count = await self._refused(tmp_path, tmp_path / "nope" / "project.db")
        assert (error.reason, count) == ("not_found", 0)
        assert "no such file" in str(error)

    @pytest.mark.asyncio
    async def test_a_file_that_is_not_a_database_leaves_no_chronicle(self, tmp_path):
        bogus = tmp_path / "project.db"
        bogus.write_text("this is not sqlite" * 100)
        error, count = await self._refused(tmp_path, bogus)
        assert (error.reason, count) == ("not_chronicler", 0)

    @pytest.mark.asyncio
    async def test_another_apps_sqlite_file_is_refused_and_left_untouched(self, tmp_path):
        foreign = tmp_path / "other-app" / "project.db"
        foreign.parent.mkdir()
        with closing(sqlite3.connect(foreign)) as connection, connection:
            connection.execute("CREATE TABLE notes (body TEXT)")
        before = foreign.read_bytes()

        error, count = await self._refused(tmp_path, foreign)

        assert (error.reason, count) == ("not_chronicler", 0)
        assert foreign.read_bytes() == before

    @pytest.mark.asyncio
    async def test_an_empty_file_is_refused_and_left_empty(self, tmp_path):
        empty = tmp_path / "notes" / "project.db"
        empty.parent.mkdir()
        empty.touch()

        error, count = await self._refused(tmp_path, empty)

        assert (error.reason, count) == ("not_chronicler", 0)
        assert empty.stat().st_size == 0

    @pytest.mark.asyncio
    async def test_a_database_from_a_newer_chronicler_is_refused(self, tmp_path):
        newer = tmp_path / "future" / "project.db"
        newer.parent.mkdir()
        with closing(sqlite3.connect(newer)) as connection, connection:
            connection.execute("CREATE TABLE alembic_version (version_num VARCHAR(32))")
            connection.execute("INSERT INTO alembic_version VALUES ('ffffffffffff')")

        error, count = await self._refused(tmp_path, newer)

        assert (error.reason, count) == ("newer_version", 0)

    @pytest.mark.asyncio
    async def test_a_failure_while_reading_removes_the_chronicle_again(self, tmp_path):
        db_manager, session, service, _ = await _workspace(tmp_path)
        try:
            project_db = await _external_project(db_manager, tmp_path, [])
            with (
                patch.object(service, "hydrate_from_project", side_effect=OSError("disk gone")),
                pytest.raises(LinkRefusedError) as refused,
            ):
                await service.link_external_chronicle(str(project_db))
            assert (refused.value.reason, refused.value.detail) == ("unreadable", "disk gone")
            assert await service.list_chronicles() == []
        finally:
            await session.close()
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_a_failed_cleanup_does_not_hide_why_the_link_failed(self, tmp_path):
        db_manager, session, service, _ = await _workspace(tmp_path)
        try:
            project_db = await _external_project(db_manager, tmp_path, [])
            with (
                patch.object(service, "hydrate_from_project", side_effect=OSError("disk gone")),
                patch.object(service, "delete_chronicle", side_effect=RuntimeError("also")),
                pytest.raises(LinkRefusedError, match="disk gone"),
            ):
                await service.link_external_chronicle(str(project_db))
        finally:
            await session.close()
            await db_manager.close_all()

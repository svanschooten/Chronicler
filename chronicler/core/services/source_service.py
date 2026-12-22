import asyncio
import logging
from pathlib import Path
from uuid import UUID

from sqlalchemy.exc import OperationalError

from chronicler.core.audio_files import is_audio_track
from chronicler.core.database import is_busy
from chronicler.core.database_manager import DatabaseManager
from chronicler.core.models import AudioSource, SourceState
from chronicler.core.processing.fingerprint import fingerprint_file
from chronicler.core.processing.normalizer import NORMALIZED_SUFFIX
from chronicler.core.rpc import service
from chronicler.core.services.speakers import remember_speaker
from chronicler.core.sqlite import (
    SQLiteAudioSourceRepository,
    SQLiteKnownSpeakerRepository,
    SQLiteTranscriptRepository,
)

logger = logging.getLogger(__name__)

Content = tuple[str, int]
"""A file's fingerprint and its size in bytes: what a row remembers of it."""


def _tracks_among(files: list[Path]) -> list[Path]:
    return [
        path
        for path in files
        if is_audio_track(path.name) and not path.name.endswith(NORMALIZED_SUFFIX)
    ]


def _contents(tracks: list[Path]) -> dict[str, Content]:
    return {path.name: (fingerprint_file(path), path.stat().st_size) for path in tracks}


def _is_stray(row: AudioSource) -> bool:
    """A row for a file that is no audio track and was never transcribed."""
    return not is_audio_track(row.filename) and row.transcription_state != SourceState.DONE


def _unread(name: str, content: Content, directory: Path) -> AudioSource:
    """A track on disk whose row could not be read, so what the row says is not known."""
    content_hash, size_bytes = content
    return AudioSource(
        filename=name,
        content_hash=content_hash,
        size_bytes=size_bytes,
        path=str(directory / name),
        registered=None,
    )


def _as_if_registered(
    known: dict[str, AudioSource], changed: dict[str, Content]
) -> list[AudioSource]:
    """The rows as `SourceService._register` would leave them, for when it could not."""
    rows = dict(known)
    for name, (content_hash, size_bytes) in changed.items():
        row = known.get(name) or AudioSource(filename=name, registered=False)
        update = {"content_hash": content_hash, "size_bytes": size_bytes}
        rows[name] = row.model_copy(update=update)
    return [rows[name] for name in sorted(rows)]


@service(expose=["assign_speaker", "list_audio_sources"])
class SourceService:
    """A chronicle's audio tracks: what is on disk, and which speaker each belongs to."""

    def __init__(
        self,
        db_manager: DatabaseManager,
        known_speakers: SQLiteKnownSpeakerRepository | None = None,
    ):
        self.db_manager = db_manager
        self.known_speakers = known_speakers

    async def sources_dir(self, chronicle_id: UUID) -> Path:
        """Beside a linked project.db, otherwise in the workspace - see docs/audio-sources.md."""
        return self.db_manager.sources_path_for(
            str(chronicle_id), await self.db_manager.project_path_for(chronicle_id)
        )

    async def source_path(self, chronicle_id: UUID, filename: str) -> Path:
        return (await self.sources_dir(chronicle_id)) / filename

    async def chronicle_directory(self, chronicle_id: UUID) -> str:
        """
        Where this chronicle's files live, so a local client can offer to open it. Not
        exposed over RPC: on a thin client the path would be the server's.
        """
        project_path = await self.db_manager.project_path_for(chronicle_id)
        if project_path:
            return str(project_path.parent)
        return str(self.db_manager.workspace_path / "chronicles" / str(chronicle_id))

    async def _source_files(self, chronicle_id: UUID) -> list[Path]:
        directory = await self.sources_dir(chronicle_id)
        if not directory.is_dir():
            return []
        return sorted(path for path in directory.iterdir() if path.is_file())

    async def on_disk(self, chronicle_id: UUID) -> list[Path]:
        """The audio tracks in the chronicle's sources folder, not their normalized copies."""
        return _tracks_among(await self._source_files(chronicle_id))

    async def list_audio_sources(self, chronicle_id: UUID) -> list[AudioSource]:
        """
        This chronicle's tracks, reconciling what is on disk with the recorded state.

        Only audio files are tracks. A row for any other file, registered before that rule,
        is dropped unless it was transcribed: then its lines name it, so it stays, and reads
        as missing only when the file itself is gone.

        Only a difference is written. If the database is too busy for that, or even to be
        read, the list still shows what is on disk, and the next call registers it.
        """
        files = await self._source_files(chronicle_id)
        present = {path.name for path in files}
        tracks = await asyncio.to_thread(_contents, _tracks_among(files))
        try:
            async with await self.db_manager.get_project_session(
                chronicle_id, must_exist=True
            ) as session:
                rows = await SQLiteAudioSourceRepository(session).list_sources()
        except OperationalError as error:
            if not is_busy(error):
                raise
            logger.warning(f"Listing the sources of {chronicle_id} unread: {error.orig}")
            directory = await self.sources_dir(chronicle_id)
            return [_unread(name, content, directory) for name, content in tracks.items()]
        known = {row.filename: row for row in rows}

        changed = {
            name: content
            for name, content in tracks.items()
            if name not in known or content != (known[name].content_hash, known[name].size_bytes)
        }
        stray = [row.filename for row in rows if _is_stray(row)]
        if changed or stray:
            try:
                rows = await self._register(chronicle_id, changed, stray)
            except OperationalError as error:
                if not is_busy(error):
                    raise
                logger.warning(f"Listing the sources of {chronicle_id} unregistered: {error.orig}")
                rows = _as_if_registered(known, changed)

        sources = [row for row in rows if not _is_stray(row)]
        for source in sources:
            source.missing = source.filename not in present
            source.path = str(await self.source_path(chronicle_id, source.filename))
        return sources

    async def _register(
        self, chronicle_id: UUID, changed: dict[str, Content], stray: list[str]
    ) -> list[AudioSource]:
        """Saves what differs from the disk, and returns every row as it is afterwards."""
        async with self.db_manager.transaction(chronicle_id) as session:
            repo = SQLiteAudioSourceRepository(session)
            for name, (content_hash, size_bytes) in changed.items():
                await repo.register(name, content_hash=content_hash, size_bytes=size_bytes)
            for name in stray:
                # Read again: a transcription may have finished since.
                row = await repo.get_by_filename(name)
                if row is not None and _is_stray(row):
                    await repo.delete(name)
            return await repo.list_sources()

    async def assign_speaker(
        self, chronicle_id: UUID, filename: str, speaker_name: str | None
    ) -> AudioSource | None:
        """
        Remembers which speaker a track belongs to, creating the speaker if needed. A track
        that is on disk but could not be registered when it was listed is registered first.
        """
        on_disk = {path.name: path for path in await self.on_disk(chronicle_id)}
        async with self.db_manager.transaction(chronicle_id) as session:
            transcripts = SQLiteTranscriptRepository(session)
            sources = SQLiteAudioSourceRepository(session)
            if filename in on_disk and await sources.get_by_filename(filename) is None:
                content_hash, size_bytes = _contents([on_disk[filename]])[filename]
                await sources.register(filename, content_hash, size_bytes)
            speaker_id = None
            if speaker_name:
                speaker_id = (await transcripts.get_or_create_speaker(speaker_name)).id
            await sources.set_speaker(filename, speaker_id)
            source = await sources.get_by_filename(filename)

        if speaker_name:
            await remember_speaker(self.known_speakers, speaker_name)
        return source

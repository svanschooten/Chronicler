"""
The TRANSCRIBE task handler - turn one imported audio track into transcript lines for the
speaker it belongs to.
"""

import asyncio
import logging
from concurrent.futures import Future
from dataclasses import dataclass
from uuid import UUID

from chronicler.core import extras
from chronicler.core.cancellation import TaskCancelledError
from chronicler.core.config_sections import AUTO_LANGUAGE
from chronicler.core.models import Task
from chronicler.core.processing.fingerprint import fingerprint_file
from chronicler.core.processing.handlers.base import HandlerBase, ProgressCallback
from chronicler.core.processing.handlers.normalizing import (
    ensure_normalized,
    release_source,
    transcription_source,
)
from chronicler.core.sqlite import SQLiteAudioSourceRepository, SQLiteTranscriptRepository

logger = logging.getLogger(__name__)

TRANSCRIBE_STARTS = 30
TRANSCRIBE_ENDS = 70
"""The share of a task's progress bar the transcription itself covers."""

CANCELLED_REASON = "Cancelled"

NO_SPEECH_REASON = (
    "No speech was found, so the lines this track already had were kept. If the speech is very "
    "quiet, turn off Skip silence and transcribe it again."
)


@dataclass(frozen=True)
class TranscriptionParameters:
    """The values one transcribe run will actually use."""

    language: str | None
    no_speech_threshold: float
    model_size: str
    device: str
    compute_type: str
    skip_silence: bool


class TranscribeHandler(HandlerBase):
    def transcription_parameters(self, task: Task) -> TranscriptionParameters:
        """Task payload values where present, configured defaults everywhere else."""
        data = self.task_data(task)
        defaults = self.settings.transcription

        language = data.get("language", defaults.language)
        if language == AUTO_LANGUAGE:
            language = None

        return TranscriptionParameters(
            language=language,
            no_speech_threshold=data.get("no_speech_threshold", defaults.no_speech_threshold),
            model_size=data.get("model_size", defaults.model_size),
            device=defaults.device,
            compute_type=defaults.compute_type,
            skip_silence=data.get("skip_silence", defaults.skip_silence),
        )

    async def handle_transcribe(self, task: Task, update_progress: ProgressCallback):
        chronicle_id = self.require_chronicle_id(task)
        data = self.task_data(task)
        file_path = self.require_field(data, "file_path", "transcribe")
        speaker_name = self.require_field(data, "speaker_name", "transcribe")
        parameters = self.transcription_parameters(task)

        resolved_path = self.confine_to(
            file_path,
            await self.sources_root_for(chronicle_id),
            "the chronicle's sources directory",
        )

        logger.info(
            f"Transcribing audio {file_path} for chronicle {chronicle_id} "
            f"(speaker: {speaker_name}, language: {parameters.language or AUTO_LANGUAGE}, "
            f"model: {parameters.model_size})"
        )

        await self._register_source(chronicle_id, resolved_path.name, speaker_name)
        await update_progress(10)

        normalize_first = data.get("normalize_first", self.settings.transcription.normalize_first)
        if normalize_first:
            try:
                await ensure_normalized(self, chronicle_id, resolved_path)
            except Exception as error:
                logger.warning(f"Could not normalize {resolved_path.name}: {error}")

        audio_path = await transcription_source(self, chronicle_id, resolved_path)
        if audio_path != resolved_path:
            logger.info(f"Transcribing the normalized copy {audio_path.name}")
        await update_progress(30)

        try:
            lines = await self._transcribe(
                str(audio_path), speaker_name, parameters, update_progress
            )
            if (
                not lines
                and parameters.skip_silence
                and await self._track_has_lines(chronicle_id, resolved_path.name)
            ):
                # Replacing them with nothing would look like a success.
                raise RuntimeError(NO_SPEECH_REASON)
        except TaskCancelledError:
            await self._record_failure(chronicle_id, resolved_path.name, CANCELLED_REASON)
            raise
        except Exception as error:
            await self._record_failure(chronicle_id, resolved_path.name, str(error))
            raise
        logger.info(f"Transcribed {len(lines)} segments from {resolved_path.name}")

        await update_progress(70)

        if await self._track_has_lines(chronicle_id, resolved_path.name):
            # Re-transcribing replaces this track's lines, hand edits included.
            snapshot = await self.snapshot_before(chronicle_id, "transcribe")
            logger.info(f"Saved the transcript before re-transcribing: {snapshot}")

        async with self.transaction(chronicle_id) as session:
            repo = SQLiteTranscriptRepository(session)
            sources = SQLiteAudioSourceRepository(session)
            speaker = await repo.get_or_create_speaker(speaker_name)
            source = await sources.register(
                resolved_path.name,
                content_hash=fingerprint_file(resolved_path),
                size_bytes=resolved_path.stat().st_size,
            )
            offset = source.start_offset
            if "start_offset" in data:
                offset = float(data["start_offset"])
                await sources.set_start_offset(resolved_path.name, offset)

            # Only this track's lines. A line with no source_id came from an import, or
            # from before tracks were recorded and could not be attributed, and is kept.
            await repo.delete_track_lines(source.id)

            await self.attach_speakers(repo, lines)
            for line in lines:
                line.source_id = source.id
                line.start_time += offset
                line.end_time += offset
            await repo.add_lines(lines)

            await sources.set_speaker(resolved_path.name, speaker.id)
            await sources.mark_transcribed(
                resolved_path.name,
                content_hash=fingerprint_file(resolved_path),
                language=parameters.language,
                model=parameters.model_size,
            )

        await self.reconcile(chronicle_id, timings=True)

        await update_progress(100)
        logger.info(
            f"Transcription finished for chronicle {chronicle_id}: "
            f"{len(lines)} segments for speaker '{speaker_name}'"
        )

    async def _track_has_lines(self, chronicle_id: UUID, filename: str) -> bool:
        async with await self.project_session(chronicle_id) as session:
            source = await SQLiteAudioSourceRepository(session).get_by_filename(filename)
            if source is None:
                return False
            lines = await SQLiteTranscriptRepository(session).get_lines()
        return any(line.source_id == source.id for line in lines)

    async def abandon_transcribe(self, task: Task) -> None:
        """Recovery failed this task, so its source must stop showing as transcribing."""
        await release_source(self, task, transcription=True)

    async def _register_source(self, chronicle_id: UUID, filename: str, speaker_name: str) -> None:
        path = (await self.sources_root_for(chronicle_id)) / filename
        async with self.transaction(chronicle_id) as session:
            sources = SQLiteAudioSourceRepository(session)
            await sources.register(
                filename,
                content_hash=fingerprint_file(path) if path.exists() else None,
                size_bytes=path.stat().st_size if path.exists() else None,
            )
            await sources.mark_transcribing(filename)

    async def _record_failure(self, chronicle_id: UUID, filename: str, error: str) -> None:
        try:
            async with self.transaction(chronicle_id) as session:
                await SQLiteAudioSourceRepository(session).mark_transcription_failed(
                    filename, error
                )
        except KeyError:
            pass  # the source row is gone, so there is nothing to mark

    @staticmethod
    async def _transcribe(
        path: str,
        speaker_name: str,
        parameters: TranscriptionParameters,
        update_progress: ProgressCallback,
    ):
        """
        The ImportError guard wraps the call, not the import: faster-whisper is imported
        lazily inside the transcriber, so a missing extra only surfaces once a model is
        actually built.

        The transcriber reports from its own thread. Each whole-percent step is handed to
        the event loop, scaled into the span between model start and database write.
        """
        loop = asyncio.get_running_loop()
        pending: list[Future] = []
        reported = TRANSCRIBE_STARTS

        def on_progress(fraction: float) -> None:
            nonlocal reported
            percent = TRANSCRIBE_STARTS + int(fraction * (TRANSCRIBE_ENDS - TRANSCRIBE_STARTS))
            if percent > reported:
                reported = percent
                pending.append(asyncio.run_coroutine_threadsafe(update_progress(percent), loop))

        try:
            from chronicler.core.processing import transcriber

            try:
                return await asyncio.to_thread(
                    lambda: transcriber.transcribe_audio(
                        path,
                        speaker_name,
                        language=parameters.language,
                        no_speech_threshold=parameters.no_speech_threshold,
                        model_size=parameters.model_size,
                        device=parameters.device,
                        compute_type=parameters.compute_type,
                        skip_silence=parameters.skip_silence,
                        on_progress=on_progress,
                    )
                )
            finally:
                await asyncio.gather(
                    *(asyncio.wrap_future(f) for f in pending), return_exceptions=True
                )
        except ImportError as ex:
            raise RuntimeError(extras.missing_message("transcription", ex)) from ex

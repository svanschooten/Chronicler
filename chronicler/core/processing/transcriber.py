import logging
from collections.abc import Callable, Iterator
from typing import Any

from chronicler.core import extras
from chronicler.core.cancellation import raise_if_cancelled
from chronicler.core.config_sections import AUTO_LANGUAGE, TranscriptionSettings
from chronicler.core.models import TranscriptLine

logger = logging.getLogger(__name__)


class TranscriptionError(RuntimeError):
    """Transcription could not run - usually because its extra is not there."""


MIN_SILENCE_MS = 500
"""How long a silence has to be before it is left out of what the model hears."""

LINE_ENDS_AFTER_PAUSE = 1.0
"""
Seconds of pause that end a line. Whisper can put words from both sides of a skipped silence in
one segment. Kept together they would all get the time of the first, and come before what the
other speakers said in between.
"""

_model_cache: dict[tuple[str, str, str], Any] = {}


def _get_model(model_size: str, device: str, compute_type: str) -> Any:
    try:
        from faster_whisper import WhisperModel
    except (ImportError, OSError) as error:
        raise TranscriptionError(extras.missing_message("transcription", error)) from error

    key = (model_size, device, compute_type)
    model = _model_cache.get(key)
    if model is None:
        # Only the most recently used model stays: trying several sizes must not keep them all.
        # Returned from the local, not looked up again: another load may clear the cache.
        _model_cache.clear()
        logger.info(f"Loading faster-whisper model '{model_size}' (downloads on first use)")
        model = WhisperModel(model_size, device=device, compute_type=compute_type)
        _model_cache[key] = model
    return model


def _lines_of(segment: Any) -> Iterator[tuple[str, float, float]]:
    """A segment as (text, start, end), cut where the speaker pauses if its words are timed."""
    words = segment.words or []
    if not words:
        yield segment.text, segment.start, segment.end
        return
    first = 0
    for index in range(1, len(words) + 1):
        at_end = index == len(words)
        if at_end or words[index].start - words[index - 1].end >= LINE_ENDS_AFTER_PAUSE:
            part = words[first:index]
            yield "".join(word.word for word in part), part[0].start, part[-1].end
            first = index


def transcribe_audio(
    file_path: str,
    speaker_name: str,
    language: str | None = None,
    no_speech_threshold: float | None = None,
    model_size: str | None = None,
    device: str | None = None,
    compute_type: str | None = None,
    settings: TranscriptionSettings | None = None,
    skip_silence: bool | None = None,
    on_progress: Callable[[float], None] | None = None,
) -> list[TranscriptLine]:
    """
    Transcribes one single-speaker track, defaulting every parameter from settings.

    `skip_silence` finds the speech first and gives the model only that.

    `on_progress` is called from this thread with the fraction of the audio done (0 to 1)
    after each segment. A cancelled task (see `chronicler.core.cancellation`) raises
    TaskCancelledError between segments.
    """
    defaults = settings or TranscriptionSettings()

    resolved_language = language if language is not None else defaults.language
    if resolved_language == AUTO_LANGUAGE:
        resolved_language = None

    model = _get_model(
        model_size or defaults.model_size,
        device or defaults.device,
        compute_type or defaults.compute_type,
    )
    skips = skip_silence if skip_silence is not None else defaults.skip_silence
    segments, info = model.transcribe(
        file_path,
        language=resolved_language,
        no_speech_threshold=(
            no_speech_threshold if no_speech_threshold is not None else defaults.no_speech_threshold
        ),
        vad_filter=skips,
        vad_parameters={"min_silence_duration_ms": MIN_SILENCE_MS} if skips else None,
        word_timestamps=skips,
    )

    lines = []
    duration = getattr(info, "duration", None) or 0.0
    for segment in segments:
        raise_if_cancelled()
        if on_progress is not None and duration > 0:
            on_progress(min(segment.end / duration, 1.0))
        parts = list(_lines_of(segment))
        for text, start, end in parts:
            if not text.strip():
                continue
            lines.append(
                TranscriptLine(
                    speaker_name=speaker_name,
                    text=text.strip(),
                    start_time=start,
                    end_time=end,
                    synthetic_timing=False,
                    part_of_segment=len(parts) > 1,
                )
            )
    return lines

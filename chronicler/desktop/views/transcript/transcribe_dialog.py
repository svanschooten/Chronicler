"""
The dialog that starts one transcription.

It is the only place a track's speaker is chosen, which is deliberate: the button that
opens it says "transcribe", so picking a speaker from somewhere else and having a
transcription start was the surprise this replaces. Saving just the speaker is still
possible, and now says so. See docs/transcription.md.
"""

import asyncio
import logging
from dataclasses import dataclass

import flet as ft

from chronicler.core.config import Settings
from chronicler.core.config_sections import AUTO_LANGUAGE, WHISPER_MODEL_SIZES, language_choices
from chronicler.core.models import AudioSource
from chronicler.desktop.widgets import chosen_value, repaint, searchable_dropdown
from chronicler.i18n import available_locales, t

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TranscribeChoice:
    """What the user asked for. `transcribe` is False when only the speaker was saved."""

    speaker: str
    language: str
    model_size: str
    no_speech_threshold: float
    normalize_first: bool
    skip_silence: bool
    transcribe: bool
    start_offset: float = 0.0


class TranscribeDialog:
    def __init__(
        self,
        source: AudioSource,
        speakers: list[str],
        settings: Settings,
        cannot_normalize: str = "",
    ):
        """`cannot_normalize` is why normalizing first is greyed out, or "" when it works."""
        self.source = source
        self.speakers = speakers
        self.settings = settings
        defaults = settings.transcription

        self.speaker: ft.Dropdown | ft.TextField = (
            searchable_dropdown(
                self.speakers,
                value=source.speaker_name,
                label=t("transcribe.speaker"),
                data="speaker",
            )
            if self.speakers
            else ft.TextField(
                label=t("transcribe.speaker"),
                data="speaker",
                value=source.speaker_name or "",
            )
        )
        self.language = ft.Dropdown(
            label=t("transcribe.language"),
            data="language",
            value=defaults.language or AUTO_LANGUAGE,
            options=[
                ft.DropdownOption(key=code, text=code)
                for code in language_choices(defaults, available_locales())
            ],
        )
        self.model_size = ft.Dropdown(
            label=t("transcribe.model"),
            data="model_size",
            value=defaults.model_size,
            options=[ft.DropdownOption(key=size, text=size) for size in WHISPER_MODEL_SIZES],
        )
        self.threshold = ft.TextField(
            label=t("transcribe.threshold"),
            data="no_speech_threshold",
            value=str(defaults.no_speech_threshold),
            width=140,
        )
        self.skip_silence = ft.Checkbox(
            label=t("transcribe.skip_silence"),
            data="skip_silence",
            value=defaults.skip_silence,
            tooltip=t("transcribe.skip_silence_hint"),
        )
        self.start_offset = ft.TextField(
            label=t("transcribe.start_offset"),
            data="start_offset",
            value=f"{source.start_offset:g}",
            width=200,
        )
        self.normalize = (
            None
            if source.is_normalized
            else ft.Checkbox(
                label=t("transcribe.normalize_first"),
                data="normalize_first",
                value=defaults.normalize_first and not cannot_normalize,
                disabled=bool(cannot_normalize),
                tooltip=cannot_normalize or None,
            )
        )

    async def ask(self, page: ft.Page) -> TranscribeChoice | None:
        """
        The user's choice, or None if they cancelled.

        Written against a future directly rather than through `await_dialog`, because a
        rejected field has to leave the dialog open instead of resolving it.
        """
        future: asyncio.Future[TranscribeChoice | None] = asyncio.get_event_loop().create_future()

        def finish(value: TranscribeChoice | None) -> None:
            if not future.done():
                future.set_result(value)
            page.pop_dialog()

        async def cancel(_event):
            finish(None)

        async def save_speaker(_event):
            choice = self._collect(transcribe=False)
            if choice is not None:
                finish(choice)

        async def start(_event):
            choice = self._collect(transcribe=True)
            if choice is not None:
                finish(choice)

        def dismissed(_event) -> None:
            # Esc or a click outside closed it already: resolve as a cancel, without popping.
            if not future.done():
                future.set_result(None)

        page.show_dialog(
            ft.AlertDialog(
                title=ft.Text(t("transcribe.title", name=self.source.filename)),
                content=ft.Column(self._body(), tight=True, width=460),
                actions=[
                    ft.TextButton(t("common.cancel"), on_click=cancel),
                    ft.TextButton(t("transcribe.save_speaker"), on_click=save_speaker),
                    ft.FilledButton(self._start_label(), on_click=start),
                ],
                on_dismiss=dismissed,
            )
        )
        return await future

    def _body(self) -> list[ft.Control]:
        controls: list[ft.Control] = [ft.Text(t("transcribe.message"), size=12)]
        if self.source.is_transcribed:
            # Re-running replaces this track's lines, hand edits included - see
            # docs/audio-sources.md.
            controls.append(
                ft.Text(t("transcribe.replaces_edits"), size=12, weight=ft.FontWeight.BOLD)
            )
        controls += [
            self.speaker,
            self.language,
            self.model_size,
            self.threshold,
            self.start_offset,
            self.skip_silence,
        ]
        if self.normalize is not None:
            controls.append(self.normalize)
        else:
            controls.append(ft.Text(t("transcribe.already_normalized"), size=11))
        return controls

    def _start_label(self) -> str:
        return t("transcribe.start_again") if self.source.is_transcribed else t("transcribe.start")

    def _collect(self, transcribe: bool) -> TranscribeChoice | None:
        """The filled-in values, or None when something is missing or unusable."""
        speaker = self._speaker_name()
        threshold = self._threshold()
        start_offset = self._start_offset()

        self._mark_speaker(None if speaker else t("transcribe.speaker_required"))
        repaint(self.speaker, self.threshold, self.start_offset)
        if not speaker or threshold is None or start_offset is None:
            return None

        return TranscribeChoice(
            speaker=speaker,
            language=self.language.value or AUTO_LANGUAGE,
            model_size=self.model_size.value or self.settings.transcription.model_size,
            no_speech_threshold=threshold,
            normalize_first=bool(self.normalize.value) if self.normalize is not None else False,
            skip_silence=bool(self.skip_silence.value),
            transcribe=transcribe,
            start_offset=start_offset,
        )

    def _speaker_name(self) -> str:
        """
        The name the user typed or picked - see `chosen_value` for why both are consulted.
        """
        return chosen_value(self.speaker)

    def _mark_speaker(self, message: str | None) -> None:
        """
        Puts a validation message on the speaker field, whichever control it turned out to be.

        Flet 0.86 spells this per control: a Dropdown carries `error_text`, a TextField
        carries `error`. Both are plain dataclasses and accept the other spelling without
        complaint, so writing the wrong one loses the message silently. See docs/desktop.md.
        """
        if isinstance(self.speaker, ft.Dropdown):
            self.speaker.error_text = message
        else:
            self.speaker.error = message

    def _threshold(self) -> float | None:
        """The typed threshold, or None with the field marked."""
        try:
            value = float((self.threshold.value or "").strip())
        except ValueError:
            self.threshold.error = t("transcribe.threshold_invalid")
            return None

        if not 0.0 <= value <= 1.0:
            self.threshold.error = t("transcribe.threshold_invalid")
            return None

        self.threshold.error = None
        return value

    def _start_offset(self) -> float | None:
        """Seconds to shift this track's timestamps by, or None with the field marked."""
        try:
            value = float((self.start_offset.value or "0").strip() or "0")
        except ValueError:
            value = -1.0

        if value < 0:
            self.start_offset.error = t("transcribe.start_offset_invalid")
            return None

        self.start_offset.error = None
        return value

"""The transcript view's Sources panel - a chronicle's audio tracks and the actions on them."""

import logging
from collections.abc import Callable

import flet as ft

from chronicler.core import extras
from chronicler.core.config import Mode, Settings, get_settings
from chronicler.core.models import AudioSource, Chronicle, SourceState
from chronicler.core.services.source_service import SourceService
from chronicler.core.services.system_service import EXTRA_CAPABILITIES
from chronicler.core.services.task_service import TaskService
from chronicler.core.services.transcript_service import TranscriptService
from chronicler.desktop.component_installs import ComponentInstalls
from chronicler.desktop.theme import ThemeColors
from chronicler.desktop.views.transcript.transcribe_dialog import (
    TranscribeChoice,
    TranscribeDialog,
)
from chronicler.desktop.widgets import on_screen
from chronicler.i18n import t

logger = logging.getLogger(__name__)


class SourcesPanel(ft.Column):
    def __init__(
        self,
        chronicle: Chronicle,
        source_service: SourceService,
        transcript_service: TranscriptService,
        task_service: TaskService,
        colors: ThemeColors,
        show_snackbar: Callable[[str], None],
        components: ComponentInstalls,
        settings: Settings | None = None,
        capabilities: Callable[[], set[str]] | None = None,
    ):
        self.chronicle = chronicle
        self.source_service = source_service
        self.transcript_service = transcript_service
        self.task_service = task_service
        self.colors = colors
        self.show_snackbar = show_snackbar
        self.components = components
        self.settings = settings or get_settings()
        self.capabilities = capabilities
        self.sources: dict[str, AudioSource] = {}

        self.source_list = ft.Column(spacing=4)
        super().__init__(
            tight=True,
            controls=[
                ft.Row(
                    controls=[
                        ft.Text(t("sources.title"), weight=ft.FontWeight.BOLD, color=colors.text),
                        ft.IconButton(
                            icon=ft.Icons.REFRESH,
                            icon_color=colors.muted,
                            icon_size=16,
                            on_click=self.refresh_clicked,
                        ),
                    ],
                    alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                ),
                self.source_list,
            ],
        )

    async def load(self):
        sources: list[AudioSource] = []
        message = ft.Text(t("sources.empty"), size=12, color=self.colors.muted)
        try:
            sources = await self.source_service.list_audio_sources(self.chronicle.id)
        except Exception as error:
            logger.exception(f"Error loading audio sources: {error}")
            message = ft.Text(
                t("sources.load_failed", error=error), size=12, color=ft.Colors.RED_400
            )

        self.sources = {source.filename: source for source in sources}
        self.source_list.controls = [self._source_row(source) for source in sources] or [message]
        self.source_list.update()

    async def refresh_clicked(self, e):
        await self.load()

    def _status_line(self, source: AudioSource) -> str:
        if source.registered is None:
            return t("sources.unread")
        parts = [source.speaker_name or t("sources.no_speaker")]
        if source.missing:
            parts.append(t("sources.missing"))
        if not source.registered:
            parts.append(t("sources.not_registered"))
        if source.is_transcribed:
            parts.append(t("sources.transcribed"))
        elif source.transcription_state == SourceState.FAILED:
            parts.append(source.transcription_error or t("sources.failed"))
        elif source.transcription_state == SourceState.RUNNING:
            parts.append(t("sources.transcribing"))
        if source.is_normalized:
            parts.append(t("sources.normalized"))
        return " · ".join(parts)

    def _source_row(self, source: AudioSource) -> ft.Row:
        return ft.Row(
            controls=[
                ft.Column(
                    expand=True,
                    spacing=0,
                    tooltip=source.filename,
                    controls=[
                        ft.Text(
                            source.filename,
                            size=12,
                            color=self.colors.text,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                        ft.Text(self._status_line(source), size=10, color=self.colors.muted),
                    ],
                ),
                *(
                    []
                    if source.is_normalized or source.missing
                    else [
                        self._source_action(
                            ft.Icons.GRAPHIC_EQ,
                            source.filename,
                            self.normalize_source_clicked,
                            t("sources.normalize"),
                            cannot=self._cannot("normalize"),
                        )
                    ]
                ),
                self._source_action(
                    ft.Icons.RECORD_VOICE_OVER,
                    source.filename,
                    self.transcribe_source_clicked,
                    t("transcribe.start_again") if source.is_transcribed else t("transcribe.start"),
                    cannot=self._cannot("transcribe"),
                ),
            ],
        )

    def can(self, capability: str) -> bool:
        """
        Whether the service layer offers `capability`.

        Unknown means "assume it works" - a handshake that has not landed yet should not
        grey out half the panel. Both answers are the server's in thin-client mode; it is
        its extras that decide, not this machine's. See docs/deployment-and-rpc.md.
        """
        return self.capabilities is None or capability in self.capabilities()

    def _cannot(self, action: str) -> str:
        """
        Why `action` is greyed out, or "" when it works, possibly by installing what it needs
        first. A server's components cannot be installed from here.
        """
        extra = EXTRA_CAPABILITIES[action]
        if self.can(action) or self.components.installs_on_click(extra):
            return ""
        if self.settings.desktop_mode is Mode.THIN_CLIENT:
            return t(f"sources.{action}_unavailable")
        return extras.unavailable_message(extra)

    async def _ready(self, action: str, filename: str) -> bool:
        """
        Installs what `action` needs if it is missing. False when that did not work, and when
        this page was left in the meantime: its services are closed then.
        """
        if self.can(action):
            return True
        key = (id(self), action, filename)
        return await self.components.ensure(EXTRA_CAPABILITIES[action], key) and on_screen(self)

    def _source_action(
        self,
        icon: ft.IconData,
        filename: str,
        on_click,
        tooltip: str,
        cannot: str,
    ) -> ft.IconButton:
        """A disabled button still shows a tooltip, which is what lets it explain itself."""
        return ft.IconButton(
            icon=icon,
            icon_size=16,
            icon_color=self.colors.border if cannot else self.colors.muted,
            data=filename,
            on_click=on_click,
            tooltip=cannot or tooltip,
            disabled=bool(cannot),
        )

    def _path_of(self, filename: str) -> str:
        """The server-side path of a source, as reported when it was listed."""
        source = self.sources.get(filename)
        return source.path if source and source.path else filename

    async def normalize_source_clicked(self, e):
        filename = e.control.data
        source = self.sources.get(filename)
        if source is not None and source.missing:
            self.show_snackbar(t("sources.missing_cannot_transcribe", name=filename))
            return
        if not await self._ready("normalize", filename):
            return

        await self.task_service.queue_normalize(self.chronicle.id, self._path_of(filename))
        self.show_snackbar(t("tasks.queued_normalize", name=filename))
        await self.load()

    async def transcribe_source_clicked(self, e):
        filename = e.control.data
        source = self.sources.get(filename)

        if source is None or source.missing:
            self.show_snackbar(t("sources.missing_cannot_transcribe", name=filename))
            return
        if not await self._ready("transcribe", filename):
            return

        choice = await self._ask_transcribe(source)
        if choice is None:
            return

        await self.source_service.assign_speaker(self.chronicle.id, filename, choice.speaker)
        if not choice.transcribe:
            self.show_snackbar(t("sources.speaker_saved", speaker=choice.speaker))
            await self.load()
            return
        if choice.normalize_first and not await self._ready("normalize", filename):
            return

        await self.task_service.queue_transcribe(
            self.chronicle.id,
            self._path_of(filename),
            choice.speaker,
            language=choice.language,
            model_size=choice.model_size,
            no_speech_threshold=choice.no_speech_threshold,
            normalize_first=choice.normalize_first,
            start_offset=choice.start_offset,
            skip_silence=choice.skip_silence,
        )
        self.show_snackbar(t("tasks.queued_transcribe", name=filename, speaker=choice.speaker))
        await self.load()

    async def _ask_transcribe(self, source: AudioSource) -> TranscribeChoice | None:
        """Every speaker the workspace knows, not just this chronicle's - see docs/speakers.md."""
        speakers = await self.transcript_service.speaker_suggestions(self.chronicle.id)
        return await TranscribeDialog(
            source, speakers, self.settings, cannot_normalize=self._cannot("normalize")
        ).ask(self.page)

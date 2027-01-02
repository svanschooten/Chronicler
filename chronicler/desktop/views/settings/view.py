import logging
from collections.abc import Awaitable, Callable

import flet as ft

from chronicler.core import extras
from chronicler.core.config import Mode, Settings
from chronicler.core.config_sections import WHISPER_MODEL_SIZES, language_choices
from chronicler.core.models import ModelCheck
from chronicler.desktop import autostart
from chronicler.desktop.component_installs import ComponentInstalls, State
from chronicler.desktop.picking import attach_picker, detach_picker
from chronicler.desktop.reveal import describe_desktop_integration_error
from chronicler.desktop.sharing import WorkspaceSharing
from chronicler.desktop.theme import theme_colors
from chronicler.desktop.views.settings.components import ComponentList
from chronicler.desktop.views.settings.editor import SettingsEditor
from chronicler.desktop.views.settings.sharing import SharingCard
from chronicler.desktop.widgets import on_screen, repaint
from chronicler.i18n import available_locales, set_locale, t

logger = logging.getLogger(__name__)

NORMALIZATION = "normalization"


class SettingsView(ft.Column):
    def __init__(
        self,
        settings: Settings,
        on_dark_mode_change: Callable[[bool], Awaitable[None]] | None = None,
        on_locale_change: Callable[[str], Awaitable[None]] | None = None,
        on_llm_change: Callable[[], Awaitable[ModelCheck]] | None = None,
        components: ComponentInstalls | None = None,
        on_change_connection: Callable[[], Awaitable[None]] | None = None,
        sharing: WorkspaceSharing | None = None,
    ):
        self.settings = settings
        self.editor = SettingsEditor(settings)
        self.on_dark_mode_change = on_dark_mode_change
        self.on_locale_change = on_locale_change
        self.on_llm_change = on_llm_change
        self.components = components
        self.on_change_connection = on_change_connection
        self.sharing = sharing
        self._changing_connection = False
        self.colors = theme_colors(settings.dark_mode)
        self.file_picker: ft.FilePicker | None = None
        self.llm_status = ft.Text("", size=12, color=self.colors.muted)
        self.llm_fields = ft.Column(spacing=16)
        self.normalize_first = ft.Switch(
            value=settings.transcription.normalize_first,
            data="transcription.normalize_first",
            on_change=self._normalize_first_changed,
        )
        self._show_normalize_first()
        self._stop_listening: Callable[[], None] | None = None

        super().__init__(
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            spacing=16,
            controls=[
                ft.Text(t("settings.title"), size=30, weight=ft.FontWeight.BOLD),
                ft.Text(t("settings.subtitle"), color=self.colors.muted),
                *self._appearance(),
                *self._workspace(),
                *self._connection(),
                *self._transcription(),
                *self._cleaning(),
                *self._llm(),
                *self._extras(),
            ],
        )

    @property
    def is_thin_client(self) -> bool:
        """Whether the work this page configures happens on a server instead."""
        return self.settings.desktop_mode is Mode.THIN_CLIENT

    # -- sections -------------------------------------------------------------

    def _heading(self, key: str) -> ft.Text:
        return ft.Text(t(key), size=18, weight=ft.FontWeight.BOLD)

    def _appearance(self) -> list[ft.Control]:
        return [
            self._heading("settings.appearance.title"),
            self.setting_card(
                t("settings.appearance.dark_mode"),
                t("settings.appearance.dark_mode_description"),
                ft.Switch(value=self.settings.dark_mode, on_change=self._dark_mode_changed),
            ),
            self.setting_card(
                t("settings.appearance.language"),
                t("settings.appearance.language_description"),
                self._dropdown(
                    "ui.locale",
                    available_locales(),
                    self.settings.ui.locale,
                    on_change=self._locale_changed,
                ),
            ),
        ]

    def _workspace(self) -> list[ft.Control]:
        if self.is_thin_client:
            return [
                self._heading("settings.workspace.title"),
                self.setting_card(
                    t("settings.workspace.local"),
                    t("settings.workspace.not_used_thin"),
                    ft.Container(),
                ),
            ]
        if self.settings.workspace_path:
            description = str(self.settings.workspace_path)
        else:
            description = t("settings.workspace.not_configured")

        self.workspace_text = ft.Text(description, color=self.colors.muted)
        return [
            self._heading("settings.workspace.title"),
            self.setting_card(
                t("settings.workspace.local"),
                description,
                ft.IconButton(
                    icon=ft.Icons.FOLDER_OPEN,
                    icon_color=self.colors.muted,
                    tooltip=t("settings.workspace.choose"),
                    on_click=self.pick_workspace_clicked,
                ),
                description_control=self.workspace_text,
            ),
        ]

    def _connection(self) -> list[ft.Control]:
        if self.is_thin_client:
            title = t("settings.connection.remote_server")
            description = self.settings.server_url or ""
            badge = t("settings.connection.thin_client")
        else:
            title = t("settings.connection.service_layer")
            description = t("settings.connection.local_ready")
            badge = t("settings.connection.full_stack")

        controls: list[ft.Control] = [
            self._heading("settings.connection.title"),
            self.setting_card(
                title,
                description,
                ft.Row(
                    [
                        ft.Text(badge, weight=ft.FontWeight.BOLD, color=self.colors.accent),
                        ft.OutlinedButton(
                            t("settings.connection.change"),
                            on_click=self._change_connection_clicked,
                            visible=self.on_change_connection is not None,
                        ),
                    ],
                    spacing=16,
                    tight=True,
                ),
            ),
        ]
        if self.sharing is not None:
            controls.append(
                SharingCard(
                    self.sharing,
                    self.components,
                    self.colors,
                    self.setting_card,
                    self.show_snackbar,
                )
            )
        # A thin client has nothing to share, but has to be able to turn it off again.
        if autostart.command() is not None and (self.sharing is not None or autostart.is_on()):
            controls.append(
                self.setting_card(
                    t("settings.autostart.title"),
                    t("settings.autostart.description"),
                    ft.Switch(value=autostart.is_on(), on_change=self._autostart_toggled),
                )
            )
        if self.is_thin_client:
            controls.append(
                ft.Text(t("settings.connection.server_side"), size=12, color=self.colors.muted)
            )
        return controls

    def _transcription(self) -> list[ft.Control]:
        return [
            self._heading("settings.transcription.title"),
            ft.Text(t("settings.transcription.subtitle"), color=self.colors.muted),
            self.setting_card(
                t("settings.transcription.language"),
                t("settings.transcription.language_description"),
                self._dropdown(
                    "transcription.language",
                    language_choices(self.settings.transcription, available_locales()),
                    self.editor.get_language(),
                ),
            ),
            self.setting_card(
                t("settings.transcription.model_size"),
                t("settings.transcription.model_size_description"),
                self._dropdown(
                    "transcription.model_size",
                    WHISPER_MODEL_SIZES,
                    self.settings.transcription.model_size,
                ),
            ),
            self.setting_card(
                t("settings.transcription.no_speech_threshold"),
                t("settings.transcription.no_speech_threshold_description"),
                self._text_field("transcription.no_speech_threshold", width=90),
            ),
            self.setting_card(
                t("settings.transcription.skip_silence"),
                t("settings.transcription.skip_silence_description"),
                ft.Switch(
                    value=self.settings.transcription.skip_silence,
                    data="transcription.skip_silence",
                    on_change=self._switch_changed,
                ),
            ),
            self.setting_card(
                t("settings.transcription.normalize_first"),
                t("settings.transcription.normalize_first_description"),
                self.normalize_first,
            ),
        ]

    def _cleaning(self) -> list[ft.Control]:
        return [
            self._heading("settings.cleaning.title"),
            self.setting_card(
                t("settings.cleaning.hallucination_phrases"),
                t("settings.cleaning.hallucination_phrases_description"),
                self._text_field(
                    "cleaning.hallucination_phrases", width=260, multiline=True, max_lines=6
                ),
            ),
            self.setting_card(
                t("settings.cleaning.hallucination_match"),
                t("settings.cleaning.hallucination_match_description"),
                self._dropdown(
                    "cleaning.hallucination_match",
                    ["normalized", "exact", "regex"],
                    self.settings.cleaning.hallucination_match,
                ),
            ),
            self.setting_card(
                t("settings.cleaning.repetition_window"),
                t("settings.cleaning.repetition_window_description"),
                self._text_field("cleaning.repetition_window_seconds", width=90),
            ),
            self.setting_card(
                t("settings.cleaning.strip_patterns"),
                t("settings.cleaning.strip_patterns_description"),
                self._text_field("cleaning.strip_patterns", width=260, multiline=True, max_lines=4),
            ),
            ft.Row(
                controls=[
                    ft.TextButton(
                        t("settings.restore_defaults"),
                        data="cleaning",
                        on_click=self.restore_defaults_clicked,
                    )
                ],
                alignment=ft.MainAxisAlignment.END,
            ),
        ]

    def _llm(self) -> list[ft.Control]:
        """
        Nothing to configure here in thin-client mode.

        Summaries are generated by the server, from the server's own model
        configuration - an endpoint typed on this machine would be saved and then never
        read. The connection section says so instead. See docs/deployment-and-rpc.md.
        """
        if self.is_thin_client:
            return []

        self.llm_fields.controls = self._llm_fields()
        return [
            self._heading("settings.llm.title"),
            self.setting_card(
                t("settings.llm.provider"),
                t("settings.llm.provider_description")
                if self.settings.llm.is_configured
                else t("settings.llm.not_configured"),
                self._dropdown(
                    "llm.provider",
                    ["none", "openai_compatible", "llama_cpp"],
                    self.settings.llm.provider,
                    labels={
                        "none": t("settings.llm.provider_none"),
                        "openai_compatible": t("settings.llm.provider_openai_compatible"),
                        "llama_cpp": t("settings.llm.provider_llama_cpp"),
                    },
                    on_change=self._provider_changed,
                ),
            ),
            self.llm_fields,
            ft.Row(
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Container(expand=True, content=self.llm_status),
                    ft.TextButton(t("settings.llm.test"), on_click=self.test_llm_clicked),
                ],
            ),
        ]

    def _llm_fields(self) -> list[ft.Control]:
        """
        Only the fields the chosen provider actually reads.

        A gateway has no .gguf file and a local model has no API key, and showing both
        sets at once is how "model" came to look like a second required field rather
        than the default it is.
        """
        if self.settings.llm.provider == "llama_cpp":
            return [
                self.setting_card(
                    t("settings.llm.model_path"),
                    t("settings.llm.model_path_description"),
                    self._text_field("llm.model_path", width=260),
                )
            ]

        return [
            self.setting_card(
                t("settings.llm.base_url"),
                t("settings.llm.base_url_description"),
                self._text_field("llm.base_url", width=260),
            ),
            self.setting_card(
                t("settings.llm.api_key"),
                t("settings.llm.api_key_description"),
                self._text_field("llm.api_key", width=260, secret=True),
            ),
            self.setting_card(
                t("settings.llm.model"),
                t("settings.llm.model_description"),
                self._text_field("llm.model", width=260),
            ),
        ]

    def _extras(self) -> list[ft.Control]:
        listed: list[ft.Control] = []
        if self.components is not None:
            listed.append(
                ComponentList(self.settings, self.components, self.colors, self.setting_card)
            )
        return [
            self._heading("settings.extras.title"),
            *listed,
            self.setting_card(
                t("settings.extras.auto_install"),
                t("settings.extras.auto_install_description"),
                ft.Switch(
                    value=self.settings.extras.auto_install,
                    data="extras.auto_install",
                    on_change=self._switch_changed,
                ),
            ),
        ]

    # -- controls -------------------------------------------------------------

    def _dropdown(
        self,
        path: str,
        options: list[str],
        value: str,
        labels: dict[str, str] | None = None,
        on_change=None,
    ) -> ft.Dropdown:
        return ft.Dropdown(
            width=200,
            value=value,
            data=path,
            options=[
                ft.DropdownOption(key=option, text=(labels or {}).get(option, option))
                for option in options
            ],
            on_select=on_change or self._value_changed,
        )

    def _text_field(
        self,
        path: str,
        width: int = 200,
        multiline: bool = False,
        max_lines: int | None = None,
        secret: bool = False,
    ) -> ft.TextField:
        return ft.TextField(
            width=width,
            value=self.editor.as_text(path),
            data=path,
            multiline=multiline,
            max_lines=max_lines,
            password=secret,
            can_reveal_password=secret,
            on_blur=self._value_changed,
            on_submit=self._value_changed,
        )

    def setting_card(
        self,
        title: str,
        description: str,
        content: ft.Control,
        description_control: ft.Control | None = None,
    ) -> ft.Container:
        return ft.Container(
            bgcolor=self.colors.card,
            padding=ft.Padding.all(18),
            border=ft.Border.all(1, self.colors.border),
            border_radius=12,
            content=ft.Row(
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    ft.Column(
                        expand=True,
                        spacing=2,
                        controls=[
                            ft.Text(title, weight=ft.FontWeight.BOLD, color=self.colors.text),
                            description_control or ft.Text(description, color=self.colors.muted),
                        ],
                    ),
                    content,
                ],
            ),
        )

    # -- handlers -------------------------------------------------------------

    async def _change_connection_clicked(self, _event):
        if self.on_change_connection is None or self._changing_connection:
            return
        if self.components is not None and self.components.busy:
            self.show_snackbar(t("settings.connection.components_busy"))
            return
        self._changing_connection = True
        try:
            await self.on_change_connection()
        finally:
            self._changing_connection = False

    async def _value_changed(self, e):
        """
        A blur fires whether or not anything was typed, so an unchanged field would
        otherwise re-save and re-confirm every time focus moved on.
        """
        if not self.editor.would_change(e.control.data, e.control.value):
            return
        await self.apply(e.control.data, e.control.value)

    async def _switch_changed(self, e):
        await self.apply(e.control.data, e.control.value)
        if e.control.data == "extras.auto_install":
            self._show_normalize_first()

    def _show_normalize_first(self) -> None:
        """Greyed out without normalization, unless turning it on installs that."""
        missing = (
            self.components is not None
            and NORMALIZATION in self.components.names
            and self.components.status(NORMALIZATION).state
            in (State.MISSING, State.WAITING, State.INSTALLING)
            and not self.components.installs_on_click(NORMALIZATION)
        )
        self.normalize_first.disabled = missing
        self.normalize_first.tooltip = (
            extras.unavailable_message(NORMALIZATION) if missing else None
        )
        repaint(self.normalize_first)

    async def _normalize_first_changed(self, e) -> None:
        switch = e.control
        installs = self.components
        if switch.value and installs is not None and NORMALIZATION in installs.names:
            if not await installs.ensure(NORMALIZATION):
                switch.value = False
                repaint(switch)
                return
            if not switch.value:
                # Turned off again during the install.
                return
        await self._switch_changed(e)

    async def apply(self, path: str, value) -> bool:
        """Validates and persists one setting, reporting the outcome to the user."""
        try:
            self.editor.set(path, value)
            self.editor.save()
        except (ValueError, KeyError, OSError) as error:
            logger.warning(f"Rejected settings change {path}={value!r}: {error}")
            self.show_snackbar(t("settings.save_failed", error=error))
            return False
        self.show_snackbar(t("settings.saved"))
        if path.startswith("llm."):
            await self._llm_reconfigured()
        return True

    async def _provider_changed(self, e):
        """Swapping providers changes which fields are worth showing at all."""
        await self._value_changed(e)
        self.llm_fields.controls = self._llm_fields()
        repaint(self.llm_fields)

    async def test_llm_clicked(self, e):
        self.llm_status.value = t("settings.llm.testing")
        repaint(self.llm_status)
        await self._llm_reconfigured()

    async def _llm_reconfigured(self) -> None:
        """
        Asks the app to re-read what the service layer can do, now that this changed.

        Without it the model configuration only took effect on the next launch: the
        worker reads the live settings, but the capabilities the views are built from
        were read once at startup, so summaries stayed greyed out. See docs/desktop.md.
        """
        if self.on_llm_change is None:
            return
        self._show_llm_status(await self.on_llm_change())

    def _show_llm_status(self, check: ModelCheck) -> None:
        if self.settings.llm.provider == "none":
            self.llm_status.value = ""
        elif check.error:
            self.llm_status.value = t("settings.llm.test_failed", error=check.error)
        elif check.models:
            self.llm_status.value = t(
                "settings.llm.test_ok", model=self.settings.llm.model or check.models[0]
            )
        else:
            self.llm_status.value = t("settings.llm.test_empty")
        repaint(self.llm_status)

    async def _dark_mode_changed(self, e):
        await self.apply("dark_mode", e.control.value)
        if self.on_dark_mode_change is not None:
            await self.on_dark_mode_change(e.control.value)

    async def _locale_changed(self, e):
        if not await self.apply("ui.locale", e.control.value):
            return
        set_locale(e.control.value)
        if self.on_locale_change is not None:
            await self.on_locale_change(e.control.value)

    async def restore_defaults_clicked(self, e):
        self.editor.restore_defaults(e.control.data)
        self.editor.save()
        self.show_snackbar(t("settings.saved"))

    async def pick_workspace_clicked(self, e):
        if self.file_picker is None:
            self.show_snackbar(t("export.no_picker"))
            return
        try:
            chosen = await self.file_picker.get_directory_path(
                dialog_title=t("settings.workspace.choose")
            )
        except Exception as error:
            logger.error(f"Error opening the folder picker: {error}")
            self.show_snackbar(describe_desktop_integration_error(error))
            return
        if not chosen:
            return
        if await self.apply("workspace_path", chosen):
            self.workspace_text.value = t("settings.workspace.changed", path=chosen)
            repaint(self.workspace_text)

    async def _autostart_toggled(self, e) -> None:
        try:
            if e.control.value:
                autostart.turn_on()
            else:
                autostart.turn_off()
        except OSError as error:
            logger.exception("Could not change starting with Windows")
            self.show_snackbar(t("settings.save_failed", error=error))
            e.control.value = not e.control.value
            repaint(self)

    def show_snackbar(self, message: str):
        if on_screen(self):
            self.page.show_dialog(ft.SnackBar(ft.Text(message)))

    # -- lifecycle ------------------------------------------------------------

    def did_mount(self):
        self.file_picker = attach_picker(self.page, self.file_picker)
        self.page.update()
        if self.components is not None:
            self._stop_listening = self.components.listen(self._show_normalize_first)

    def will_unmount(self):
        if self._stop_listening is not None:
            self._stop_listening()
            self._stop_listening = None
        detach_picker(self.page, self.file_picker)
        self.page.update()


__all__ = ["SettingsView"]

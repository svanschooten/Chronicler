"""
The setup screen for the desktop app: at the first run, and to change the connection later.

A console wizard cannot serve a packaged desktop build: with no console attached there is
nowhere for `input()` to read from, and a windowless Windows executable has no stdio at
all. This asks its questions through Flet instead.

It covers only the two modes a desktop window can actually run in - full stack and thin
client. The server is set up with flags or environment variables (`core.wizard`).
"""

import asyncio
import logging
import secrets
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import flet as ft

from chronicler.core.config import Mode, Settings
from chronicler.core.wizard import LANGUAGE_NAMES, default_workspace_path, supported_languages
from chronicler.desktop.picking import FilePickerFlow, attach_picker, detach_picker
from chronicler.desktop.theme import theme_colors
from chronicler.i18n import set_locale, t

logger = logging.getLogger(__name__)


CARD_WIDTH = 560

Check = Callable[[Settings], Awaitable[str | None]]
"""
Tries settings before they are saved. None accepts them; a text is shown on the step, and an
empty one only returns to it.
"""


def server_address(typed: str) -> str:
    """What was typed as a URL: an address without `http://` is what people copy or type."""
    typed = typed.strip().rstrip("/")
    return typed if not typed or "://" in typed else f"http://{typed}"


class FletSetupWizard:
    """
    Collects the settings a desktop run needs, one step at a time, and saves them.

    `run()` returns only once the user has finished, so the caller can treat it as "config
    now exists" and carry on building the runtime.

    With `changing` it starts at the mode, can be cancelled, and leaves the language and this
    computer's own key alone. What belongs to the mode that is not chosen is always kept.
    """

    def __init__(
        self,
        page: ft.Page,
        settings: Settings,
        check: Check | None = None,
        changing: bool = False,
    ):
        self.page = page
        self.settings = settings
        self.check = check
        self.changing = changing
        self.colors = theme_colors(settings.dark_mode)
        self.file_picker: ft.FilePicker | None = None
        self.picker = FilePickerFlow(lambda: self.file_picker, self.show_snackbar)

        self.language = settings.ui.locale or supported_languages()[0]
        self.mode: Mode = Mode.FULL_STACK
        self.workspace_path: Path | None = settings.workspace_path
        self.server_url = settings.server_url or ""
        self.api_key: str | None = settings.api_key
        # `api_key` is only the server's when it came from the environment, see `key_for_server`.
        thin = settings.desktop_mode is Mode.THIN_CLIENT
        self.server_api_key = (settings.key_for_server if thin else settings.server_api_key) or ""
        self._key_before = self.server_api_key

        self._root = ft.Container(
            expand=True,
            bgcolor=self.colors.surface,
            padding=32,
            # A column that scrolls is as wide as its content, and would sit on the left.
            alignment=ft.Alignment.CENTER,
        )
        self._done: asyncio.Future[bool] | None = None

    # -- lifecycle ------------------------------------------------------------

    async def run(self) -> bool:
        """Shows the wizard. False when the user cancelled, which only `changing` offers."""
        done: asyncio.Future[bool] = asyncio.get_running_loop().create_future()
        self._done = done

        self.apply_theme()
        self._ensure_picker()
        if self.changing:
            self.show_mode()
        else:
            self.show_language()
        self.page.add(self._root)

        return await done

    def apply_theme(self) -> None:
        """
        Material's own widgets - the dropdown, the text fields, the buttons - follow
        `page.theme_mode` rather than the colours painted here. Left at its default the page
        follows the OS, so a dark workspace on a light desktop drew dark-on-dark inside the
        card. DesktopApp does the same thing once it takes over.
        """
        dark = self.settings.dark_mode
        self.page.theme_mode = ft.ThemeMode.DARK if dark else ft.ThemeMode.LIGHT
        self.page.bgcolor = self.colors.surface

    def _ensure_picker(self) -> None:
        """The workspace step needs a native folder dialog; it lives in `page.services`."""
        self.file_picker = attach_picker(self.page, self.file_picker)

    def _release_picker(self) -> None:
        """The views that come next register pickers of their own; this one is done."""
        detach_picker(self.page, self.file_picker)

    def show_snackbar(self, message: str) -> None:
        self.page.show_dialog(ft.SnackBar(ft.Text(message)))

    def _end(self, finished: bool) -> None:
        """Releases `run()`."""
        self._release_picker()
        if self._done is not None and not self._done.done():
            self._done.set_result(finished)

    def _choices(self) -> dict[str, Any]:
        """The settings this run changes."""
        if self.mode is Mode.THIN_CLIENT:
            choices: dict[str, Any] = {"mode": self.mode, "server_url": self.server_url}
            # A key that was filled in here may come from the environment: that is not saved.
            if self.server_api_key != self._key_before:
                choices["server_api_key"] = self.server_api_key
            return choices
        choices = {"mode": self.mode, "workspace_path": self.workspace_path}
        if not self.changing:
            choices["api_key"] = self.api_key
        return choices

    async def _finish(self) -> None:
        """Tries what was collected, writes it to the config file and releases `run()`."""
        if not self.changing:
            self.settings.ui.locale = self.language
            self.settings.transcription.language = self.language
        choices = self._choices()

        if self.check is not None:
            self.show_checking()
            try:
                refusal = await self.check(self.settings.model_copy(update=choices))
            except Exception as error:
                # Whatever went wrong, the step has to come back: this screen has no buttons.
                logger.exception("Trying the settings failed")
                refusal = str(error) or type(error).__name__
            if refusal is not None:
                self._show_details(refusal)
                return

        before = {name: getattr(self.settings, name) for name in choices}
        try:
            self._apply(choices)
            config_file = self.settings.save()
        except OSError as error:
            logger.exception("Could not save the configuration")
            self._apply(before)
            self._show_details(t("wizard.saving.failed", error=error))
            return
        logger.info(f"Setup wizard saved the configuration to {config_file}")

        self.show_saving(config_file)
        self._end(True)

    def _apply(self, values: dict[str, Any]) -> None:
        for name, value in values.items():
            setattr(self.settings, name, value)

    def _show_details(self, refusal: str) -> None:
        """Back to the step where what was refused can be corrected."""
        if self.mode is Mode.FULL_STACK:
            self.show_workspace(refusal)
        else:
            self.show_server(refusal)

    def _refusal(self, message: str) -> list[ft.Control]:
        return [ft.Text(message, color=ft.Colors.ERROR)] if message else []

    # -- frame ----------------------------------------------------------------

    def _render(
        self,
        step: int,
        title: str,
        description: str,
        body: list[ft.Control],
        actions: list[ft.Control],
    ) -> None:
        """
        Repaints the whole screen, header included.

        Everything is rebuilt from `t()` on every step rather than updated in place, so the
        language step relabels the wizard around it the moment it is answered.
        """
        self._root.content = ft.Column(
            [
                ft.Text(
                    t("wizard.changing.title") if self.changing else t("wizard.title"),
                    size=30,
                    weight=ft.FontWeight.BOLD,
                    color=self.colors.text,
                ),
                ft.Text(
                    t("wizard.changing.subtitle") if self.changing else t("wizard.subtitle"),
                    color=self.colors.muted,
                ),
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Text(
                                t("wizard.step", number=step, total=self._total_steps()),
                                size=12,
                                color=self.colors.muted,
                            ),
                            ft.Text(
                                title, size=20, weight=ft.FontWeight.BOLD, color=self.colors.text
                            ),
                            ft.Text(description, color=self.colors.muted),
                            ft.Divider(height=16, color=self.colors.border),
                            *body,
                        ],
                        spacing=12,
                        tight=True,
                    ),
                    bgcolor=self.colors.card,
                    border=ft.Border.all(1, self.colors.border),
                    border_radius=12,
                    padding=24,
                    width=CARD_WIDTH,
                ),
                ft.Row(
                    actions,
                    alignment=ft.MainAxisAlignment.END,
                    width=CARD_WIDTH,
                    spacing=8,
                ),
            ],
            spacing=16,
            expand=True,
            scroll=ft.ScrollMode.AUTO,
            alignment=ft.MainAxisAlignment.CENTER,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
        )
        self.page.update()

    def _total_steps(self) -> int:
        """Thin client asks for a server instead of a workspace *and* a key, so it is shorter."""
        if self.changing:
            return 2
        return 4 if self.mode is Mode.FULL_STACK else 3

    def _back(self, target) -> ft.Control:
        return ft.TextButton(t("wizard.back"), on_click=lambda _event: target())

    # -- step 1: language -----------------------------------------------------

    def show_language(self) -> None:
        field = ft.Dropdown(
            label=t("wizard.language.label"),
            value=self.language,
            options=[
                ft.DropdownOption(key=code, text=LANGUAGE_NAMES[code])
                for code in supported_languages()
            ],
            width=280,
        )

        def confirm(_event) -> None:
            self.language = field.value or self.language
            set_locale(self.language)
            self.show_mode()

        self._render(
            1,
            t("wizard.language.title"),
            t("wizard.language.description"),
            [field],
            [ft.FilledButton(t("wizard.next"), on_click=confirm)],
        )

    # -- step 2: mode ---------------------------------------------------------

    def show_mode(self) -> None:
        def choose(mode: Mode):
            def handler(_event) -> None:
                self.mode = mode
                self.show_workspace() if mode is Mode.FULL_STACK else self.show_server()

            return handler

        self._render(
            1 if self.changing else 2,
            t("wizard.mode.title"),
            t("wizard.changing.not_moved") if self.changing else t("wizard.mode.description"),
            [
                self._choice_card(
                    ft.Icons.COMPUTER,
                    t("wizard.mode.full_stack"),
                    t("wizard.mode.full_stack_description"),
                    choose(Mode.FULL_STACK),
                ),
                self._choice_card(
                    ft.Icons.CLOUD_OUTLINED,
                    t("wizard.mode.thin_client"),
                    t("wizard.mode.thin_client_description"),
                    choose(Mode.THIN_CLIENT),
                ),
                ft.Text(t("wizard.mode.server_note"), size=12, color=self.colors.muted),
            ],
            [
                ft.TextButton(t("common.cancel"), on_click=lambda _event: self._end(False))
                if self.changing
                else self._back(self.show_language)
            ],
        )

    def _choice_card(self, icon: ft.IconData, title: str, description: str, on_click) -> ft.Control:
        return ft.Container(
            content=ft.Row(
                [
                    ft.Icon(icon, color=self.colors.accent),
                    ft.Column(
                        [
                            ft.Text(title, weight=ft.FontWeight.BOLD, color=self.colors.text),
                            ft.Text(description, size=12, color=self.colors.muted),
                        ],
                        spacing=2,
                        tight=True,
                        expand=True,
                    ),
                    ft.Icon(ft.Icons.CHEVRON_RIGHT, color=self.colors.muted),
                ],
                spacing=12,
            ),
            border=ft.Border.all(1, self.colors.border),
            border_radius=8,
            padding=16,
            on_click=on_click,
            ink=True,
        )

    # -- step 3a: workspace ---------------------------------------------------

    def show_workspace(self, refusal: str = "") -> None:
        field = ft.TextField(
            label=t("wizard.workspace.label"),
            value=str(self.workspace_path or default_workspace_path()),
            expand=True,
        )

        async def browse(_event) -> None:
            chosen = await self.picker.pick_directory(t("wizard.workspace.picker_title"))
            if chosen:
                field.value = chosen
                field.error = None
                self.page.update()

        async def confirm(_event) -> None:
            chosen = (field.value or "").strip()
            if not chosen:
                field.error = t("wizard.workspace.required")
                self.page.update()
                return
            candidate = self._usable_folder(chosen)
            if candidate is None:
                field.error = t("wizard.workspace.not_writable")
                self.page.update()
                return
            self.workspace_path = candidate
            if self.changing:
                await self._finish()
            else:
                self.show_api_key()

        self._render(
            2 if self.changing else 3,
            t("wizard.workspace.title"),
            t("wizard.workspace.description"),
            [
                ft.Row(
                    [
                        field,
                        ft.OutlinedButton(
                            t("wizard.workspace.browse"),
                            icon=ft.Icons.FOLDER_OPEN,
                            on_click=browse,
                        ),
                    ],
                    spacing=8,
                ),
                *self._refusal(refusal),
            ],
            [
                self._back(self.show_mode),
                ft.FilledButton(
                    t("wizard.finish") if self.changing else t("wizard.next"), on_click=confirm
                ),
            ],
        )

    def _usable_folder(self, chosen: str) -> Path | None:
        """
        A folder that does not exist yet is created when it is opened. One that exists has to
        take a file now, so the refusal names the folder and not the whole setup.
        """
        folder = Path(chosen).expanduser().resolve()
        probe = self.settings.model_copy(update={"workspace_path": folder})
        return None if folder.exists() and not probe.is_workspace_valid() else folder

    # -- step 4a: api key -----------------------------------------------------

    def show_api_key(self) -> None:
        field = ft.TextField(
            label=t("wizard.api_key.label"),
            value=self.api_key or secrets.token_urlsafe(32),
            password=True,
            can_reveal_password=True,
            expand=True,
        )

        def regenerate(_event) -> None:
            field.value = secrets.token_urlsafe(32)
            self.page.update()

        async def skip(_event) -> None:
            self.api_key = None
            await self._finish()

        async def confirm(_event) -> None:
            self.api_key = (field.value or "").strip() or None
            await self._finish()

        self._render(
            4,
            t("wizard.api_key.title"),
            t("wizard.api_key.description"),
            [
                ft.Row([field], spacing=8),
                ft.OutlinedButton(
                    t("wizard.api_key.generate"),
                    icon=ft.Icons.REFRESH,
                    on_click=regenerate,
                ),
            ],
            [
                self._back(self.show_workspace),
                ft.TextButton(t("wizard.api_key.skip"), on_click=skip),
                ft.FilledButton(t("wizard.finish"), on_click=confirm),
            ],
        )

    # -- step 3b: remote server -----------------------------------------------

    def show_server(self, refusal: str = "") -> None:
        """
        The thin-client branch, where both fields are required.

        Unlike the full-stack step the key cannot be generated here: it has to match one the
        server operator already set, and a made-up key would 403 every request instead.

        Flet 0.86 spells validation differently per control - a TextField carries `error`, a
        Dropdown carries `error_text`. See docs/desktop.md.
        """
        url_field = ft.TextField(
            label=t("wizard.server.url_label"),
            hint_text=t("wizard.server.url_hint"),
            value=self.server_url,
        )
        key_field = ft.TextField(
            label=t("wizard.server.key_label"),
            value=self.server_api_key,
            password=True,
            can_reveal_password=True,
        )

        async def confirm(_event) -> None:
            url = server_address(url_field.value or "")
            key = (key_field.value or "").strip()
            url_field.error = None if url else t("wizard.server.url_required")
            key_field.error = None if key else t("wizard.server.key_required")
            if not url or not key:
                self.page.update()
                return

            self.server_url = url
            self.server_api_key = key
            await self._finish()

        self._render(
            2 if self.changing else 3,
            t("wizard.server.title"),
            t("wizard.server.description"),
            [
                url_field,
                key_field,
                ft.Text(t("wizard.server.key_description"), size=12, color=self.colors.muted),
                *self._refusal(refusal),
            ],
            [
                self._back(self.show_mode),
                ft.FilledButton(t("wizard.finish"), on_click=confirm),
            ],
        )

    # -- done -----------------------------------------------------------------

    def show_checking(self) -> None:
        """In the way of a second click while a server or a workspace is tried."""
        self._render(
            self._total_steps(),
            t("wizard.checking.title"),
            self.server_url if self.mode is Mode.THIN_CLIENT else str(self.workspace_path),
            [ft.ProgressRing(width=24, height=24)],
            [],
        )

    def show_saving(self, config_file: Path) -> None:
        """
        Stays on screen while the caller opens the databases or reaches the server, so the
        window is never blank between the last click and the app appearing.
        """
        self._render(
            self._total_steps(),
            t("wizard.saving.title"),
            t("wizard.saving.saved", path=config_file),
            [ft.ProgressRing(width=24, height=24)],
            [],
        )

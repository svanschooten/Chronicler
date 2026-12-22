"""The optional components on the settings page: what is installed, and a button to add it."""

from collections.abc import Callable

import flet as ft

from chronicler.core import extras
from chronicler.core.config import Settings
from chronicler.desktop.component_installs import ComponentInstalls, State, Status
from chronicler.desktop.dialogs import await_dialog
from chronicler.desktop.theme import ThemeColors
from chronicler.desktop.widgets import repaint
from chronicler.i18n import t


class ComponentList(ft.Column):
    def __init__(
        self,
        settings: Settings,
        installs: ComponentInstalls,
        colors: ThemeColors,
        card: Callable[..., ft.Container],
    ):
        self.settings = settings
        self.installs = installs
        self.colors = colors
        self.card = card
        self._stop_listening: Callable[[], None] | None = None
        super().__init__(spacing=16, controls=self._rows())

    def _rows(self) -> list[ft.Control]:
        return [self._row(name, self.installs.status(name)) for name in self.installs.names]

    def _row(self, name: str, status: Status) -> ft.Container:
        extra = extras.get_extra(name)
        details: list[ft.Control] = [
            ft.Text(f"{extra.purpose} · {extras.download_estimate(name)}", color=self.colors.muted)
        ]
        if status.error:
            details.append(ft.Text(status.error, size=12, color=ft.Colors.RED_400, selectable=True))
        if status.lacks_library:
            details.append(self._command(t("extras.system_library"), extra.apt_hint))

        action: ft.Control
        if status.state is not State.MISSING:
            action = ft.Text(
                t(f"settings.extras.{status.state.name.lower()}"), color=self.colors.muted
            )
        elif extras.is_installable(name):
            action = ft.FilledButton(t("extras.install"), data=name, on_click=self._install_clicked)
        else:
            details.append(
                self._command(t("settings.extras.by_hand"), extras.install_command_text(name))
            )
            action = ft.Container()

        return self.card(
            t(f"extras.names.{name}"),
            "",
            action,
            description_control=ft.Column(details, spacing=2),
        )

    def _command(self, intro: str, command: str) -> ft.Column:
        return ft.Column(
            [
                ft.Text(intro, size=12, color=self.colors.muted),
                ft.Text(command, size=12, font_family="monospace", selectable=True),
            ],
            spacing=2,
        )

    async def _install_clicked(self, e) -> None:
        name = e.control.data
        if self.settings.extras.auto_install or await self._confirmed(name):
            self.installs.start(name)

    async def _confirmed(self, name: str) -> bool:
        body: list[ft.Control] = [
            ft.Text(t("settings.extras.confirm", size=extras.download_estimate(name)))
        ]
        if name == "transcription":
            note = extras.get_extra(name).note
            body.append(ft.Text(note, size=12, color=self.colors.muted))

        def build(on_choice) -> ft.AlertDialog:
            return ft.AlertDialog(
                title=ft.Text(t("settings.extras.confirm_title", name=t(f"extras.names.{name}"))),
                content=ft.Column(body, tight=True, width=440),
                actions=[
                    ft.TextButton(t("extras.not_now"), on_click=on_choice(lambda: False)),
                    ft.FilledButton(t("extras.install"), on_click=on_choice(lambda: True)),
                ],
            )

        return bool(await await_dialog(self.page, build))

    def _changed(self) -> None:
        self.controls = self._rows()
        repaint(self)

    def did_mount(self):
        self._stop_listening = self.installs.listen(self._changed)
        self._changed()
        self.page.run_task(self.installs.check)

    def will_unmount(self):
        if self._stop_listening is not None:
            self._stop_listening()
            self._stop_listening = None

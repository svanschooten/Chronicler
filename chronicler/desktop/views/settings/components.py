"""The optional components on the settings page: what is installed, and buttons to change it."""

from collections.abc import Callable

import flet as ft

from chronicler.core import extras
from chronicler.core.config import Settings
from chronicler.desktop.component_installs import ComponentInstalls, State, Status
from chronicler.desktop.dialogs import await_dialog
from chronicler.desktop.theme import ThemeColors
from chronicler.desktop.widgets import repaint
from chronicler.i18n import t


async def install_confirmed(page: ft.Page, name: str, colors: ThemeColors) -> bool:
    """Asks before a download, with its size."""
    body: list[ft.Control] = [
        ft.Text(t("settings.extras.confirm", size=extras.download_estimate(name)))
    ]
    if name == "transcription":
        note = extras.get_extra(name).note
        body.append(ft.Text(note, size=12, color=colors.muted))

    title = t("settings.extras.confirm_title", name=t(f"extras.names.{name}"))
    return await _confirmed(page, title, body, t("extras.not_now"), t("extras.install"))


async def _confirmed(page: ft.Page, title: str, body: list[ft.Control], no: str, yes: str) -> bool:
    def build(on_choice) -> ft.AlertDialog:
        return ft.AlertDialog(
            title=ft.Text(title),
            content=ft.Column(body, tight=True, width=440),
            actions=[
                ft.TextButton(no, on_click=on_choice(lambda: False)),
                ft.FilledButton(yes, on_click=on_choice(lambda: True)),
            ],
        )

    return bool(await await_dialog(page, build))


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
            action = self._state(name, status.state)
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

    def _state(self, name: str, state: State) -> ft.Row:
        shown: list[ft.Control] = [
            ft.Text(t(f"settings.extras.{state.name.lower()}"), color=self.colors.muted)
        ]
        if state is State.OUTDATED:
            shown.append(
                ft.FilledButton(
                    t("settings.extras.update"), data=name, on_click=self._update_clicked
                )
            )
        present = state in (State.INSTALLED, State.OUTDATED, State.UPDATED)
        if present and extras.is_component(name):
            shown.append(
                ft.TextButton(t("settings.extras.remove"), data=name, on_click=self._remove_clicked)
            )
        if state is State.REMOVED:
            shown.append(
                ft.TextButton(t("settings.extras.undo"), data=name, on_click=self._undo_clicked)
            )
        return ft.Row(shown, tight=True)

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
        if self.settings.extras.auto_install or await install_confirmed(
            self.page, name, self.colors
        ):
            self.installs.start(name)

    async def _update_clicked(self, e) -> None:
        if self.settings.extras.auto_install or await self._update_confirmed():
            self.installs.start(e.control.data)

    async def _update_confirmed(self) -> bool:
        size = sum(
            extras.get_extra(name).download_mb
            for name in self.installs.names
            if self.installs.status(name).state is State.OUTDATED
        )
        body: list[ft.Control] = [ft.Text(t("settings.extras.update_confirm", size=f"~{size} MB"))]
        title = t("settings.extras.update_title")
        return await _confirmed(
            self.page, title, body, t("extras.not_now"), t("settings.extras.update")
        )

    async def _remove_clicked(self, e) -> None:
        name = e.control.data
        title = t("settings.extras.remove_title", name=t(f"extras.names.{name}"))
        body: list[ft.Control] = [ft.Text(t("settings.extras.remove_confirm"))]
        if await _confirmed(
            self.page, title, body, t("common.cancel"), t("settings.extras.remove")
        ):
            self.installs.remove(name)

    async def _undo_clicked(self, e) -> None:
        self.installs.start(e.control.data)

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

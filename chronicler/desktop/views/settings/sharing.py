"""The switch that shares the workspace, and what the other computer has to be told."""

import asyncio
import logging
from collections.abc import Callable

import flet as ft

from chronicler.core import extras
from chronicler.desktop.component_installs import ComponentInstalls
from chronicler.desktop.dialogs import confirm
from chronicler.desktop.sharing import WorkspaceSharing
from chronicler.desktop.theme import ThemeColors
from chronicler.desktop.views.settings.components import install_confirmed
from chronicler.desktop.widgets import repaint
from chronicler.i18n import t

logger = logging.getLogger(__name__)

SERVER = "server"


class SharingCard(ft.Column):
    def __init__(
        self,
        sharing: WorkspaceSharing,
        installs: ComponentInstalls | None,
        colors: ThemeColors,
        card: Callable[..., ft.Container],
        notify: Callable[[str], None],
    ):
        self.sharing = sharing
        self.installs = installs
        self.colors = colors
        self.card = card
        self.notify = notify
        self._working = False
        self._stop_listening: Callable[[], None] | None = None
        super().__init__(spacing=16, controls=self._rows())

    def _rows(self) -> list[ft.Control]:
        action: ft.Control = ft.Switch(value=self.sharing.running, on_change=self._toggled)
        if self._working:
            action = ft.ProgressRing(width=24, height=24)
        rows: list[ft.Control] = [
            self.card(
                t("settings.sharing.title"),
                "",
                action,
                description_control=ft.Column(
                    [
                        ft.Text(t("settings.sharing.description"), color=self.colors.muted),
                        ft.Text(t("settings.sharing.warning"), size=12, color=self.colors.muted),
                    ],
                    spacing=4,
                ),
            )
        ]
        if self.sharing.running:
            rows.append(self._details())
        elif self.sharing.wanted and not self._working:
            # The switch is off already, so it cannot stop the next start from sharing.
            rows.append(
                self.card(
                    t("settings.sharing.not_now"),
                    t("settings.sharing.not_now_description"),
                    ft.TextButton(t("settings.sharing.forget"), on_click=self._forget_clicked),
                )
            )
        return rows

    def _details(self) -> ft.Container:
        """What to enter on the other computer."""
        sharing = self.sharing
        address = sharing.address
        shown: ft.Control
        if address is None:
            shown = ft.Text(t("settings.sharing.no_network"), color=self.colors.muted)
        elif len(sharing.addresses) == 1:
            shown = ft.Text(sharing.url_for(address), selectable=True, color=self.colors.text)
        else:
            shown = ft.Dropdown(
                value=address,
                options=[
                    ft.DropdownOption(key=other, text=sharing.url_for(other))
                    for other in sharing.addresses
                ],
                on_select=self._address_picked,
                width=320,
            )
        lines: list[ft.Control] = [
            ft.Text(t("settings.sharing.enter_there"), color=self.colors.muted),
            self._line(t("wizard.server.url_label"), shown, self._copy_address),
            self._line(
                t("wizard.server.key_label"),
                ft.TextField(
                    value=sharing.settings.api_key or "",
                    read_only=True,
                    password=True,
                    can_reveal_password=True,
                    width=420,
                ),
                self._copy_key,
            ),
            ft.Row(
                [ft.TextButton(t("settings.sharing.new_key"), on_click=self._new_key_clicked)],
                alignment=ft.MainAxisAlignment.END,
            ),
        ]
        if len(sharing.addresses) > 1:
            lines.insert(
                2, ft.Text(t("settings.sharing.several"), size=12, color=self.colors.muted)
            )
        return ft.Container(
            bgcolor=self.colors.card,
            padding=ft.Padding.all(18),
            border=ft.Border.all(1, self.colors.border),
            border_radius=12,
            content=ft.Column(lines, spacing=12),
        )

    def _line(self, label: str, value: ft.Control, copy) -> ft.Row:
        return ft.Row(
            [
                ft.Text(label, width=130, color=self.colors.text),
                value,
                ft.IconButton(
                    icon=ft.Icons.CONTENT_COPY,
                    icon_color=self.colors.muted,
                    tooltip=t("settings.sharing.copy"),
                    on_click=copy,
                ),
            ],
            wrap=True,
            vertical_alignment=ft.CrossAxisAlignment.CENTER,
        )

    # -- handlers -------------------------------------------------------------

    async def _toggled(self, e) -> None:
        if self._working:
            return
        wanted = e.control.value
        self._working = True
        self._changed()
        try:
            if not wanted:
                await self.sharing.stop()
                self.sharing.remember(False)
            elif await self._component_ready():
                await self.sharing.start()
                self.sharing.remember(True)
        except Exception as error:
            logger.exception("Could not share the workspace")
            self.notify(t("settings.sharing.failed", error=error))
        finally:
            self._working = False
            self._changed()

    async def _forget_clicked(self, _event) -> None:
        try:
            self.sharing.remember(False)
        except OSError as error:
            self.notify(t("settings.save_failed", error=error))
            return
        # The start may just be sharing it again.
        await self.sharing.stop()
        self._changed()

    async def _component_ready(self) -> bool:
        """Whether the server component is there, or was installed after asking."""
        # In a thread: this really imports it, which can take seconds.
        if await asyncio.to_thread(extras.is_available, SERVER):
            return True
        if self.installs is None or not extras.is_installable(SERVER):
            self.notify(extras.unavailable_message(SERVER))
            return False
        if self.installs.settings.extras.auto_install or await install_confirmed(
            self.page, SERVER, self.colors
        ):
            await self.installs.start(SERVER)
            # A failed install has already said so.
            return await asyncio.to_thread(extras.is_available, SERVER)
        return False

    async def _address_picked(self, e) -> None:
        self.sharing.settings.server.share_address = e.control.value
        try:
            self.sharing.settings.save()
        except OSError as error:
            self.notify(t("settings.save_failed", error=error))

    async def _copy_address(self, _event) -> None:
        if self.sharing.address is not None:
            await self._copy(self.sharing.url_for(self.sharing.address))

    async def _copy_key(self, _event) -> None:
        await self._copy(self.sharing.settings.api_key or "")

    async def _copy(self, text: str) -> None:
        try:
            await self.page.clipboard.set(text)
        except Exception as error:
            logger.warning("Could not copy", exc_info=True)
            self.notify(t("settings.sharing.copy_failed", error=error))
            return
        self.notify(t("settings.sharing.copied"))

    async def _new_key_clicked(self, _event) -> None:
        if self.sharing.key_is_fixed:
            self.notify(t("settings.sharing.key_is_fixed"))
            return
        if not await confirm(
            self.page,
            t("settings.sharing.new_key"),
            t("settings.sharing.new_key_confirm"),
            t("settings.sharing.new_key"),
        ):
            return
        try:
            self.sharing.new_key()
        except OSError as error:
            self.notify(t("settings.save_failed", error=error))

    # -- lifecycle ------------------------------------------------------------

    def _changed(self) -> None:
        self.controls = self._rows()
        repaint(self)

    def did_mount(self):
        self._stop_listening = self.sharing.listen(self._changed)
        if self.sharing.running:
            self.page.run_task(self.sharing.refresh_addresses)

    def will_unmount(self):
        if self._stop_listening is not None:
            self._stop_listening()
            self._stop_listening = None

"""The focused reader: the whole transcript in a dialog. See docs/transcript-editing.md."""

import flet as ft

from chronicler.desktop.dialogs import await_dialog
from chronicler.desktop.theme import ThemeColors
from chronicler.desktop.views.transcript.style import TRANSCRIPT_STYLE
from chronicler.i18n import t

READER_INSET = ft.Padding(left=40, top=24, right=40, bottom=24)
READER_MARGIN_X = 140
READER_MARGIN_Y = 200
READER_MIN_WIDTH = 480
READER_MIN_HEIGHT = 320
DEFAULT_PAGE_WIDTH = 1200
DEFAULT_PAGE_HEIGHT = 800


class TranscriptReader:
    def __init__(self, page: ft.Page, title: str, text: str, colors: ThemeColors):
        self.page = page
        self.title = title
        self.full_screen = False
        self.text_column = ft.Column(
            scroll=ft.ScrollMode.AUTO,
            controls=[
                ft.Text(
                    text or t("transcript.empty"),
                    selectable=True,
                    font_family="monospace",
                    style=TRANSCRIPT_STYLE,
                    color=colors.text,
                )
            ],
        )
        self.body = ft.Container(content=self.text_column)
        self.button = ft.IconButton(icon_color=colors.muted, on_click=self.full_screen_clicked)
        self.dialog: ft.AlertDialog | None = None

    async def run(self) -> None:
        """Shows the reader until it is closed, then puts the window back as it was."""
        window_was_full_screen = self.page.window.full_screen
        await await_dialog(self.page, self._build)
        self.dialog = None
        if self.page.window.full_screen != window_was_full_screen:
            self.page.window.full_screen = window_was_full_screen
            self.page.update()

    def _build(self, on_choice) -> ft.AlertDialog:
        self.dialog = ft.AlertDialog(
            title=ft.Row(
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                controls=[ft.Text(self.title, overflow=ft.TextOverflow.ELLIPSIS), self.button],
            ),
            content=self.body,
            actions=[ft.TextButton(t("common.close"), on_click=on_choice(lambda: None))],
        )
        self._lay_out()
        return self.dialog

    async def full_screen_clicked(self, _event) -> None:
        self.full_screen = not self.full_screen
        self.page.window.full_screen = self.full_screen
        self.resized()

    def resized(self) -> None:
        """
        Also called for every resize of the window: one that goes full screen reports its new
        size only later, so the size at the click is still the old one.
        """
        if self.dialog is None:
            return
        self._lay_out()
        self.page.update()

    def _lay_out(self) -> None:
        width = self.page.width or DEFAULT_PAGE_WIDTH
        height = self.page.height or DEFAULT_PAGE_HEIGHT
        full = self.full_screen
        if self.dialog is not None:
            self.dialog.inset_padding = ft.Padding.all(0) if full else READER_INSET
            self.dialog.shape = ft.RoundedRectangleBorder(radius=0) if full else None
        # The client makes the content fit between the title and the buttons, so asking for
        # the whole window fills it.
        self.body.width = width if full else max(width - READER_MARGIN_X, READER_MIN_WIDTH)
        self.body.height = height if full else max(height - READER_MARGIN_Y, READER_MIN_HEIGHT)
        # The text has lines of a fixed length, which would stick to the left of a wide screen.
        self.text_column.horizontal_alignment = (
            ft.CrossAxisAlignment.CENTER if full else ft.CrossAxisAlignment.START
        )
        self.button.icon = ft.Icons.FULLSCREEN_EXIT if full else ft.Icons.FULLSCREEN
        self.button.tooltip = t("transcript.fullscreen_exit" if full else "transcript.fullscreen")

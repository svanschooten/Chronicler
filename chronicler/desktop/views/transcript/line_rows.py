"""How the editor shows transcript lines: one row per line, and the pager between windows."""

import uuid
from collections.abc import Awaitable, Callable

import flet as ft

from chronicler.core.formatting import format_timestamp
from chronicler.core.models import TranscriptLine
from chronicler.desktop.theme import ThemeColors
from chronicler.desktop.views.transcript.style import TRANSCRIPT_STYLE
from chronicler.desktop.widgets import repaint
from chronicler.i18n import format_count, t

WINDOW_SIZE = 100
DELETE_BUTTON_SIZE = 20
OPEN_BAR_WIDTH = 2

OnClick = Callable[..., Awaitable[None]]
"""A click handler. The line's id is the clicked control's `data`."""


class LinePager(ft.Row):
    """First / previous / "Lines 101-200 of 1,686" / next / last, for the editor's window."""

    def __init__(self, colors: ThemeColors, on_page: Callable[..., Awaitable[None]]):
        # Not `on_click`: on a Row that name reads as the Row's own event.
        self.on_page = on_page
        self.first_button = self._button(ft.Icons.FIRST_PAGE, "transcript.first_lines")
        self.previous_button = self._button(ft.Icons.CHEVRON_LEFT, "transcript.previous_lines")
        self.next_button = self._button(ft.Icons.CHEVRON_RIGHT, "transcript.next_lines")
        self.last_button = self._button(ft.Icons.LAST_PAGE, "transcript.last_lines")
        self.label = ft.Text(size=12, color=colors.muted)
        super().__init__(
            visible=False,
            alignment=ft.MainAxisAlignment.CENTER,
            controls=[
                self.first_button,
                self.previous_button,
                self.label,
                self.next_button,
                self.last_button,
            ],
        )

    def _button(self, icon: ft.IconData, tooltip_key: str) -> ft.IconButton:
        return ft.IconButton(
            icon=icon,
            icon_size=18,
            tooltip=t(tooltip_key),
            on_click=self.on_page,
            data=tooltip_key,
        )

    def show(self, start: int, shown: list[TranscriptLine], total: int, timed: bool) -> None:
        """
        Only a transcript longer than one window gets a pager.

        The label gives the window's time span as well as its line numbers when the
        timings are real: the reader shows times, not line numbers, so a time is what
        someone coming from the reader knows the passage by.
        """
        self.visible = total > WINDOW_SIZE
        counts = {
            "first": format_count(start + 1),
            "last": format_count(start + len(shown)),
            "total": format_count(total),
        }
        if timed and shown:
            self.label.value = t(
                "transcript.line_window_timed",
                **counts,
                start=format_timestamp(shown[0].start_time),
                end=format_timestamp(shown[-1].end_time),
            )
        else:
            self.label.value = t("transcript.line_window", **counts)
        self.first_button.disabled = self.previous_button.disabled = start == 0
        self.next_button.disabled = self.last_button.disabled = start + WINDOW_SIZE >= total


class LineRow(ft.Container):
    """
    One transcript line, shown the way the reading view shows it: `[time] Speaker: text`
    as one wrapping text in the reader's style. The speaker and the text are spans that
    open their own control when clicked; the timestamp is not clickable. See
    docs/transcript-editing.md.
    """

    def __init__(
        self,
        line: TranscriptLine,
        colors: ThemeColors,
        on_text: OnClick,
        on_speaker: OnClick,
        on_delete: OnClick,
    ):
        self.line_id = str(line.id)
        # Not the line's id: Flet makes a rebuilt row read-only if its key was in the list
        # before, and the next change of it then takes down the app.
        self.scroll_key = str(uuid.uuid4())
        self.colors = colors
        self.on_text = on_text
        self.on_speaker = on_speaker
        self.hovered = False
        self.is_open = False
        # Kept in the layout and only faded in, so the text does not rewrap under the
        # mouse as the button appears.
        # Sized to one text line, so it does not make short rows taller than long ones.
        self.delete_button = ft.IconButton(
            icon=ft.Icons.DELETE_OUTLINE,
            icon_size=15,
            width=DELETE_BUTTON_SIZE,
            height=DELETE_BUTTON_SIZE,
            padding=0,
            style=ft.ButtonStyle(padding=0),
            icon_color=colors.muted,
            data=self.line_id,
            tooltip=t("transcript.delete_line"),
            on_click=on_delete,
            opacity=0,
        )
        self.body: ft.Control = ft.Text()
        self.layout = ft.Row(
            vertical_alignment=ft.CrossAxisAlignment.START,
            spacing=4,
            controls=[self.body, self.delete_button],
        )
        super().__init__(
            key=self.scroll_key,
            content=self.layout,
            padding=ft.Padding(left=4, top=1, right=0, bottom=1),
            border_radius=4,
            on_hover=self.hover_changed,
        )
        self.show_line(line)

    def _timestamp_span(self, line: TranscriptLine) -> ft.TextSpan:
        return ft.TextSpan(
            f"[{format_timestamp(line.start_time)}] ",
            style=ft.TextStyle(color=self.colors.muted, font_family="monospace"),
        )

    @staticmethod
    def _speaker_label(line: TranscriptLine) -> str:
        return f"{line.speaker_name or t('common.unknown')}: "

    def _text(self, spans: list[ft.TextSpan], expand: bool = True) -> ft.Text:
        return ft.Text(
            spans=spans,
            style=TRANSCRIPT_STYLE,
            color=self.colors.text,
            expand=expand,
        )

    def show_line(self, line: TranscriptLine) -> None:
        """Plain text, with the speaker and the text each clickable."""
        if line.text:
            text_span = ft.TextSpan(line.text, data=self.line_id, on_click=self.on_text)
        else:
            # An empty line still needs something to click.
            text_span = ft.TextSpan(
                t("transcript.empty_line"),
                data=self.line_id,
                style=ft.TextStyle(color=self.colors.muted, italic=True),
                on_click=self.on_text,
            )
        self.is_open = False
        self._set_body(
            self._text(
                [
                    self._timestamp_span(line),
                    ft.TextSpan(
                        self._speaker_label(line),
                        data=self.line_id,
                        on_click=self.on_speaker,
                    ),
                    text_span,
                ]
            )
        )

    def show_text_field(self, line: TranscriptLine, field: ft.TextField) -> None:
        """The time and speaker stay as they were; only the text becomes a field."""
        self.is_open = True
        self._set_body(
            ft.Row(
                expand=True,
                spacing=0,
                vertical_alignment=ft.CrossAxisAlignment.START,
                controls=[
                    self._text(
                        [self._timestamp_span(line), ft.TextSpan(self._speaker_label(line))],
                        expand=False,
                    ),
                    field,
                ],
            )
        )

    def show_speaker_picker(
        self, line: TranscriptLine, picker: ft.Dropdown, add_button: ft.TextButton
    ) -> None:
        """
        The time and text stay as they were; only the speaker becomes a picker. The
        "Add speaker" button goes at the end of the row, so its changing label does not
        move the text.
        """
        self.is_open = True
        self._set_body(
            ft.Row(
                expand=True,
                spacing=0,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
                controls=[
                    self._text([self._timestamp_span(line)], expand=False),
                    picker,
                    self._text([ft.TextSpan(f": {line.text}")]),
                    add_button,
                ],
            )
        )

    def _set_body(self, body: ft.Control) -> None:
        self.body = body
        self.layout.controls[0] = body
        self._paint_hover()

    def hover_changed(self, e) -> None:
        self.hovered = e.data is True or e.data == "true"
        self._paint_hover()
        repaint(self)

    def _paint_hover(self) -> None:
        """
        The open row also gets an accent bar on its left: its field is borderless and in
        the reader's style, so without one nothing shows that it is being edited. The bar
        is always there, transparent when closed, so opening shifts no text.
        """
        lit = self.hovered or self.is_open
        self.bgcolor = self.colors.hover if lit else None
        self.delete_button.opacity = 1 if lit else 0
        self.border = ft.Border(
            left=ft.BorderSide(
                OPEN_BAR_WIDTH,
                self.colors.accent if self.is_open else ft.Colors.TRANSPARENT,
            )
        )

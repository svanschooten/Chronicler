"""The focused reader: its size, and what its full-screen button does."""

import asyncio
from types import SimpleNamespace
from unittest.mock import MagicMock

import flet as ft
import pytest

from chronicler.desktop.theme import theme_colors
from chronicler.desktop.views.transcript.reader import (
    DEFAULT_PAGE_HEIGHT,
    DEFAULT_PAGE_WIDTH,
    READER_INSET,
    READER_MARGIN_X,
    READER_MARGIN_Y,
    READER_MIN_HEIGHT,
    READER_MIN_WIDTH,
    TranscriptReader,
)


@pytest.fixture
def page():
    page = MagicMock(spec=ft.Page)
    page.width, page.height = 1200, 800
    page.window = SimpleNamespace(full_screen=False)
    return page


async def opened(page) -> tuple[TranscriptReader, asyncio.Task]:
    reader = TranscriptReader(page, "Session 1", "Mira: Hello.", theme_colors(True))
    task = asyncio.create_task(reader.run())
    await asyncio.sleep(0)
    return reader, task


async def close(reader, task) -> None:
    reader.dialog.on_dismiss(None)
    await task


@pytest.mark.parametrize(
    ("window", "size"),
    [
        ((2400, 1400), (2400 - READER_MARGIN_X, 1400 - READER_MARGIN_Y)),
        ((400, 300), (READER_MIN_WIDTH, READER_MIN_HEIGHT)),
        (
            (None, None),
            (DEFAULT_PAGE_WIDTH - READER_MARGIN_X, DEFAULT_PAGE_HEIGHT - READER_MARGIN_Y),
        ),
    ],
)
@pytest.mark.asyncio
async def test_it_is_sized_from_the_window(page, window, size):
    page.width, page.height = window

    reader, task = await opened(page)

    assert (reader.body.width, reader.body.height) == size
    await close(reader, task)


@pytest.mark.asyncio
async def test_full_screen_fills_the_window_once_it_has_grown(page):
    """Ticket 114: the window grows after the click, and the reader kept its old size."""
    reader, task = await opened(page)

    await reader.full_screen_clicked(None)
    page.width, page.height = 2560, 1440
    reader.resized()

    assert page.window.full_screen
    assert (reader.body.width, reader.body.height) == (2560, 1440)
    assert reader.dialog.inset_padding == ft.Padding.all(0)
    assert reader.button.icon == ft.Icons.FULLSCREEN_EXIT
    await close(reader, task)


@pytest.mark.asyncio
async def test_leaving_full_screen_makes_it_a_dialog_again(page):
    reader, task = await opened(page)

    await reader.full_screen_clicked(None)
    await reader.full_screen_clicked(None)

    assert not page.window.full_screen
    assert reader.body.width == 1200 - READER_MARGIN_X
    assert reader.dialog.inset_padding == READER_INSET
    assert reader.dialog.shape is None
    await close(reader, task)


@pytest.mark.parametrize("before", [False, True])
@pytest.mark.asyncio
async def test_closing_leaves_the_window_as_it_was(page, before):
    page.window.full_screen = before
    reader, task = await opened(page)
    await reader.full_screen_clicked(None)

    await close(reader, task)

    assert page.window.full_screen is before


@pytest.mark.asyncio
async def test_a_resize_after_closing_changes_nothing(page):
    reader, task = await opened(page)
    await close(reader, task)
    page.update.reset_mock()

    reader.resized()

    page.update.assert_not_called()

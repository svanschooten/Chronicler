"""The rules for overlapping saves of one field, without a Flet control. Ticket 098."""

import asyncio

import pytest

from chronicler.core.models import TranscriptLine
from chronicler.desktop.views.transcript.line_saves import LineSaves


class Database:
    """Saves that end when the test says so, each with a stored value, None or an error."""

    def __init__(self):
        self.calls: list[asyncio.Future] = []
        self.settled: list[tuple[str, str | None]] = []
        self.saves = LineSaves(self._save, self._settled)

    async def _save(self, line, field, value):
        call = asyncio.get_running_loop().create_future()
        self.calls.append(call)
        return await call

    def _settled(self, line, field, confirmed):
        # What a row would be redrawn from.
        assert getattr(line, field) == confirmed
        self.settled.append((field, confirmed))

    async def start(self, line, value, field="text"):
        saving = self.saves.start(line, field, value)
        await asyncio.sleep(0)
        return saving


@pytest.fixture
def database():
    return Database()


@pytest.fixture
def line():
    return TranscriptLine(speaker_name="Nyx", text="Old", start_time=0.0, end_time=1.0)


@pytest.mark.asyncio
async def test_the_line_has_the_new_value_while_it_saves(database, line):
    saving = await database.start(line, "New")

    assert line.text == "New"
    assert database.settled == []

    database.calls[0].set_result("New")
    assert await saving is True
    assert database.settled == [("text", "New")]


@pytest.mark.asyncio
async def test_the_line_takes_the_spelling_that_was_stored(database, line):
    saving = await database.start(line, "vale", field="speaker_name")
    database.calls[0].set_result("Vale")

    await saving

    assert line.speaker_name == "Vale"


@pytest.mark.asyncio
async def test_a_failed_save_puts_the_old_value_back(database, line):
    saving = await database.start(line, "New")
    database.calls[0].set_result(None)

    assert await saving is False
    assert line.text == "Old"


@pytest.mark.asyncio
async def test_nothing_is_put_back_while_a_later_save_runs(database, line):
    first = await database.start(line, "One")
    second = await database.start(line, "Two")

    database.calls[0].set_result(None)
    assert await first is False
    assert line.text == "Two"
    assert database.settled == []

    database.calls[1].set_result("Two")
    assert await second is True
    assert database.settled == [("text", "Two")]


@pytest.mark.asyncio
async def test_a_later_failure_goes_back_to_the_last_value_saved(database, line):
    first = await database.start(line, "One")
    second = await database.start(line, "Two")

    database.calls[0].set_result("One")
    await first
    database.calls[1].set_result(None)
    await second

    assert line.text == "One"


@pytest.mark.asyncio
async def test_when_every_overlapping_save_fails_the_old_value_is_back(database, line):
    first = await database.start(line, "One")
    second = await database.start(line, "Two")

    for call, saving in zip(database.calls, (first, second), strict=True):
        call.set_result(None)
        await saving

    assert line.text == "Old"
    assert database.settled == [("text", "Old")]


@pytest.mark.asyncio
async def test_a_save_after_a_failed_one_settles_on_its_own_value(database, line):
    failed = await database.start(line, "One")
    database.calls[0].set_result(None)
    await failed

    saving = await database.start(line, "Two")
    database.calls[1].set_result("Two")
    await saving

    assert database.settled == [("text", "Old"), ("text", "Two")]


@pytest.mark.asyncio
async def test_two_fields_of_a_line_do_not_wait_for_each_other(database, line):
    text = await database.start(line, "New")
    speaker = await database.start(line, "Vale", field="speaker_name")

    database.calls[1].set_result(None)
    await speaker

    assert (line.text, line.speaker_name) == ("New", "Nyx")
    assert database.settled == [("speaker_name", "Nyx")]
    database.calls[0].set_result("New")
    await text


@pytest.mark.asyncio
async def test_a_cancelled_save_still_counts_as_ended(database, line):
    """Otherwise the field's next save would count it as running and never settle."""
    cancelled = await database.start(line, "One")
    cancelled.cancel()
    with pytest.raises(asyncio.CancelledError):
        await cancelled
    await asyncio.wait_for(database.saves.wait_for_all(), timeout=1)

    saving = await database.start(line, "Two")
    database.calls[1].set_result("Two")
    await saving

    assert database.settled == [("text", "Two")]


@pytest.mark.asyncio
async def test_waiting_for_all_includes_a_save_started_meanwhile(database, line):
    await database.start(line, "One")
    waiting = asyncio.create_task(database.saves.wait_for_all())
    await asyncio.sleep(0)
    await database.start(line, "Two")

    database.calls[0].set_result("One")
    for _ in range(5):
        await asyncio.sleep(0)
    assert not waiting.done()

    database.calls[1].set_result("Two")
    await asyncio.wait_for(waiting, timeout=1)

"""Keeping a transcript line right while edits of it are saved, some of them at once."""

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from chronicler.core.models import TranscriptLine

SaveField = Callable[[TranscriptLine, str, str], Awaitable[str | None]]
"""Saves one field of a line. Returns the value now stored, or None if the save failed."""

Settled = Callable[[TranscriptLine, str, str | None], None]
"""Told the value a field of a line holds, once no save of that field is running."""


@dataclass
class _Saves:
    """
    The saves still running for one field of one line, and the value the database is
    known to hold: what the last save to succeed wrote, or what the line held before
    the first of them started.
    """

    confirmed: str | None
    pending: int = 0


class LineSaves:
    """The running saves of a transcript's lines. It knows nothing of how they are shown."""

    def __init__(self, save: SaveField, settled: Settled):
        self._save = save
        self._settled = settled
        # Keyed by (field, line id). See `start`.
        self._saves: dict[tuple[str, str], _Saves] = {}
        # Every save still running, whoever started it. See `wait_for_all`.
        self._running: set[asyncio.Task[bool]] = set()

    def start(self, line: TranscriptLine, field: str, value: str) -> Awaitable[bool]:
        """
        Puts `value` on the line now, starts the save and returns it to await: whether it
        succeeded. It runs as a task, so `wait_for_all` can wait for it from another handler.

        The line takes the value before the save runs, not after. Closing a field shows
        the line's text at once, and built from the old text it would show the edit as
        lost. Paging waits for running saves (`wait_for_all`), but a row rebuilt any
        other way while a save runs is built from the line too.

        That makes a failure harder to undo: by the time one save fails, a later edit of
        the same field may have been saved, or still be running. So nothing is put back
        until the field's last running save ends, and then the line gets the value the
        database is known to hold, and `settled` is called with it.
        """
        key = (field, str(line.id))
        saves = self._saves.get(key)
        if saves is None:
            saves = self._saves[key] = _Saves(confirmed=getattr(line, field))
        saves.pending += 1
        setattr(line, field, value)
        task = asyncio.create_task(self._finish(line, field, value, saves))
        self._running.add(task)
        task.add_done_callback(self._running.discard)
        return task

    async def wait_for_all(self) -> None:
        """Waits for every running save, also those that start meanwhile."""
        while self._running:
            await asyncio.wait(set(self._running))

    async def _finish(self, line: TranscriptLine, field: str, value: str, saves: _Saves) -> bool:
        stored: str | None = None
        try:
            stored = await self._save(line, field, value)
        finally:
            # Also when the save is cancelled, or the field's next save would count this
            # one as still running and never settle.
            saves.pending -= 1
            if stored is not None:
                saves.confirmed = stored
            if saves.pending == 0:
                self._saves.pop((field, str(line.id)), None)
        if saves.pending == 0:
            setattr(line, field, saves.confirmed)
            self._settled(line, field, saves.confirmed)
        return stored is not None

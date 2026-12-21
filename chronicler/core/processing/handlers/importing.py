"""The IMPORT task handler - parse a text transcript file into a chronicle's project database."""

import asyncio
import logging
from pathlib import Path
from uuid import UUID

from chronicler.core.file_staging import is_staged_name
from chronicler.core.models import Task
from chronicler.core.processing.handlers.base import HandlerBase, ProgressCallback
from chronicler.core.processing.importers import DefaultImporter, RegexImporter
from chronicler.core.sqlite import SQLiteTranscriptRepository

logger = logging.getLogger(__name__)


class ImportHandler(HandlerBase):
    async def handle_import(self, task: Task, update_progress: ProgressCallback):
        chronicle_id = self.require_chronicle_id(task)
        data = self.task_data(task)
        file_path = self.require_field(data, "file_path", "import")
        resolved_path = self.confine_to(
            file_path, self.db_manager.get_imports_path(), "the imports directory"
        )

        logger.info(f"Importing transcript from {file_path} for chronicle {chronicle_id}")

        if await self._already_saved(task, chronicle_id):
            # Cut off after the lines were committed. The file may be gone by now.
            logger.info(f"Task {task.id} already saved its lines; not importing them again")
        else:
            await self._import_file(task, chronicle_id, resolved_path, data, update_progress)

        await self.reconcile(chronicle_id)
        await asyncio.to_thread(_delete_staged, resolved_path)

        await update_progress(100)
        logger.info(f"Transcript import finished for chronicle {chronicle_id}")

    async def _import_file(
        self,
        task: Task,
        chronicle_id: UUID,
        path: Path,
        data: dict,
        update_progress: ProgressCallback,
    ) -> None:
        content = await asyncio.to_thread(path.read_text, encoding="utf-8")

        importer = self._importer_for(data)

        append = bool(data.get("append"))

        # Parsed before the transaction opens: a slow pattern can take up to the regex time
        # limit, and holding the write lock that long makes every edit to this chronicle
        # fail with "database is locked". See docs/storage.md.
        start_offset = await self._end_of_transcript(chronicle_id) if append else 0.0
        lines = await asyncio.to_thread(importer.parse, content, start_offset=start_offset)
        logger.info(f"Parsed {len(lines)} lines from {path}")

        await update_progress(50)

        if not append and await self._has_lines(chronicle_id):
            # Overwriting drops the lines there, so keep a copy to restore from. Outside the
            # transaction: VACUUM INTO cannot run inside one.
            snapshot = await self.snapshot_before(chronicle_id, "import")
            logger.info(f"Saved the transcript before the import replaced it: {snapshot}")

        async with self.transaction(chronicle_id) as session:
            repo = SQLiteTranscriptRepository(session)
            await repo.record_result(self.result_id(task))
            if append:
                # Lines added while this parsed move the end of the timeline; times are
                # offsets from it, so they shift with it.
                end = max((line.end_time for line in await repo.get_lines()), default=0.0)
                for line in lines:
                    line.start_time += end - start_offset
                    line.end_time += end - start_offset
            else:
                await repo.delete_all_lines()

            await self.attach_speakers(repo, lines)
            await repo.add_lines(lines)

    async def _already_saved(self, task: Task, chronicle_id: UUID) -> bool:
        async with await self.project_session(chronicle_id) as session:
            return await SQLiteTranscriptRepository(session).has_result(self.result_id(task))

    async def _has_lines(self, chronicle_id: UUID) -> bool:
        async with await self.project_session(chronicle_id) as session:
            return bool(await SQLiteTranscriptRepository(session).get_lines())

    async def _end_of_transcript(self, chronicle_id: UUID) -> float:
        """Where an appended file starts on the chronicle's timeline."""
        async with await self.project_session(chronicle_id) as session:
            lines = await SQLiteTranscriptRepository(session).get_lines()
        return max((line.end_time for line in lines), default=0.0)

    @staticmethod
    def _importer_for(data: dict) -> RegexImporter | DefaultImporter:
        regex = data.get("regex")
        if not regex:
            return DefaultImporter()
        return RegexImporter(
            regex,
            data.get("speaker_group", 1),
            data.get("text_group", 2),
            data.get("timestamp_group"),
        )


def _delete_staged(path: Path) -> None:
    """
    Removes a file staged for an import that is now saved. One that cannot be removed goes
    when the workspace next opens, so it does not fail the import.
    """
    if not is_staged_name(path.name):
        return
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning(f"Could not remove the imported file {path}", exc_info=True)

"""Tests for the SUMMARIZE task handler."""

import json
from unittest.mock import patch

import httpx
import pytest

from chronicler.core.config import Settings
from chronicler.core.database_manager import DatabaseManager
from chronicler.core.models import Chronicle, Task, TaskType, TranscriptLine
from chronicler.core.processing.handlers import SummarizeHandler
from chronicler.core.services.task_service import TaskService
from chronicler.core.sqlite import (
    SQLiteChronicleRepository,
    SQLiteSummaryRepository,
    SQLiteTaskRepository,
    SQLiteTranscriptRepository,
)
from chronicler.core.worker_wiring import build_worker_manager
from tests.chronicler.core.processing.handlers.helpers import read_chronicle
from tests.services import build_services


async def _noop_progress(_progress: int) -> None:
    pass


def _settings(**llm):
    settings = Settings()
    settings.llm.provider = "openai_compatible"
    settings.llm.base_url = "http://model:8080/v1"
    settings.llm.model = llm.get("model", "qwen3")
    return settings


def _stub_model(reply="A recap of the session."):
    def handler(_request):
        return httpx.Response(
            200,
            json={
                "model": "qwen3",
                "choices": [{"message": {"content": reply}}],
                "usage": {"prompt_tokens": 12, "completion_tokens": 8},
            },
        )

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def _chronicle_with_transcript(db_manager, lines=3):
    session = db_manager.get_archive_session()
    async with session:
        chronicle = await SQLiteChronicleRepository(session).create(Chronicle(title="Session"))
        await session.commit()

    project = await db_manager.get_project_session(str(chronicle.id))
    async with project:
        repo = SQLiteTranscriptRepository(project)
        speaker = await repo.get_or_create_speaker("GM")
        await repo.add_lines(
            [
                TranscriptLine(
                    speaker_id=speaker.id,
                    speaker_name="GM",
                    text=f"Line {index}",
                    start_time=float(index),
                    end_time=float(index + 1),
                )
                for index in range(lines)
            ]
        )
        await project.commit()
    return chronicle


async def _summaries(db_manager, chronicle_id):
    session = await db_manager.get_project_session(str(chronicle_id))
    async with session:
        return await SQLiteSummaryRepository(session).list_summaries()


class TestHandleSummarize:
    @pytest.mark.asyncio
    async def test_writes_a_numbered_summary(self, tmp_path):
        db_manager = DatabaseManager(tmp_path)
        await db_manager.init_archive()
        try:
            chronicle = await _chronicle_with_transcript(db_manager)
            handlers = SummarizeHandler(db_manager, settings=_settings())

            with patch(
                "chronicler.core.llm.client.OpenAiCompatibleClient._request",
                return_value={
                    "model": "qwen3",
                    "choices": [{"message": {"content": "A recap."}}],
                    "usage": {"prompt_tokens": 12, "completion_tokens": 8},
                },
            ):
                await handlers.handle_summarize(
                    Task(type=TaskType.SUMMARIZE, chronicle_id=chronicle.id, data="{}"),
                    _noop_progress,
                )

            summaries = await _summaries(db_manager, chronicle.id)
            assert len(summaries) == 1
            assert summaries[0].number == 1
            assert summaries[0].content == "A recap."
            assert summaries[0].model == "qwen3"
            assert summaries[0].provider == "openai_compatible"
        finally:
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_a_second_run_is_numbered_two(self, tmp_path):
        db_manager = DatabaseManager(tmp_path)
        await db_manager.init_archive()
        try:
            chronicle = await _chronicle_with_transcript(db_manager)
            handlers = SummarizeHandler(db_manager, settings=_settings())
            tasks = [
                Task(type=TaskType.SUMMARIZE, chronicle_id=chronicle.id, data="{}")
                for _ in range(2)
            ]

            with patch(
                "chronicler.core.llm.client.OpenAiCompatibleClient._request",
                return_value={"choices": [{"message": {"content": "x"}}]},
            ):
                for task in tasks:
                    await handlers.handle_summarize(task, _noop_progress)

            assert [s.number for s in await _summaries(db_manager, chronicle.id)] == [1, 2]
        finally:
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_a_per_task_model_and_prompt_are_recorded(self, tmp_path):
        db_manager = DatabaseManager(tmp_path)
        await db_manager.init_archive()
        try:
            chronicle = await _chronicle_with_transcript(db_manager)
            handlers = SummarizeHandler(db_manager, settings=_settings())
            task = Task(
                type=TaskType.SUMMARIZE,
                chronicle_id=chronicle.id,
                data=json.dumps(
                    {
                        "model": "llama3",
                        "title": "Terse version",
                        "summary": {"recap_prompt": "Be extremely terse."},
                    }
                ),
            )

            captured = {}

            async def fake_request(self, method, path, **kwargs):
                captured.update(kwargs.get("json") or {})
                return {"choices": [{"message": {"content": "terse"}}]}

            with patch(
                "chronicler.core.llm.client.OpenAiCompatibleClient._request", new=fake_request
            ):
                await handlers.handle_summarize(task, _noop_progress)

            (summary,) = await _summaries(db_manager, chronicle.id)
            assert summary.title == "Terse version"
            assert summary.prompt_template == "Be extremely terse."
            assert captured["model"] == "llama3"
            assert captured["messages"][-1]["content"].startswith("Be extremely terse.")
        finally:
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_the_chronicle_is_marked_summarized(self, tmp_path):
        db_manager = DatabaseManager(tmp_path)
        await db_manager.init_archive()
        session = db_manager.get_archive_session()
        try:
            chronicle = await _chronicle_with_transcript(db_manager)
            handlers = SummarizeHandler(db_manager, settings=_settings())

            with patch(
                "chronicler.core.llm.client.OpenAiCompatibleClient._request",
                return_value={"choices": [{"message": {"content": "x"}}]},
            ):
                await handlers.handle_summarize(
                    Task(type=TaskType.SUMMARIZE, chronicle_id=chronicle.id, data="{}"),
                    _noop_progress,
                )

            updated = await read_chronicle(db_manager, chronicle.id)
            assert updated.status == "Summarized"
            assert any(tag.name == "Summarized" for tag in updated.tags)
        finally:
            await session.close()
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_an_empty_transcript_is_refused(self, tmp_path):
        db_manager = DatabaseManager(tmp_path)
        await db_manager.init_archive()
        try:
            session = db_manager.get_archive_session()
            async with session:
                chronicle = await SQLiteChronicleRepository(session).create(
                    Chronicle(title="Empty")
                )
                await session.commit()
            handlers = SummarizeHandler(db_manager, settings=_settings())

            with pytest.raises(ValueError, match="no transcript"):
                await handlers.handle_summarize(
                    Task(type=TaskType.SUMMARIZE, chronicle_id=chronicle.id, data="{}"),
                    _noop_progress,
                )
        finally:
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_an_unconfigured_provider_fails_clearly(self, tmp_path):
        db_manager = DatabaseManager(tmp_path)
        await db_manager.init_archive()
        try:
            chronicle = await _chronicle_with_transcript(db_manager)
            handlers = SummarizeHandler(db_manager, settings=Settings())

            with pytest.raises(RuntimeError, match="provider"):
                await handlers.handle_summarize(
                    Task(type=TaskType.SUMMARIZE, chronicle_id=chronicle.id, data="{}"),
                    _noop_progress,
                )
        finally:
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_summaries_are_readable_through_the_service(self, tmp_path):

        db_manager = DatabaseManager(tmp_path)
        await db_manager.init_archive()
        session = db_manager.get_archive_session()
        try:
            chronicle = await _chronicle_with_transcript(db_manager)
            repo = SQLiteChronicleRepository(session)
            handlers = SummarizeHandler(db_manager, settings=_settings())

            with patch(
                "chronicler.core.llm.client.OpenAiCompatibleClient._request",
                return_value={"choices": [{"message": {"content": "readable recap"}}]},
            ):
                await handlers.handle_summarize(
                    Task(type=TaskType.SUMMARIZE, chronicle_id=chronicle.id, data="{}"),
                    _noop_progress,
                )

            service = build_services(db_manager, repo)
            summaries = await service.summaries.list_summaries(chronicle.id)
            assert summaries[0].content == "readable recap"

            assert summaries[0].number == 1

            text = await service.exports.export_plaintext(chronicle.id)
            assert "Line 0" in text

            await service.summaries.delete_summary(chronicle.id, summaries[0].id)
            assert await service.summaries.list_summaries(chronicle.id) == []
        finally:
            await session.close()
            await db_manager.close_all()


class TestRunningTheSameTaskTwice:
    """Ticket 087: the summary is committed before the archive row is updated."""

    @pytest.mark.asyncio
    async def test_a_retry_after_the_summary_was_saved_keeps_the_one_it_has(self, tmp_path):
        db_manager = DatabaseManager(tmp_path)
        await db_manager.init_archive()
        try:
            chronicle = await _chronicle_with_transcript(db_manager)
            handlers = SummarizeHandler(db_manager, settings=_settings())
            task = Task(type=TaskType.SUMMARIZE, chronicle_id=chronicle.id, data="{}")
            with patch(
                "chronicler.core.llm.client.OpenAiCompatibleClient._request",
                return_value={"choices": [{"message": {"content": "x"}}]},
            ) as model:
                with (
                    patch.object(SummarizeHandler, "reconcile", side_effect=RuntimeError("locked")),
                    pytest.raises(RuntimeError, match="locked"),
                ):
                    await handlers.handle_summarize(task, _noop_progress)
                calls = model.call_count

                await handlers.handle_summarize(task, _noop_progress)

            assert len(await _summaries(db_manager, chronicle.id)) == 1
            assert model.call_count == calls, "the model must not run again"
            assert (await read_chronicle(db_manager, chronicle.id)).status == "Summarized"
        finally:
            await db_manager.close_all()

    @pytest.mark.asyncio
    async def test_run_again_on_a_finished_summary_writes_a_new_one(self, tmp_path):
        """Through the service and the worker, as the Tasks view does it."""
        db_manager = DatabaseManager(tmp_path)
        await db_manager.init_archive()
        try:
            chronicle = await _chronicle_with_transcript(db_manager)
            worker = build_worker_manager(db_manager, settings=_settings())
            with patch(
                "chronicler.core.llm.client.OpenAiCompatibleClient._request",
                return_value={"choices": [{"message": {"content": "x"}}]},
            ):
                async with db_manager.get_archive_session() as session:
                    task = await TaskService(SQLiteTaskRepository(session)).queue_summarize(
                        chronicle.id
                    )
                await worker.process_tasks()
                async with db_manager.get_archive_session() as session:
                    await TaskService(SQLiteTaskRepository(session)).retry_task(task.id)
                await worker.process_tasks()

            assert [s.number for s in await _summaries(db_manager, chronicle.id)] == [1, 2]
        finally:
            await db_manager.close_all()

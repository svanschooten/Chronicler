from datetime import datetime, timedelta
from typing import cast
from uuid import UUID

from sqlalchemy import CursorResult, or_, select
from sqlalchemy import delete as sa_delete
from sqlalchemy import update as sa_update
from sqlalchemy.ext.asyncio import AsyncSession

from chronicler.core.database import DBChronicle, DBTask
from chronicler.core.models import Task, TaskStatus
from chronicler.core.sqlite.patterns import LIKE_ESCAPE, contains_pattern

CANCELLED_MESSAGE = "Cancelled"

RETRY_DELAYS = (30.0, 300.0)
"""Seconds before the first retry, then the second; any later retry waits the last one."""


class SQLiteTaskRepository:
    # A class attribute, not a constructor argument: the container builds this class from
    # its constructor's type hints.
    retry_delays: tuple[float, ...] = RETRY_DELAYS

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_all(self, include_finished: bool = True, limit: int | None = None) -> list[Task]:
        """Newest first. Without `include_finished`, only PENDING and WORKING tasks."""
        query = select(DBTask).order_by(DBTask.created_at.desc())
        if not include_finished:
            query = query.where(DBTask.status.in_([TaskStatus.PENDING, TaskStatus.WORKING]))
        if limit is not None:
            query = query.limit(limit)
        result = await self.session.execute(query)
        return [Task.model_validate(t) for t in result.scalars().all()]

    async def delete_finished(self, include_failed: bool = False) -> int:
        """Deletes DONE tasks, and FAILED ones too if asked. Returns how many went."""
        finished = [TaskStatus.DONE, TaskStatus.FAILED] if include_failed else [TaskStatus.DONE]
        result = cast(
            CursorResult,
            await self.session.execute(sa_delete(DBTask).where(DBTask.status.in_(finished))),
        )
        await self.session.commit()
        return result.rowcount

    async def get_pending(self) -> list[Task]:
        result = await self.session.execute(
            select(DBTask)
            .where(DBTask.status == TaskStatus.PENDING)
            .order_by(DBTask.priority.desc(), DBTask.created_at.asc())
        )
        db_tasks = result.scalars().all()
        return [Task.model_validate(t) for t in db_tasks]

    async def get_by_id(self, task_id: UUID) -> Task | None:
        result = await self.session.execute(select(DBTask).where(DBTask.id == str(task_id)))
        db_task = result.scalar_one_or_none()
        return Task.model_validate(db_task) if db_task else None

    async def create(self, task: Task) -> Task:
        db_task = DBTask(
            id=str(task.id),
            type=task.type,
            status=task.status,
            priority=task.priority,
            progress=task.progress,
            data=task.data,
            chronicle_id=str(task.chronicle_id) if task.chronicle_id else None,
            created_at=task.created_at,
            updated_at=task.updated_at,
            attempts=task.attempts,
            max_attempts=task.max_attempts,
            not_before=task.not_before,
        )
        self.session.add(db_task)
        await self.session.commit()
        await self.session.refresh(db_task)
        return Task.model_validate(db_task)

    async def cancel(self, task_id: UUID, while_working: bool = False) -> bool:
        """
        Marks a PENDING task (and a WORKING one, if `while_working`) CANCELLED. Returns
        whether it did; a task that already finished is left alone.
        """
        cancellable = (
            [TaskStatus.PENDING, TaskStatus.WORKING] if while_working else [TaskStatus.PENDING]
        )
        result = cast(
            CursorResult,
            await self.session.execute(
                sa_update(DBTask)
                .where(DBTask.id == str(task_id), DBTask.status.in_(cancellable))
                .values(status=TaskStatus.CANCELLED, error=CANCELLED_MESSAGE, not_before=None)
            ),
        )
        await self.session.commit()
        return result.rowcount == 1

    async def return_to_queue(self, task_id: UUID) -> bool:
        """
        Puts a WORKING task back to PENDING without using an attempt. Returns whether it
        did; a task cancelled meanwhile stays CANCELLED.
        """
        result = cast(
            CursorResult,
            await self.session.execute(
                sa_update(DBTask)
                .where(DBTask.id == str(task_id), DBTask.status == TaskStatus.WORKING)
                .values(
                    status=TaskStatus.PENDING,
                    progress=0,
                    error=None,
                    claimed_by=None,
                    claimed_at=None,
                    not_before=None,
                )
            ),
        )
        await self.session.commit()
        return result.rowcount == 1

    async def claim_next(self, worker_id: str) -> Task | None:
        """
        Claims one due PENDING task (PENDING -> WORKING, stamped with worker_id/claimed_at)
        and returns it, or None if there is nothing to claim. Only one process opens a
        workspace and one coroutine runs its worker, so nothing claims concurrently.
        """
        now = datetime.now()
        db_task = (
            await self.session.execute(
                select(DBTask)
                .where(
                    DBTask.status == TaskStatus.PENDING,
                    or_(DBTask.not_before.is_(None), DBTask.not_before <= now),
                )
                .order_by(DBTask.priority.desc(), DBTask.created_at.asc())
                .limit(1)
            )
        ).scalar_one_or_none()
        if db_task is None:
            return None
        db_task.status = TaskStatus.WORKING
        db_task.claimed_by = worker_id
        db_task.claimed_at = now
        await self.session.commit()
        return Task.model_validate(db_task)

    async def mark_failed_or_retry(self, task_id: UUID, error: str) -> None:
        """Record a failed attempt."""
        result = await self.session.execute(select(DBTask).where(DBTask.id == str(task_id)))
        db_task = result.scalar_one_or_none()
        # A task cancelled while it ran must not be put back in the queue by the failure
        # that cancelling it caused.
        if db_task and db_task.status != TaskStatus.CANCELLED:
            db_task.attempts += 1
            db_task.error = error
            if db_task.attempts < db_task.max_attempts:
                db_task.status = TaskStatus.PENDING
                db_task.claimed_by = None
                db_task.claimed_at = None
                db_task.progress = 0
                # attempts was just incremented, so it is at least 1.
                step = min(max(db_task.attempts, 1), len(self.retry_delays))
                delay = self.retry_delays[step - 1]
                db_task.not_before = datetime.now() + timedelta(seconds=delay)
            else:
                db_task.status = TaskStatus.FAILED
            await self.session.commit()

    async def recover_interrupted(self, error: str) -> list[Task]:
        """
        Puts every WORKING task back in the queue, or fails it once its attempts are used
        up, recording `error`. Only safe while no worker is running. Returns the tasks.
        """
        rows = (
            (await self.session.execute(select(DBTask).where(DBTask.status == TaskStatus.WORKING)))
            .scalars()
            .all()
        )
        for row in rows:
            row.attempts += 1
            row.error = error
            row.claimed_by = None
            row.claimed_at = None
            row.progress = 0
            row.not_before = None
            if row.attempts < row.max_attempts:
                row.status = TaskStatus.PENDING
            else:
                row.status = TaskStatus.FAILED
        await self.session.commit()
        return [Task.model_validate(row) for row in rows]

    async def update_status(
        self, task_id: UUID, status: str, error: str | None = None, data: str | None = None
    ) -> None:
        """Sets the status, and with `data` replaces the payload in the same write."""
        result = await self.session.execute(select(DBTask).where(DBTask.id == str(task_id)))
        db_task = result.scalar_one_or_none()
        if db_task:
            db_task.status = status
            db_task.error = error
            if data is not None:
                db_task.data = data
            if status == TaskStatus.PENDING:
                db_task.progress = 0
                db_task.error = None
                db_task.claimed_by = None
                db_task.claimed_at = None
                db_task.not_before = None
            await self.session.commit()

    async def update_progress(self, task_id: UUID, progress: int) -> None:
        result = await self.session.execute(select(DBTask).where(DBTask.id == str(task_id)))
        db_task = result.scalar_one_or_none()
        if db_task:
            db_task.progress = progress
            await self.session.commit()

    async def search(self, query: str) -> list[Task]:
        pattern = contains_pattern(query)
        result = await self.session.execute(
            select(DBTask)
            .outerjoin(DBChronicle)
            .where(
                or_(
                    DBTask.type.ilike(pattern, escape=LIKE_ESCAPE),
                    DBChronicle.title.ilike(pattern, escape=LIKE_ESCAPE),
                )
            )
            .order_by(DBTask.created_at.desc())
        )
        db_tasks = result.scalars().all()
        return [Task.model_validate(t) for t in db_tasks]

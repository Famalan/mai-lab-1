import asyncio
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Awaitable, Callable
from uuid import uuid4

from .errors import DomainError
from .models import AnalysisReport


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class AnalysisJob:
    submission_id: str
    submission_hash: str
    analyzer_id: str
    config_hash: str
    idempotency_key: str
    analyzer_version: str
    job_id: str = field(default_factory=lambda: str(uuid4()))
    status: str = "queued"
    attempt_no: int = 1
    created_at: str = field(default_factory=now)
    started_at: str | None = None
    finished_at: str | None = None
    error_code: str | None = None
    retries: int = 0


class QueueFull(DomainError):
    def __init__(self) -> None:
        super().__init__("queue_full", "queue", "Очередь заполнена")


class SlowAdapter:
    def __init__(
        self, gate: asyncio.Event | None = None, delay: float = 0, fail: bool = False
    ) -> None:
        self.gate = gate
        self.delay = delay
        self.fail = fail
        self.active = self.peak = 0
        self.started = asyncio.Queue()

    async def __call__(self, job: AnalysisJob) -> None:
        self.active += 1
        self.peak = max(self.active, self.peak)
        self.started.put_nowait(job.job_id)
        try:
            if self.gate:
                await self.gate.wait()
            if self.delay:
                await asyncio.sleep(self.delay)
            if self.fail:
                raise ValueError
        finally:
            self.active -= 1


Operation = Callable[[AnalysisJob], Awaitable[AnalysisReport | None]]
Notify = Callable[[AnalysisJob, AnalysisReport | None], None]


class Runner:
    def __init__(
        self,
        operation: Operation,
        concurrency_limit: int = 3,
        queue_limit: int = 32,
        timeout: float = 10,
        notify: Notify = lambda j, r: None,
    ) -> None:
        if min(concurrency_limit, queue_limit, timeout) <= 0:
            raise ValueError("Лимиты должны быть положительными")
        self.operation = operation
        self.limit = concurrency_limit
        self.capacity = queue_limit
        self.timeout = timeout
        self.notify = notify
        self.pending: deque[AnalysisJob] = deque()
        self.active: dict[str, asyncio.Task] = {}
        self.workers: set[asyncio.Task] = set()
        self.closed = False

    def submit(self, job: AnalysisJob) -> None:
        if self.closed or job.status != "queued":
            raise ValueError("Постановка невозможна")
        if len(self.pending) >= self.capacity:
            raise QueueFull()
        if job.job_id in self.active or any(
            j.job_id == job.job_id for j in self.pending
        ):
            raise ValueError("Повторная постановка")
        self.pending.append(job)

    def cancel(self, job_id: str) -> bool:
        for j in self.pending:
            if j.job_id == job_id:
                self.pending.remove(j)
                j.status = "cancelled"
                j.finished_at = now()
                self._persist(j, None)
                return True
        return job_id in self.active and self.active[job_id].cancel()

    async def _execute(self, j: AnalysisJob) -> AnalysisReport | None:
        async with asyncio.timeout(self.timeout):
            return await self.operation(j)

    def _persist(self, j: AnalysisJob, result: AnalysisReport | None) -> bool:
        try:
            self.notify(j, result)
            return True
        except Exception:
            j.status = "failed"
            j.error_code = "storage_error"
            j.finished_at = now()
            try:
                self.notify(j, None)
            except Exception:
                j.error_code = "storage_unavailable"
            return False

    async def _worker(self) -> None:
        while self.pending:
            j = self.pending.popleft()
            j.status = "running"
            j.started_at = now()
            if not self._persist(j, None):
                continue
            task = asyncio.create_task(self._execute(j))
            self.active[j.job_id] = task
            result = None
            try:
                result = await task
                j.status = "succeeded"
            except asyncio.CancelledError:
                j.status = "cancelled"
                if asyncio.current_task().cancelling():
                    raise
            except TimeoutError:
                j.status = "timed_out"
                j.error_code = "timeout"
            except Exception as exc:
                j.status = "failed"
                j.error_code = (
                    exc.code if isinstance(exc, DomainError) else "adapter_error"
                )
            finally:
                del self.active[j.job_id]
                j.finished_at = now()
                self._persist(j, result)

    async def run(self) -> None:
        if self.closed or self.workers:
            raise RuntimeError("Исполнитель занят или закрыт")
        try:
            async with asyncio.TaskGroup() as group:
                for _ in range(self.limit):
                    self.workers.add(group.create_task(self._worker()))
        finally:
            self.workers.clear()
            while self.pending:
                self.cancel(self.pending[0].job_id)

    async def close(self) -> None:
        self.closed = True
        while self.pending:
            self.cancel(self.pending[0].job_id)
        for task in self.workers:
            task.cancel()
        await asyncio.gather(*self.workers, return_exceptions=True)

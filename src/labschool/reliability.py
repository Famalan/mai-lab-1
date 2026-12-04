import asyncio
import random
from collections.abc import Awaitable, Callable
from dataclasses import replace

from .errors import TransientError
from .jobs import AnalysisJob, Operation
from .models import AnalysisReport


async def retry(
    job: AnalysisJob,
    operation: Operation,
    record: Callable[[AnalysisJob], None],
    max_attempts: int = 3,
    backoff: float = 0.05,
    jitter: Callable[[], float] = random.random,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> AnalysisReport | None:
    if max_attempts < 1 or backoff < 0:
        raise ValueError("Недопустимая политика")
    for i in range(max_attempts):
        try:
            return await operation(job)
        except TransientError:
            if i + 1 == max_attempts:
                raise
            await sleep(min(5.0, backoff * 2**i) * (1 + jitter()))
            candidate = replace(
                job, attempt_no=job.attempt_no + 1, retries=job.retries + 1
            )
            record(candidate)
            job.attempt_no = candidate.attempt_no
            job.retries = candidate.retries

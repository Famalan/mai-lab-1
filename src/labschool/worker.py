import asyncio
import multiprocessing
from multiprocessing.connection import Connection

from .analysis import AnalysisService
from .errors import AnalysisError, TransientError
from .jobs import AnalysisJob
from .models import AnalysisReport, Assignment, Submission
from .registry import AnalyzerRegistry, default_registry
from .repository import InMemoryRepository
from .similarity import SimilarityAnalyzer


def registry(plugins: bool = False) -> AnalyzerRegistry:
    result = default_registry(plugins=plugins)
    result.register("similarity", SimilarityAnalyzer)
    return result


def _compute(
    pipe: Connection,
    rows: tuple[Submission, ...],
    assignment: Assignment,
    j: AnalysisJob,
    plugins: bool,
) -> None:
    with pipe:
        try:
            repo = InMemoryRepository()
            for s in rows:
                repo.add(s)
            report = AnalysisService(
                registry(plugins), repo, {assignment.assignment_id: assignment}
            ).analyze(j.submission_id, j.analyzer_id)
            pipe.send(report)
        except TransientError:
            pipe.send("unavailable")
        except Exception:
            pipe.send(None)


async def compute(
    rows: tuple[Submission, ...],
    assignment: Assignment,
    j: AnalysisJob,
    plugins: bool = False,
) -> AnalysisReport:
    ctx = multiprocessing.get_context("spawn")
    read, write = ctx.Pipe(False)
    with read, write:
        process = ctx.Process(
            target=_compute, args=(write, rows, assignment, j, plugins)
        )
        process.start()
        write.close()
        receiver = asyncio.create_task(asyncio.to_thread(read.recv))
        try:
            report = await asyncio.shield(receiver)
            if report == "unavailable":
                raise TransientError()
            if report is None:
                raise AnalysisError(j.analyzer_id, "Отказ анализатора")
            return report
        finally:
            if process.is_alive():
                process.kill()
            await asyncio.to_thread(process.join)
            await asyncio.gather(receiver, return_exceptions=True)
            process.close()

from dataclasses import asdict

from .contracts import AnalysisContext
from .jobs import AnalysisJob, Runner
from .models import AnalysisReport, Assignment
from .repository import SubmissionRepository
from .worker import compute, registry


async def batch(
    repo: SubmissionRepository,
    assignments: dict[str, Assignment],
    name: str,
    limit: int,
    capacity: int,
    timeout: float,
) -> list[dict]:
    rows = repo.all()
    adapter = registry().create(name)

    async def operation(j: AnalysisJob) -> AnalysisReport:
        return await compute(
            rows, assignments[repo.get(j.submission_id).assignment_id], j
        )

    runner = Runner(operation, limit, capacity, timeout)
    jobs = []
    try:
        for s in rows:
            ctx = AnalysisContext(assignments[s.assignment_id], repo)
            j = AnalysisJob(
                s.submission_id,
                s.content_hash,
                name,
                ctx.config_hash,
                s.submission_id,
                adapter.analyzer_version,
            )
            runner.submit(j)
            jobs.append(j)
        await runner.run()
        return [asdict(j) for j in jobs]
    finally:
        await runner.close()

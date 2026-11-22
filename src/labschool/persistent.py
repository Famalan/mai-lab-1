import argparse
import asyncio
from dataclasses import asdict
from pathlib import Path

from .contracts import AnalysisContext
from .errors import SchemaError
from .intake import IntakeService
from .jobs import AnalysisJob, Runner
from .models import AnalysisReport
from .parser import parse_assignments
from .sources import JsonlSource
from .storage import Database
from .worker import compute, registry


def configure(
    commands: argparse._SubParsersAction, analyzer: argparse.ArgumentParser
) -> None:
    analyzer.add_argument("--db", type=Path)
    analyzer.add_argument("--key")
    analyzer.add_argument("--timeout", type=float, default=10)
    submit = commands.add_parser("submit")
    submit.add_argument("file", type=Path)
    submit.add_argument("--assignments", type=Path, required=True)
    for name in ("report", "status", "recover", "submit"):
        cmd = submit if name == "submit" else commands.add_parser(name)
        cmd.add_argument("--db", type=Path, required=True)
        if name in ("report", "status"):
            cmd.add_argument("job_id")


def execute(args: argparse.Namespace) -> tuple[dict, int]:
    with Database(args.db) as db:
        if args.command == "status":
            return asdict(db.job(args.job_id)), 0
        if args.command == "report":
            return db.report(args.job_id), 0
        if args.command == "recover":
            return {"interrupted": db.recover()}, 0
        assignments = parse_assignments(args.assignments.read_bytes())
        if args.command == "submit":
            with JsonlSource(args.file) as source:
                result = IntakeService(db, assignments).import_source(source)
            return result.to_dict(), int(bool(result.errors))
        if not args.key or len(args.analyzers or []) != 1:
            raise SchemaError("key", "Нужны --key и один --analyzer")
        s = db.get(args.file)
        if not s or s.assignment_id not in assignments:
            raise SchemaError("submission_id", "Нет сдачи или задания")
        a = assignments[s.assignment_id]
        ctx = AnalysisContext(a, db)
        name = args.analyzers[0]
        analyzer = registry(args.plugins).create(name)
        j, new = db.enqueue(
            AnalysisJob(
                s.submission_id,
                s.content_hash,
                name,
                ctx.config_hash,
                args.key,
                analyzer.analyzer_version,
            )
        )
        if new:

            async def operation(job: AnalysisJob) -> AnalysisReport:
                return await compute(db.all(), a, job, args.plugins)

            runner = Runner(operation, timeout=args.timeout, notify=db.save)
            runner.submit(j)
            asyncio.run(runner.run())
        return asdict(j), int(j.status != "succeeded")

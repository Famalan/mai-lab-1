import argparse
import asyncio
import os
from dataclasses import asdict
from pathlib import Path

from .contracts import AnalysisContext
from .decisions import OUTCOMES, decide, history
from .errors import SchemaError
from .intake import IntakeService
from .jobs import AnalysisJob, Runner
from .models import AnalysisReport
from .parser import parse_assignments
from .reliability import retry
from .sources import JsonlSource
from .storage import Database
from .worker import compute, registry


def configure(
    commands: argparse._SubParsersAction, analyzer: argparse.ArgumentParser
) -> None:
    analyzer.add_argument("--db", type=Path)
    analyzer.add_argument("--key")
    analyzer.add_argument("--timeout", type=float, default=10)
    analyzer.add_argument("--max-attempts", type=int, choices=range(1, 11), default=3)
    analyzer.add_argument("--crash", choices=["before", "after"])
    submit = commands.add_parser("submit")
    submit.add_argument("file", type=Path)
    submit.add_argument("--assignments", type=Path, required=True)
    for action in ("decide", "history", "feedback"):
        cmd = commands.add_parser(action)
        cmd.add_argument("--db", type=Path, required=True)
        cmd.add_argument("job_id")
        if action == "decide":
            cmd.add_argument("--teacher", required=True)
            cmd.add_argument("--outcome", choices=OUTCOMES, required=True)
            cmd.add_argument("--rationale", default="")
        if action == "feedback":
            cmd.add_argument("--student", required=True)
    for name in ("report", "status", "recover", "submit", "diagnostics"):
        cmd = submit if name == "submit" else commands.add_parser(name)
        cmd.add_argument("--db", type=Path, required=True)
        if name in ("report", "status"):
            cmd.add_argument("job_id")


def execute(args: argparse.Namespace) -> tuple[dict, int]:
    with Database(args.db) as db:
        if args.command == "decide":
            return decide(
                db, args.job_id, args.teacher, args.outcome, args.rationale
            ), 0
        if args.command in ("history", "feedback"):
            return history(db, args.job_id, getattr(args, "student", None)), 0
        if args.command == "diagnostics":
            return db.diagnostics(), 0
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

            async def guarded(job: AnalysisJob) -> AnalysisReport | None:
                return await retry(job, operation, db.retry_event, args.max_attempts)

            def persist(job: AnalysisJob, report: AnalysisReport | None) -> None:
                if job.status == "succeeded" and args.crash == "before":
                    os._exit(81)
                db.save(job, report)
                if job.status == "succeeded" and args.crash == "after":
                    os._exit(82)

            runner = Runner(guarded, timeout=args.timeout, notify=persist)
            runner.submit(j)
            asyncio.run(runner.run())
        return asdict(j), int(j.status != "succeeded")

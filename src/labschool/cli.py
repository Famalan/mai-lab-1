import argparse
import json
from pathlib import Path

from .analysis import AnalysisService
from .errors import DomainError
from .intake import IntakeService
from .parser import parse_assignments
from .registry import default_registry
from .repository import InMemoryRepository
from .sources import JsonlSource


def _print(value: object) -> None:
    print(
        json.dumps(value, ensure_ascii=False, indent=2)
        .encode("utf-8", "backslashreplace")
        .decode()
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="labschool")
    commands = parser.add_subparsers(dest="command", required=True)
    importer = commands.add_parser("import", help="Принять JSONL-корпус")
    importer.add_argument("file", type=Path)
    importer.add_argument("--assignments", type=Path, required=True)
    analyzer = commands.add_parser(
        "analyze", help="Принять файл и запустить анализаторы"
    )
    analyzer.add_argument("file")
    analyzer.add_argument("--assignments", type=Path, required=True)
    analyzer.add_argument("--analyzer", action="append", dest="analyzers")
    analyzer.add_argument("--plugins", action="store_true")
    batch_cmd = commands.add_parser("batch")
    batch_cmd.add_argument("file", type=Path)
    batch_cmd.add_argument("--assignments", type=Path, required=True)
    batch_cmd.add_argument("--analyzer", default="length")
    batch_cmd.add_argument("--concurrency-limit", type=int, default=3)
    batch_cmd.add_argument("--queue-limit", type=int, default=32)
    batch_cmd.add_argument("--timeout", type=float, default=10)
    import sqlite3

    from .persistent import configure, execute

    configure(commands, analyzer)
    args = parser.parse_args(argv)
    try:
        if hasattr(args, "timeout") and (
            not 0 < args.timeout < float("inf")
            or min(
                getattr(args, "queue_limit", 1), getattr(args, "concurrency_limit", 1)
            )
            < 1
        ):
            parser.error("Нужны положительные конечные лимиты")
        if getattr(args, "db", None):
            result, status = execute(args)
            _print(result)
            return status
        assignments = parse_assignments(args.assignments.read_bytes())
        repository = InMemoryRepository()
        service = IntakeService(repository, assignments)
        selected = []
        if args.command == "analyze":
            registry = default_registry(plugins=args.plugins)
            if args.analyzers and "similarity" in args.analyzers:
                from .similarity import SimilarityAnalyzer

                registry.register("similarity", SimilarityAnalyzer)
            selected = args.analyzers or [
                n
                for n in registry.names()
                if not args.plugins or n not in ("broken", "offline")
            ]
            for name in selected:
                registry.create(name)
        with JsonlSource(args.file) as source:
            report = service.import_source(source)
        output = report.to_dict()
        if args.command == "analyze":
            analysis = AnalysisService(registry, repository, assignments)
            reports: list[dict[str, object]] = []
            for submission in repository.all():
                for name in selected:
                    try:
                        reports.append(
                            analysis.analyze(submission.submission_id, name).to_dict()
                        )
                    except DomainError as exc:
                        report.errors.append(
                            {"submission_id": submission.submission_id, **exc.to_dict()}
                        )
            output["reports"] = reports
        if args.command == "batch":
            import asyncio

            from .batch import batch

            output["jobs"] = asyncio.run(
                batch(
                    repository,
                    assignments,
                    args.analyzer,
                    args.concurrency_limit,
                    args.queue_limit,
                    args.timeout,
                )
            )
            for job in output["jobs"]:
                if job["status"] != "succeeded":
                    output["errors"].append(
                        {
                            "code": job["error_code"] or job["status"],
                            "field": "job_id",
                            "job_id": job["job_id"],
                            "message": job["status"],
                        }
                    )
        _print(output)
        return int(bool(output["errors"]))
    except DomainError as exc:
        _print({"accepted": [], "duplicate": [], "errors": [exc.to_dict()]})
        return 2
    except (OSError, sqlite3.Error) as exc:
        _print(
            {
                "accepted": [],
                "duplicate": [],
                "errors": [{"code": "io_error", "field": "file", "message": str(exc)}],
            }
        )
        return 2

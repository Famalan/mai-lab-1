import argparse
import json
import platform
from statistics import median
from time import perf_counter

from labschool.analyzers import LengthAnalyzer
from labschool.contracts import AnalysisContext
from labschool.intake import IntakeService
from labschool.models import Assignment
from labschool.repository import InMemoryRepository
from labschool.timing import timed


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--iterations", type=int, default=2000)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if args.iterations < 1 or args.repeats < 1:
        parser.error("Параметры должны быть положительными")
    raw = {
        "submission_id": "benchmark",
        "student_id": "synthetic",
        "assignment_id": "lab-1",
        "submitted_at": "2026-10-21T09:00:00Z",
        "text": "Строка\n\n" * 100,
        "code": "x = 1\n\n" * 100,
        "schema_version": 1,
        "template_id": None,
        "ai_declaration": {
            "used": False,
            "tool": None,
            "purpose": None,
            "verified_by_student": False,
        },
    }
    assignment = Assignment("lab-1", "Benchmark", (), "", "")
    repository = InMemoryRepository()
    intake = IntakeService(repository, {"lab-1": assignment})
    sample = intake.accept(raw).submission
    context = AnalysisContext(assignment, repository)
    analyzer = LengthAnalyzer()
    recorded = 0

    def sink(name: str, seconds: float) -> None:
        nonlocal recorded
        recorded += 1

    wrapped = timed(sink)(analyzer.analyze)
    operations = {
        "length_plain": lambda: analyzer.analyze(sample, context),
        "length_timed": lambda: wrapped(sample, context),
        "duplicate_intake": lambda: intake.accept(raw),
    }
    measured = {}
    for name, operation in operations.items():
        for _ in range(100):
            operation()
        samples = []
        for _ in range(args.repeats):
            started = perf_counter()
            for _ in range(args.iterations):
                operation()
            samples.append((perf_counter() - started) * 1_000_000 / args.iterations)
        measured[name] = {
            "median_us_per_call": median(samples),
            "samples_us_per_call": samples,
        }
    measured["timing_overhead_us"] = (
        measured["length_timed"]["median_us_per_call"]
        - measured["length_plain"]["median_us_per_call"]
    )
    print(
        json.dumps(
            {
                "python": platform.python_version(),
                "platform": platform.platform(),
                "iterations": args.iterations,
                "repeats": args.repeats,
                "nonempty_lines_per_field": 100,
                "recorded_timed_calls": recorded,
                "measurements": measured,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

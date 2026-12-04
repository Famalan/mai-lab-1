import asyncio
import json
import subprocess
import sys
from unittest import TestCase

from labschool.errors import TransientError
from labschool.reliability import retry
from labschool.storage import Database

from tests import test_storage
from tests.test_jobs import job


class Failures(TestCase):
    setUp = test_storage.Storage.setUp
    cli = test_storage.Storage.cli

    def test_crashes(self) -> None:
        a = ["--assignments", "data/assignments.json"]
        self.cli("submit", "data/submissions.jsonl", *a)
        for point, rc in [("before", 81), ("after", 82)]:
            args = ["analyze", "demo-001", *a, "--key", point, "--analyzer", "length"]
            result = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "labschool",
                    *args,
                    "--db",
                    str(self.path),
                    "--crash",
                    point,
                ],
                capture_output=True,
                timeout=10,
            )
            self.assertEqual(result.returncode, rc, result.stderr)
            self.assertEqual(
                len(self.cli("recover")["interrupted"]), int(point == "before")
            )
            j = self.cli(*args, code=int(point == "before"))
            self.assertEqual(
                j["status"], "failed" if point == "before" else "succeeded"
            )
            if point == "after":
                self.assertEqual(
                    self.cli("report", j["job_id"]), self.cli("report", j["job_id"])
                )
        with Database(self.path) as db:
            self.assertEqual(
                db.db.execute("SELECT count(*) FROM reports").fetchone()[0], 1
            )

    def test_controlled(self) -> None:
        delays = []

        async def pause(t):
            delays.append(t)

        async def adapter(j):
            if j.attempt_no < 3:
                raise TransientError()

        asyncio.run(
            retry(job(), adapter, lambda j: None, jitter=lambda: 0.5, sleep=pause)
        )
        self.assertEqual(delays, [0.05 * 1.5, 0.1 * 1.5])

    def test_plugins(self) -> None:
        from importlib.metadata import entry_points

        if "offline" not in entry_points(group="labschool.analyzers").names:
            self.skipTest("Установите wheel расширения")
        a = ["--assignments", "data/assignments.json"]
        self.cli("submit", "data/submissions.jsonl", *a)
        for name, count in [("offline", 3), ("broken", 1), ("length", 1)]:
            j = self.cli(
                "analyze",
                "demo-001",
                *a,
                "--key",
                "PRIVATE-" + name,
                "--analyzer",
                name,
                "--plugins",
                code=int(name != "length"),
            )
            self.assertEqual(j["attempt_no"], count)
        logs = self.cli("diagnostics")
        self.assertEqual(logs["retries"], 2)
        self.assertEqual(logs["statuses"], {"failed": 2, "succeeded": 1})
        for private in ["PRIVATE", "return 42", "def solve"]:
            self.assertNotIn(private, json.dumps(logs))

    def test_repeat_result(self) -> None:
        from labschool.analyzers import LengthAnalyzer
        from labschool.contracts import AnalysisContext
        from labschool.errors import SchemaError
        from labschool.jobs import AnalysisJob

        from tests.fixtures import assignments

        with Database(self.path) as db:
            db.add(self.s)
            ctx = AnalysisContext(assignments()["lab-1"], db)
            report = LengthAnalyzer().analyze(self.s, ctx)
            j = AnalysisJob(
                self.s.submission_id,
                self.s.content_hash,
                "length",
                ctx.config_hash,
                "a",
                "1.0.0",
            )
            db.enqueue(j)
            j.status = "running"
            db.save(j)
            j.status = "succeeded"
            db.save(j, report)
            db.save(j, report)
            with self.assertRaises(SchemaError):
                db.save(j, LengthAnalyzer().analyze(self.s, ctx))
            self.assertEqual(db.report(j.job_id)["report_id"], report.report_id)

    def test_retry_insert_rollback(self) -> None:
        from importlib.metadata import entry_points

        if "offline" not in entry_points(group="labschool.analyzers").names:
            self.skipTest("Установите тестовый плагин")
        a = ["--assignments", "data/assignments.json"]
        self.cli("submit", "data/submissions.jsonl", *a)
        with Database(self.path) as db:
            db.db.execute("""CREATE TRIGGER brokenretry BEFORE INSERT ON events
                WHEN json_extract(NEW.payload,'$.attempt_no')=2
                AND json_extract(NEW.payload,'$.status')='running'
                BEGIN SELECT RAISE(ABORT,'disk error'); END""")
        args = [
            "analyze",
            "demo-001",
            *a,
            "--plugins",
            "--analyzer",
            "offline",
            "--key",
            "abc",
        ]
        j = self.cli(*args, code=1)
        self.assertEqual(
            (j["status"], j["error_code"], j["attempt_no"], j["retries"]),
            ("failed", "storage_error", 1, 0),
        )
        self.assertEqual(self.cli("status", j["job_id"]), j)
        self.assertEqual(self.cli(*args, code=1), j)
        self.assertEqual(self.cli("recover")["interrupted"], [])

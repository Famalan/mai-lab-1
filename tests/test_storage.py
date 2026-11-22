import json
import sqlite3
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from labschool.analyzers import LengthAnalyzer
from labschool.contracts import AnalysisContext
from labschool.errors import ConflictError, DomainError
from labschool.jobs import AnalysisJob
from labschool.parser import parse_submission
from labschool.repository import InMemoryRepository
from labschool.storage import Database
from tests.fixtures import assignments, submission


class Storage(TestCase):
    def setUp(self) -> None:
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "state.db"
        self.s = parse_submission(submission())

    def cli(self, *args: str, code: int = 0) -> dict:
        result = subprocess.run(
            [sys.executable, "-m", "labschool", *args, "--db", str(self.path)],
            text=True,
            capture_output=True,
            timeout=15,
        )
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return json.loads(result.stdout)

    def test_contract(self) -> None:
        with Database(self.path) as db:
            for repo in [db, InMemoryRepository()]:
                self.assertTrue(repo.add(self.s)[1])
                self.assertFalse(repo.add(self.s)[1])
                with self.assertRaises(ConflictError):
                    repo.add(replace(self.s, text="other"))
                self.assertEqual(repo.get(self.s.submission_id), self.s)
                self.assertEqual(repo.all(), (self.s,))

    def test_rollback(self) -> None:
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
            db.db.execute(
                "CREATE TRIGGER broken BEFORE INSERT ON reports BEGIN SELECT RAISE(ABORT,'disk error'); END"
            )
            with self.assertRaises(sqlite3.IntegrityError):
                db.save(j, report)
            self.assertEqual(db.job(j.job_id).status, "running")
            with self.assertRaises(DomainError):
                db.report(j.job_id)
        with Database(self.path) as db:
            self.assertEqual(db.recover(), [j.job_id])
            self.assertEqual(db.job(j.job_id).error_code, "interrupted")
            self.assertEqual(
                db.enqueue(
                    AnalysisJob(
                        self.s.submission_id,
                        self.s.content_hash,
                        "length",
                        ctx.config_hash,
                        "b",
                        "1.0.0",
                    )
                )[0].attempt_no,
                2,
            )

    def test_processes(self) -> None:
        a = ["--assignments", "data/assignments.json"]
        self.cli("submit", "data/submissions.jsonl", *a)
        args = ["analyze", "demo-001", *a, "--key", "abc", "--analyzer"]
        j = self.cli(*args, "template")
        self.assertEqual(j, self.cli(*args, "template"))
        self.assertEqual(
            self.cli(*args, "length", code=2)["errors"][0]["code"], "conflict"
        )
        self.assertEqual(self.cli("status", j["job_id"])["status"], "succeeded")
        self.assertEqual(
            self.cli("report", j["job_id"])["submission_hash"], j["submission_hash"]
        )

    def test_report_binding_and_private_key(self) -> None:
        with Database(self.path) as db:
            db.add(self.s)
            ctx = AnalysisContext(assignments()["lab-1"], db)
            r = LengthAnalyzer().analyze(self.s, ctx)
            j = AnalysisJob(
                self.s.submission_id,
                self.s.content_hash,
                "length",
                ctx.config_hash,
                "private-example",
                "1.0.0",
            )
            db.enqueue(j)
            j.status = "running"
            db.save(j)
            j.status = "succeeded"
            with self.assertRaises(DomainError):
                db.save(j, replace(r, submission_id="wrong"))
            self.assertEqual(db.job(j.job_id).status, "running")
            db.save(j, r)
            with self.assertRaises(DomainError):
                db.save(j, replace(r, submission_id="wrong"))
            for (payload,) in db.db.execute("SELECT payload FROM events"):
                self.assertNotIn("private-example", payload)
                self.assertNotIn("idempotency_key", payload)

    def test_cli_storage_failure(self) -> None:
        a = ["--assignments", "data/assignments.json"]
        self.cli("submit", "data/submissions.jsonl", *a)
        with Database(self.path) as db:
            db.db.execute(
                "CREATE TRIGGER broken BEFORE INSERT ON reports BEGIN SELECT RAISE(ABORT,'disk error'); END"
            )
        result = self.cli(
            "analyze", "demo-001", *a, "--key", "key", "--analyzer", "length", code=1
        )
        self.assertEqual(
            (result["status"], result["error_code"]), ("failed", "storage_error")
        )
        self.assertEqual(self.cli("status", result["job_id"]), result)
        with Database(self.path) as db:
            self.assertEqual(
                db.db.execute("SELECT COUNT(*) FROM reports").fetchone()[0], 0
            )

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict, replace
from pathlib import Path
from typing import Iterator, Self

from .errors import ConflictError, DomainError, SchemaError
from .jobs import AnalysisJob, now
from .models import AnalysisReport, Submission
from .parser import parse_submission


class Database:
    def __init__(self, path: Path | str) -> None:
        self.db = sqlite3.connect(path, timeout=3)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS submissions(id TEXT PRIMARY KEY,payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, key TEXT UNIQUE NOT NULL, sid TEXT REFERENCES submissions(id), payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS reports(job TEXT PRIMARY KEY REFERENCES jobs(id),id TEXT UNIQUE NOT NULL,payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS decisions(id TEXT PRIMARY KEY,report TEXT REFERENCES reports(id),payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY,job TEXT REFERENCES jobs(id),payload TEXT NOT NULL);
        """)

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        self.db.close()

    @contextmanager
    def write(self) -> Iterator[None]:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            yield

    def get(self, submission_id: str) -> Submission | None:
        row = self.db.execute(
            "SELECT payload FROM submissions WHERE id=?", (submission_id,)
        ).fetchone()
        return parse_submission(row[0]) if row else None

    def all(self) -> tuple[Submission, ...]:
        return tuple(
            parse_submission(r[0])
            for r in self.db.execute("SELECT payload FROM submissions ORDER BY rowid")
        )

    def add(self, submission: Submission) -> tuple[Submission, bool]:
        with self.write():
            old = self.get(submission.submission_id)
            if old:
                if old != submission:
                    raise ConflictError(submission.submission_id)
                return old, False
            self.db.execute(
                "INSERT INTO submissions VALUES(?,?)",
                (submission.submission_id, json.dumps(submission.to_dict())),
            )
            return submission, True

    def jobs(self) -> list[AnalysisJob]:
        return [
            AnalysisJob(**json.loads(row[0]))
            for row in self.db.execute("SELECT payload FROM jobs ORDER BY rowid")
        ]

    def job(self, jid: str) -> AnalysisJob:
        row = self.db.execute("SELECT payload FROM jobs WHERE id=?", (jid,)).fetchone()
        if not row:
            raise SchemaError("job_id", "Задание не найдено")
        return AnalysisJob(**json.loads(row[0]))

    def report(self, jid: str) -> dict:
        row = self.db.execute(
            "SELECT payload FROM reports WHERE job=?", (jid,)
        ).fetchone()
        if not row:
            raise SchemaError("job_id", "Нет готового отчёта")
        return json.loads(row[0])

    def _record(self, j: AnalysisJob) -> None:
        payload = json.dumps(asdict(j))
        self.db.execute("UPDATE jobs SET payload=? WHERE id=?", (payload, j.job_id))
        event = {
            key: getattr(j, key)
            for key in (
                "job_id",
                "attempt_no",
                "status",
                "started_at",
                "finished_at",
                "created_at",
                "error_code",
                "analyzer_version",
            )
        }
        self.db.execute(
            "INSERT INTO events(job,payload) VALUES(?,?)", (j.job_id, json.dumps(event))
        )

    def enqueue(self, j: AnalysisJob) -> tuple[AnalysisJob, bool]:
        if not j.idempotency_key.strip():
            raise SchemaError("idempotency_key", "Пустой ключ")
        with self.write():
            row = self.db.execute(
                "SELECT id FROM jobs WHERE key=?", (j.idempotency_key,)
            ).fetchone()

            def signature(item: AnalysisJob) -> tuple:
                return item.submission_hash, item.analyzer_id, item.config_hash

            if row:
                old = self.job(row[0])
                if signature(old) != signature(j):
                    raise DomainError("conflict", "idempotency_key", "Другая нагрузка")
                return old, False
            s = self.get(j.submission_id)
            if not s or s.content_hash != j.submission_hash:
                raise SchemaError("submission_hash", "Неизвестная версия")
            j.attempt_no = 1 + max(
                (
                    old.attempt_no
                    for old in self.jobs()
                    if signature(j) == signature(old)
                ),
                default=0,
            )
            self.db.execute(
                "INSERT INTO jobs VALUES(?,?,?,?)",
                (j.job_id, j.idempotency_key, j.submission_id, "{}"),
            )
            self._record(j)
            return j, True

    def save(self, j: AnalysisJob, report: AnalysisReport | None = None) -> None:
        with self.write():
            old = self.job(j.job_id)
            if any(
                getattr(j, k) != getattr(old, k)
                for k in (
                    "submission_id",
                    "submission_hash",
                    "analyzer_id",
                    "analyzer_version",
                    "config_hash",
                    "idempotency_key",
                    "attempt_no",
                )
            ):
                raise SchemaError("job_id", "Изменена привязка задания")
            if report is not None and (
                report.submission_id != old.submission_id or j.status != "succeeded"
            ):
                raise SchemaError("submission_id", "Отчёт другой сдачи или состояния")
            if (
                old.status == "succeeded"
                and report
                and j.status == "succeeded"
                and self.report(j.job_id)
                == json.loads(json.dumps(report.to_dict(), allow_nan=False))
            ):
                return
            if old.status not in ("queued", "running"):
                raise SchemaError("status", "Задание завершено")
            if old.status == "queued" and j.status not in (
                "running",
                "cancelled",
                "failed",
            ):
                raise SchemaError("status", "Недопустимый переход")
            if old.status == "running" and j.status not in (
                "succeeded",
                "failed",
                "cancelled",
                "timed_out",
            ):
                raise SchemaError("status", "Недопустимый переход")
            self._record(j)
            if j.status == "succeeded":
                if report is None or (
                    report.submission_hash,
                    report.config_hash,
                    report.analyzer_id,
                    report.analyzer_version,
                ) != (
                    old.submission_hash,
                    old.config_hash,
                    old.analyzer_id,
                    old.analyzer_version,
                ):
                    raise SchemaError("report", "Отчёт не соответствует заданию")
                self.db.execute(
                    "INSERT INTO reports VALUES(?,?,?)",
                    (
                        j.job_id,
                        report.report_id,
                        json.dumps(report.to_dict(), allow_nan=False),
                    ),
                )

    def recover(self) -> list[str]:
        fixed = []
        for j in self.jobs():
            if j.status in ("queued", "running"):
                j.status = "failed"
                j.error_code = "interrupted"
                j.finished_at = now()
                self.save(j)
                fixed.append(j.job_id)
        return fixed

    def retry_event(self, j: AnalysisJob) -> None:
        try:
            with self.write():
                old = self.job(j.job_id)
                if old.status != "running" or old.attempt_no + 1 != j.attempt_no:
                    raise SchemaError("status", "Попытка устарела")
                self._record(replace(j, error_code="unavailable"))
        except (sqlite3.Error, OSError) as exc:
            raise DomainError(
                "storage_error", "job_id", "Не удалось записать повторную попытку"
            ) from exc

    def diagnostics(self) -> dict:
        from collections import Counter
        from datetime import datetime

        events = []
        for row in self.db.execute("SELECT payload FROM events ORDER BY seq"):
            event = json.loads(row[0])
            elapsed = (
                (
                    datetime.fromisoformat(event["finished_at"])
                    - datetime.fromisoformat(event["started_at"] or event["created_at"])
                ).total_seconds()
                if event["finished_at"]
                else 0
            )
            events.append(
                dict(
                    correlation_id=event["job_id"],
                    job_id=event["job_id"],
                    attempt_no=event["attempt_no"],
                    status=event["status"],
                    duration_ms=round(elapsed * 1000, 3),
                    error_code=event["error_code"],
                    analyzer_version=event["analyzer_version"],
                )
            )
        jobs = self.jobs()
        return dict(
            statuses=dict(Counter(j.status for j in jobs)),
            retries=sum(j.retries for j in jobs),
            duration_ms=sum(r["duration_ms"] for r in events),
            events=events,
        )

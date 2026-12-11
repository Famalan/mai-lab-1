import json
from dataclasses import asdict, dataclass, field
from uuid import uuid4

from .errors import SchemaError
from .jobs import now
from .storage import Database

OUTCOMES = ("no_issue", "needs_clarification", "policy_violation")


@dataclass(frozen=True)
class TeacherDecision:
    report_id: str
    teacher_id: str
    outcome: str
    rationale: str
    decision_id: str = field(default_factory=lambda: str(uuid4()))
    created_at: str = field(default_factory=now)

    def __post_init__(self) -> None:
        if not self.teacher_id.strip():
            raise SchemaError("teacher_id", "Нужен преподаватель")
        if self.outcome not in OUTCOMES:
            raise SchemaError("outcome", "Неизвестный результат")
        if self.outcome == "policy_violation" and not self.rationale.strip():
            raise SchemaError("rationale", "Нужно обоснование")


def decide(
    db: Database, job_id: str, teacher_id: str, outcome: str, rationale: str
) -> dict:
    with db.write():
        d = TeacherDecision(
            db.report(job_id)["report_id"], teacher_id, outcome, rationale
        )
        db.db.execute(
            "INSERT INTO decisions VALUES(?,?,?)",
            (d.decision_id, d.report_id, json.dumps(asdict(d))),
        )
        return asdict(d)


def history(db: Database, job_id: str, student: str | None = None) -> dict:
    job = db.job(job_id)
    if student is not None and db.get(job.submission_id).student_id != student:
        raise SchemaError("student_id", "Нет доступа")
    report = db.report(job_id)
    decisions = [
        json.loads(r[0])
        for r in db.db.execute(
            "SELECT payload FROM decisions WHERE report=? ORDER BY rowid",
            (report["report_id"],),
        )
    ]
    if student is not None:
        decisions = [{k: d[k] for k in ("outcome", "created_at")} for d in decisions]
        if report["analyzer_id"] == "similarity":
            report["rubric_feedback"] = [
                dict(
                    criterion="comparison",
                    message="Сравнение выполнено. Обратитесь к преподавателю за разбором.",
                    score=None,
                )
            ]
            report.pop("findings", None)
    return dict(report=report, decisions=decisions)

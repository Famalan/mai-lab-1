from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
import json


@dataclass(frozen=True)
class AIDeclaration:
    used: bool
    description: str


@dataclass(frozen=True)
class Submission:
    submission_id: str
    student_id: str
    assignment_id: str
    submitted_at: datetime
    text: str
    code: str
    ai_declaration: AIDeclaration

    def to_dict(self) -> dict[str, object]:
        return {
            "submission_id": self.submission_id,
            "student_id": self.student_id,
            "assignment_id": self.assignment_id,
            "submitted_at": self.submitted_at.astimezone(timezone.utc).isoformat(),
            "text": self.text,
            "code": self.code,
            "ai_declaration": {
                "used": self.ai_declaration.used,
                "description": self.ai_declaration.description,
            },
        }

    @property
    def content_hash(self) -> str:
        canonical = json.dumps(self.to_dict(), sort_keys=True, ensure_ascii=False,
                               separators=(",", ":"), allow_nan=False)
        return sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Assignment:
    assignment_id: str
    title: str
    requirements: tuple[str, ...]
    template_text: str
    template_code: str


@dataclass(frozen=True)
class RubricFeedback:
    criterion: str
    message: str
    score: float | None = None


@dataclass(frozen=True)
class Evidence:
    field: str
    start_line: int
    end_line: int
    excerpt: str
    message: str


@dataclass(frozen=True)
class AnalysisReport:
    submission_id: str
    analyzer_id: str
    analyzer_version: str
    rubric_feedback: tuple[RubricFeedback, ...]
    evidence: tuple[Evidence, ...] = ()
    similarity: float | None = None
    score: float | None = None
    metrics: tuple[tuple[str, int], ...] = ()
    schema_version: str = "1.0"

    def to_dict(self) -> dict[str, object]:
        from dataclasses import asdict

        result = asdict(self)
        result["metrics"] = dict(self.metrics)
        return result

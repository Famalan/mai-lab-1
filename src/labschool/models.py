import json
from dataclasses import dataclass
from hashlib import sha256


@dataclass(frozen=True)
class AIDeclaration:
    used: bool
    tool: str | None
    purpose: str | None
    verified_by_student: bool


@dataclass(frozen=True)
class Submission:
    submission_id: str
    student_id: str
    assignment_id: str
    submitted_at: str
    schema_version: int
    template_id: str | None
    text: str
    code: str
    ai_declaration: AIDeclaration

    def to_dict(self) -> dict[str, object]:
        from dataclasses import asdict

        return asdict(self)

    @property
    def content_hash(self) -> str:
        canonical = json.dumps(
            self.to_dict(),
            sort_keys=True,
            ensure_ascii=False,
            separators=(",", ":"),
            allow_nan=False,
        )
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

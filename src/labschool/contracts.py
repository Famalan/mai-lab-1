import json
from dataclasses import asdict, dataclass
from hashlib import sha256
from typing import Protocol

from .models import AnalysisReport, Assignment, Evidence, RubricFeedback, Submission


class SubmissionLookup(Protocol):
    def get(self, submission_id: str) -> Submission | None: ...
    def all(self) -> tuple[Submission, ...]: ...


@dataclass(frozen=True)
class AnalysisContext:
    assignment: Assignment
    submissions: SubmissionLookup
    config_version: str = "1"

    @property
    def config_hash(self) -> str:
        return sha256(
            json.dumps(
                {
                    "assignment": asdict(self.assignment),
                    "config_version": self.config_version,
                    "mode": "baseline",
                },
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()


class Analyzer(Protocol):
    analyzer_id: str
    analyzer_version: str

    def analyze(
        self, submission: Submission, context: AnalysisContext
    ) -> AnalysisReport: ...


def make_report(
    submission: Submission,
    context: AnalysisContext,
    analyzer_id: str,
    version: str,
    feedback: tuple[RubricFeedback, ...],
    *,
    metrics: tuple[tuple[str, int], ...] = (),
    evidence: tuple[Evidence, ...] = (),
    similarity: float | None = None,
    review_required: bool = False,
) -> AnalysisReport:
    if submission.assignment_id != context.assignment.assignment_id:
        raise ValueError("Другое задание")
    return AnalysisReport(
        submission.submission_id,
        analyzer_id,
        version,
        feedback,
        evidence=evidence,
        metrics=metrics,
        similarity=similarity,
        review_required=review_required,
        submission_hash=submission.content_hash,
        config_hash=context.config_hash,
    )

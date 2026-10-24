from dataclasses import dataclass
from typing import Protocol

from .models import AnalysisReport, Assignment, Submission


class SubmissionLookup(Protocol):
    def get(self, submission_id: str) -> Submission | None: ...
    def all(self) -> tuple[Submission, ...]: ...


@dataclass(frozen=True)
class AnalysisContext:
    assignment: Assignment
    submissions: SubmissionLookup


class Analyzer(Protocol):
    def analyze(
        self, submission: Submission, context: AnalysisContext
    ) -> AnalysisReport: ...

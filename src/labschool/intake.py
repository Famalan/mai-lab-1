from collections.abc import Mapping
from dataclasses import dataclass, field

from .errors import DomainError, SchemaError
from .models import Assignment, Submission
from .parser import parse_submission
from .repository import SubmissionRepository
from .sources import SubmissionSource


@dataclass(frozen=True)
class Acceptance:
    submission: Submission
    status: str


@dataclass
class ImportReport:
    accepted: list[str] = field(default_factory=list)
    duplicate: list[str] = field(default_factory=list)
    errors: list[dict[str, object]] = field(default_factory=list)

    def to_dict(self) -> dict[str, object]:
        return {
            "accepted": self.accepted,
            "duplicate": self.duplicate,
            "errors": self.errors,
        }


class IntakeService:
    def __init__(
        self, repository: SubmissionRepository, assignments: Mapping[str, Assignment]
    ) -> None:
        self.repository = repository
        self._assignments = dict(assignments)

    def accept(self, raw: object) -> Acceptance:
        submission = parse_submission(raw)
        if submission.assignment_id not in self._assignments:
            raise SchemaError("assignment_id", "Неизвестное задание")
        accepted, is_new = self.repository.add(submission)
        return Acceptance(accepted, "accepted" if is_new else "duplicate")

    def import_source(self, source: SubmissionSource) -> ImportReport:
        report = ImportReport()
        for record in source:
            try:
                result = self.accept(record.payload)
            except DomainError as exc:
                report.errors.append({"line": record.line, **exc.to_dict()})
                continue
            target = (
                report.accepted if result.status == "accepted" else report.duplicate
            )
            target.append(result.submission.submission_id)
        return report

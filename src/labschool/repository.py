from typing import Protocol

from .errors import ConflictError
from .models import Submission


class SubmissionRepository(Protocol):
    def get(self, submission_id: str) -> Submission | None: ...
    def add(self, submission: Submission) -> tuple[Submission, bool]: ...
    def all(self) -> tuple[Submission, ...]: ...


class InMemoryRepository:
    def __init__(self) -> None:
        self._items: dict[str, Submission] = {}

    def get(self, submission_id: str) -> Submission | None:
        return self._items.get(submission_id)

    def add(self, submission: Submission) -> tuple[Submission, bool]:
        previous = self.get(submission.submission_id)
        if previous is not None:
            if previous.content_hash != submission.content_hash:
                raise ConflictError(submission.submission_id)
            return previous, False
        self._items[submission.submission_id] = submission
        return submission, True

    def all(self) -> tuple[Submission, ...]:
        return tuple(self._items.values())

from labschool.models import Submission


def submission_hash(value: Submission) -> str:
    return value.content_hash

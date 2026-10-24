from copy import deepcopy
from unittest import TestCase

from labschool.errors import SchemaError
from labschool.parser import parse_submission
from tests.fixtures import submission


class Lecture(TestCase):
    def test_fields(self) -> None:
        for key in (
            "used",
            "verified_by_student",
            "purpose",
            "tool",
            "template_id",
            "schema_version",
            "text/code",
        ):
            raw = submission()
            if key == "purpose":
                del raw["ai_declaration"][key]
            elif key in ("used", "verified_by_student", "tool"):
                raw["ai_declaration"][key] = "false" if key != "tool" else " "
            elif key == "text/code":
                raw.update(code="", text=" ")
            else:
                raw[key] = True if key == "schema_version" else " "
            before = deepcopy(raw)
            with self.assertRaises(SchemaError) as err:
                parse_submission(raw)
            self.assertEqual(
                err.exception.field,
                (
                    "ai_declaration."
                    if key in ("used", "verified_by_student", "tool", "purpose")
                    else ""
                )
                + key,
            )
            self.assertEqual(err.exception.code, "schema_error")
            self.assertEqual(raw, before)

    def test_extreme(self) -> None:
        for stamp in ("0001-01-01T00:00:00+01:00", "9999-12-31T23:59:59-01:00"):
            self.assertEqual(
                parse_submission(submission(submitted_at=stamp)).submitted_at, stamp
            )

    def test_lecture_imports(self) -> None:
        from school_lab.hashing import submission_hash
        from school_lab.models import Submission
        from school_lab.parsing import parse_submission as parse

        sample = parse(submission())
        self.assertIsInstance(sample, Submission)
        self.assertEqual(submission_hash(sample), sample.content_hash)

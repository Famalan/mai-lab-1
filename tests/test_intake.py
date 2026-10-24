import json
import unittest
from copy import deepcopy
from dataclasses import FrozenInstanceError

from labschool.errors import ConflictError, FormatError, SchemaError
from labschool.intake import IntakeService
from labschool.parser import parse_assignments, parse_submission
from labschool.repository import InMemoryRepository
from labschool.sources import InMemorySource

from tests.fixtures import assignments, submission


class IntakeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = InMemoryRepository()
        self.service = IntakeService(self.repo, assignments())

    def test_valid_mapping_and_json(self) -> None:
        expected = parse_submission(submission())
        self.assertEqual(expected, parse_submission(json.dumps(submission())))
        self.assertEqual(self.service.accept(submission()).status, "accepted")
        self.assertEqual(len(self.repo.all()), 1)

    def test_input_is_unchanged_and_result_is_frozen(self) -> None:
        raw = submission()
        before = deepcopy(raw)
        result = self.service.accept(raw)
        self.assertEqual(raw, before)
        raw["ai_declaration"]["purpose"] = "Изменено снаружи"
        self.assertEqual(result.submission.ai_declaration.purpose, None)
        with self.assertRaises(FrozenInstanceError):
            result.submission.text = "changed"

    def test_duplicate_returns_original_instance(self) -> None:
        original = self.service.accept(submission()).submission
        result = self.service.accept(submission())
        self.assertEqual(result.status, "duplicate")
        self.assertIs(result.submission, original)
        self.assertEqual(len(self.repo.all()), 1)

    def test_conflict_does_not_overwrite(self) -> None:
        original = self.service.accept(submission()).submission
        with self.assertRaises(ConflictError) as error:
            self.service.accept(submission(code="new code"))
        self.assertEqual(error.exception.to_dict()["code"], "conflict")
        self.assertIs(self.repo.get("s-001"), original)
        self.assertEqual(len(self.repo.all()), 1)

    def test_new_version_uses_new_id(self) -> None:
        self.service.accept(submission())
        self.service.accept(submission(submission_id="s-002", code="new code"))
        self.assertEqual(len(self.repo.all()), 2)

    def test_hash_ignores_json_key_order_but_preserves_timestamp(self) -> None:
        raw = submission()
        reordered = dict(reversed(list(raw.items())))
        self.assertEqual(
            parse_submission(raw).content_hash, parse_submission(reordered).content_hash
        )
        reordered["submitted_at"] = "2026-10-21T09:00:00Z"
        self.assertNotEqual(
            parse_submission(raw).content_hash, parse_submission(reordered).content_hash
        )
        self.assertNotEqual(
            parse_submission(raw).content_hash,
            parse_submission(submission(text="other")).content_hash,
        )

    def test_bad_timestamps(self) -> None:
        for stamp in (
            "yesterday",
            "2026-10-21T12:00:00",
            "2026-02-30T12:00:00Z",
            "2026-10-21T25:00:00Z",
            "2026-10-21T12:00:00+24:00",
            123,
        ):
            with self.subTest(stamp=stamp), self.assertRaises(SchemaError) as error:
                parse_submission(submission(submitted_at=stamp))
            self.assertEqual(error.exception.field, "submitted_at")

    def test_empty_identifiers(self) -> None:
        for key in ("submission_id", "student_id", "assignment_id"):
            with self.subTest(key=key), self.assertRaises(SchemaError) as error:
                parse_submission(submission(**{key: "  "}))
            self.assertEqual(error.exception.field, key)

    def test_unknown_and_missing_fields(self) -> None:
        with self.assertRaises(SchemaError) as error:
            parse_submission(submission(extra="forbidden"))
        self.assertEqual(error.exception.field, "extra")
        raw = submission()
        del raw["code"]
        with self.assertRaises(SchemaError) as error:
            parse_submission(raw)
        self.assertEqual(error.exception.field, "code")

    def test_wrong_types(self) -> None:
        for key, value in (
            ("student_id", 42),
            ("text", []),
            ("code", None),
            ("ai_declaration", "no"),
        ):
            with self.subTest(key=key), self.assertRaises(SchemaError):
                parse_submission(submission(**{key: value}))
        for value in ([], None, 3, True):
            with self.subTest(value=value), self.assertRaises(SchemaError):
                parse_submission(value)

    def test_ai_declaration_validation(self) -> None:
        valid = dict(used=True, tool="AI", purpose="тесты", verified_by_student=True)
        for key, value in (
            ("used", "false"),
            ("used", 1),
            ("verified_by_student", 0),
            ("purpose", "  "),
            ("purpose", None),
            ("tool", None),
            ("tool", " "),
            ("extra", 1),
        ):
            with (
                self.subTest(key=key, value=value),
                self.assertRaises(SchemaError) as err,
            ):
                parse_submission(submission(ai_declaration={**valid, key: value}))
            self.assertEqual(err.exception.code, "schema_error")
            self.assertEqual(
                err.exception.field,
                "ai_declaration" if value is None else "ai_declaration." + key,
            )
        accepted = parse_submission(
            submission(
                ai_declaration={
                    "used": True,
                    "tool": "AI",
                    "purpose": "тесты",
                    "verified_by_student": True,
                }
            )
        )
        self.assertTrue(accepted.ai_declaration.used)

    def test_damaged_json_and_utf8(self) -> None:
        for raw in ("{broken", b"\xff", '{"a":1,"a":2}', '{"x":NaN}'):
            with self.subTest(raw=raw), self.assertRaises(FormatError):
                parse_submission(raw)

    def test_lone_surrogate_is_schema_error(self) -> None:
        with self.assertRaises(SchemaError):
            parse_submission(submission(text="\ud800"))

    def test_unknown_assignment(self) -> None:
        with self.assertRaises(SchemaError) as error:
            self.service.accept(submission(assignment_id="unknown"))
        self.assertEqual(error.exception.field, "assignment_id")
        self.assertEqual(self.repo.all(), ())

    def test_mixed_import_continues_with_line_numbers(self) -> None:
        rows = [
            submission(),
            "{broken",
            submission(submission_id="s-002"),
            submission(),
            submission(code="conflict"),
            submission(student_id=""),
        ]
        with InMemorySource(rows) as source:
            report = self.service.import_source(source).to_dict()
        self.assertEqual(report["accepted"], ["s-001", "s-002"])
        self.assertEqual(report["duplicate"], ["s-001"])
        self.assertEqual([e["line"] for e in report["errors"]], [2, 5, 6])
        self.assertEqual(
            [e["code"] for e in report["errors"]],
            ["invalid_json", "conflict", "schema_error"],
        )
        self.assertEqual(len(self.repo.all()), 2)

    def test_assignment_parser(self) -> None:
        raw = [
            {
                "assignment_id": "lab-1",
                "title": "Title",
                "requirements": ["Rule"],
                "template_text": "",
                "template_code": "",
            }
        ]
        self.assertEqual(parse_assignments(raw)["lab-1"].requirements, ("Rule",))
        for bad in (
            raw * 2,
            {},
            [{**raw[0], "requirements": "wrong"}],
            [{**raw[0], "unexpected": 1}],
        ):
            with self.subTest(bad=bad), self.assertRaises(SchemaError):
                parse_assignments(bad)

    def test_lecture_error_codes(self) -> None:
        with self.assertRaises(FormatError) as error:
            parse_submission("{")
        self.assertEqual(
            (error.exception.code, error.exception.field), ("invalid_json", "json")
        )
        for version, code in [
            (2, "unsupported_version"),
            (True, "schema_error"),
            (1.0, "schema_error"),
        ]:
            with (
                self.subTest(version=version),
                self.assertRaises(SchemaError) as invalid,
            ):
                parse_submission({**submission(), "schema_version": version})
            self.assertEqual(
                (invalid.exception.code, invalid.exception.field),
                (code, "schema_version"),
            )

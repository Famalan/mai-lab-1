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

    def test_extensions(self) -> None:
        from dataclasses import replace
        from io import StringIO

        from labschool.analysis import AnalysisService, validate_report
        from labschool.analyzers import MissingExplanationAnalyzer, template_ranges
        from labschool.contracts import AnalysisContext
        from labschool.errors import AnalysisError
        from labschool.registry import default_registry
        from labschool.repository import InMemoryRepository
        from labschool.sources import StringSource
        from tests.fixtures import assignments

        stream = StringIO("a\nb")
        with StringSource(stream).open() as records:
            self.assertEqual([x.line for x in records], [1, 2])
        self.assertFalse(stream.closed)
        stream.close()
        for code, expected in [
            ("a\nb", ((1, 2),)),
            ("a\n b", ()),
            ("\na\nb\na\nb", ((2, 3), (4, 5))),
            ("", ()),
        ]:
            self.assertEqual(template_ranges(code, "a\nb"), expected)
        registry = default_registry()
        registry.register("explanation", MissingExplanationAnalyzer)
        repo = InMemoryRepository()
        s = parse_submission(submission(text=""))
        repo.add(s)
        ctx = AnalysisContext(assignments()["lab-1"], repo)
        report = AnalysisService(registry, repo, assignments()).analyze(
            s.submission_id, "explanation"
        )
        self.assertTrue(report.review_required)
        self.assertIsNone(report.score)
        for other in [
            replace(ctx, config_version="2"),
            replace(ctx, assignment=replace(ctx.assignment, template_code="x")),
        ]:
            self.assertNotEqual(report.config_hash, other.config_hash)
            with self.assertRaises(AnalysisError):
                validate_report(report, s, "explanation", other)

    def test_two_line_evidence(self) -> None:
        from dataclasses import replace

        from labschool.analysis import validate_report
        from labschool.analyzers import TemplateAnalyzer
        from labschool.contracts import AnalysisContext
        from labschool.repository import InMemoryRepository
        from tests.fixtures import assignments

        ctx = AnalysisContext(
            replace(assignments()["lab-1"], template_code="a\nb", template_text=""),
            InMemoryRepository(),
        )
        for code, spans in [
            ("a\nb", [(1, 2)]),
            ("a\n b", []),
            ("\na\nb\na\nb", [(2, 3), (4, 5)]),
            ("other", []),
        ]:
            s = parse_submission(submission(code=code))
            report = TemplateAnalyzer().analyze(s, ctx)
            validate_report(report, s, "template", ctx)
            self.assertEqual(
                [(e.start_line, e.end_line) for e in report.evidence], spans
            )
            self.assertTrue(
                all(e.excerpt == "a\nb" and e.field == "code" for e in report.evidence)
            )

    def test_lecture_imports(self) -> None:
        from school_lab.hashing import submission_hash
        from school_lab.models import Submission
        from school_lab.parsing import parse_submission as parse

        sample = parse(submission())
        self.assertIsInstance(sample, Submission)
        self.assertEqual(submission_hash(sample), sample.content_hash)

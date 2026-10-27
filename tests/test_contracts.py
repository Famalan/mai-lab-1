import json
import unittest
from contextlib import ExitStack
from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from labschool.analysis import AnalysisService, validate_report
from labschool.analyzers import LengthAnalyzer, TemplateAnalyzer
from labschool.contracts import AnalysisContext
from labschool.errors import AnalysisError, ConfigurationError, SchemaError
from labschool.intake import IntakeService
from labschool.models import Evidence, RubricFeedback
from labschool.parser import parse_submission
from labschool.registry import default_registry
from labschool.repository import InMemoryRepository
from labschool.sources import InMemorySource, JsonlSource

from tests.fixtures import assignments, submission


class SourceContractTests(unittest.TestCase):
    def test_same_analysis_pipeline_for_both_sources(self) -> None:
        results = []
        with ExitStack() as stack:
            for source in self.sources(stack, [submission()]):
                with self.subTest(source=type(source).__name__):
                    repository = InMemoryRepository()
                    with source:
                        IntakeService(repository, assignments()).import_source(source)
                    service = AnalysisService(
                        default_registry(), repository, assignments()
                    )
                    reports = tuple(
                        service.analyze("s-001", name)
                        for name in ("length", "template")
                    )
                    results.append(reports)
                    self.assertEqual(len(reports), 2)
        self.assertEqual(
            [r.findings for r in results[0]], [r.findings for r in results[1]]
        )

    def sources(self, stack: ExitStack, rows: list[object]) -> list[object]:
        directory = stack.enter_context(TemporaryDirectory())
        path = Path(directory) / "rows.jsonl"
        path.write_text(
            "\n".join(r if isinstance(r, str) else json.dumps(r) for r in rows) + "\n"
        )
        return [InMemorySource(rows), JsonlSource(path)]

    def test_common_source_and_import_contract(self) -> None:
        with ExitStack() as stack:
            for source in self.sources(
                stack, [submission(), "{bad", submission(submission_id="s-002")]
            ):
                with self.subTest(source=type(source).__name__):
                    repository = InMemoryRepository()
                    self.assertTrue(source.closed)
                    with source:
                        self.assertFalse(source.closed)
                        report = IntakeService(repository, assignments()).import_source(
                            source
                        )
                    self.assertTrue(source.closed)
                    self.assertEqual(report.accepted, ["s-001", "s-002"])
                    self.assertEqual(report.errors[0]["line"], 2)
                    self.assertEqual(report.errors[0]["code"], "invalid_json")

    def test_common_source_closes_on_error_and_early_break(self) -> None:
        with ExitStack() as stack:
            for source in self.sources(
                stack, [submission(), submission(submission_id="s-002")]
            ):
                with self.subTest(source=type(source).__name__):
                    with self.assertRaisesRegex(RuntimeError, "consumer"):
                        with source:
                            next(iter(source))
                            raise RuntimeError("consumer")
                    self.assertTrue(source.closed)
                    if isinstance(source, JsonlSource):
                        self.assertTrue(source._file.closed)
                    with source:
                        for _ in source:
                            break
                    self.assertTrue(source.closed)
                    if isinstance(source, JsonlSource):
                        self.assertTrue(source._file.closed)

    def test_sources_require_context_manager(self) -> None:
        with ExitStack() as stack:
            for source in self.sources(stack, [submission()]):
                with (
                    self.subTest(source=type(source).__name__),
                    self.assertRaises(RuntimeError),
                ):
                    next(iter(source))

    def test_memory_source_snapshots_input(self) -> None:
        row = submission()
        source = InMemorySource([row])
        row["text"] = "changed"
        with source:
            self.assertNotEqual(next(iter(source)).payload["text"], "changed")

    def test_bad_utf8_is_local_to_one_line(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "bad.jsonl"
            path.write_bytes(b"\xff\n" + json.dumps(submission()).encode() + b"\n")
            with JsonlSource(path) as source:
                report = IntakeService(
                    InMemoryRepository(), assignments()
                ).import_source(source)
            self.assertEqual(report.accepted, ["s-001"])
            self.assertEqual(report.errors[0]["line"], 1)
            self.assertTrue(source.closed)


class AnalyzerContractTests(unittest.TestCase):
    def setUp(self) -> None:
        self.raw = submission()
        self.original = deepcopy(self.raw)
        self.submission = parse_submission(self.raw)
        self.repository = InMemoryRepository()
        self.repository.add(self.submission)
        self.context = AnalysisContext(assignments()["lab-1"], self.repository)

    def test_common_contract_for_both_analyzers(self) -> None:
        for name, analyzer in (
            ("length", LengthAnalyzer()),
            ("template", TemplateAnalyzer()),
        ):
            with self.subTest(analyzer=name):
                before = self.submission.to_dict()
                report = analyzer.analyze(self.submission, self.context)
                self.assertIs(validate_report(report, self.submission, name), report)
                self.assertEqual(
                    report.findings,
                    analyzer.analyze(self.submission, self.context).findings,
                )
                self.assertIsNone(report.score)
                self.assertTrue(all(f.score is None for f in report.rubric_feedback))
                self.assertEqual(self.submission.to_dict(), before)
                self.assertEqual(self.raw, self.original)
                json.dumps(report.to_dict(), allow_nan=False)
                for evidence in report.evidence:
                    lines = getattr(self.submission, evidence.field).splitlines()
                    self.assertGreaterEqual(evidence.start_line, 1)
                    self.assertLessEqual(evidence.end_line, len(lines))
                    self.assertEqual(
                        evidence.excerpt,
                        "\n".join(lines[evidence.start_line - 1 : evidence.end_line]),
                    )

    def test_length_counts_only_nonempty_lines(self) -> None:
        sample = replace(self.submission, text="\n \nA\n\t\nB", code="\n\t\nx = 1\n")
        report = LengthAnalyzer().analyze(sample, self.context)
        self.assertEqual(
            dict(report.metrics), {"text_nonempty_lines": 2, "code_nonempty_lines": 1}
        )
        self.assertIn("текст - 2", report.rubric_feedback[0].message)

    def test_template_original_line_numbers_and_exact_matching(self) -> None:
        sample = replace(
            self.submission,
            text="\nВведение\n Введение\n\nВведение",
            code="\n\ndef solve():\n    return 1",
        )
        report = TemplateAnalyzer().analyze(sample, self.context)
        self.assertEqual(
            [(e.field, e.start_line) for e in report.evidence],
            [("text", 2), ("text", 5), ("code", 3)],
        )
        self.assertEqual(report.similarity, 3 / 5)
        self.assertTrue(all("разрешено" in e.message for e in report.evidence))
        validate_report(report, sample, "template")

    def test_empty_submission_and_empty_template(self) -> None:
        sample = replace(self.submission, text="\n \n", code="")
        for analyzer in (LengthAnalyzer(), TemplateAnalyzer()):
            report = analyzer.analyze(sample, self.context)
            self.assertEqual(report.evidence, ())
            self.assertTrue(all(value == 0 for _, value in report.metrics))
        self.assertEqual(
            TemplateAnalyzer().analyze(sample, self.context).similarity, 0.0
        )
        context = replace(
            self.context,
            assignment=replace(
                self.context.assignment, template_text="", template_code=""
            ),
        )
        self.assertEqual(
            TemplateAnalyzer().analyze(self.submission, context).similarity, 0.0
        )

    def test_crlf_preserves_line_indices(self) -> None:
        sample = replace(self.submission, text="\r\nВведение\r\n", code="")
        report = TemplateAnalyzer().analyze(sample, self.context)
        self.assertEqual(report.evidence[0].start_line, 2)
        validate_report(report, sample, "template")

    def test_evidence_validation_rejects_invalid_ranges_and_excerpts(self) -> None:
        base = LengthAnalyzer().analyze(self.submission, self.context)
        for item in (
            Evidence("text", 0, 1, "", "message"),
            Evidence("text", 1, 99, "", "message"),
            Evidence("text", 2, 1, "", "message"),
            Evidence("text", 1, 1, "fake", "message"),
            Evidence("unknown", 1, 1, "", "message"),
            Evidence("text", True, 1, "", "message"),
        ):
            with self.subTest(item=item), self.assertRaises(AnalysisError):
                validate_report(
                    replace(
                        base,
                        evidence=(
                            replace(item, submission_id=self.submission.submission_id),
                        ),
                    ),
                    self.submission,
                    "length",
                )

    def test_report_validation_rejects_bad_schema_and_values(self) -> None:
        base = LengthAnalyzer().analyze(self.submission, self.context)
        invalid = [
            replace(base, schema_version="2.0"),
            replace(base, similarity=float("nan")),
            replace(base, score=2),
            replace(base, score=1.5),
            replace(base, score=float("nan")),
            replace(base, score=True),
            replace(base, analyzer_version=""),
            replace(base, submission_id="other"),
            replace(base, rubric_feedback=()),
            replace(base, metrics=(("x", -1),)),
            replace(base, metrics=(("x", 1), ("x", 2))),
        ]
        for report in invalid:
            with self.subTest(report=report), self.assertRaises(AnalysisError):
                validate_report(report, self.submission, "length")
        with self.assertRaises(AnalysisError):
            validate_report({}, self.submission, "length")

    def test_service_uses_registered_factory_without_class_branching(self) -> None:
        class ThirdAnalyzer:
            analyzer_id = "third"
            analyzer_version = "1.0.0"

            def analyze(self, submission, context):
                from labschool.contracts import make_report

                return make_report(
                    submission,
                    context,
                    "third",
                    "1.0.0",
                    (RubricFeedback("custom", context.assignment.title),),
                )

        registry = default_registry()
        registry.register("third", ThirdAnalyzer)
        report = AnalysisService(registry, self.repository, assignments()).analyze(
            "s-001", "third"
        )
        self.assertEqual(report.analyzer_id, "third")

    def test_analyzer_exception_is_domain_error_and_data_survives(self) -> None:
        class BrokenAnalyzer:
            def analyze(self, submission, context):
                raise RuntimeError("synthetic failure")

        registry = default_registry()
        registry.register("broken", BrokenAnalyzer)
        service = AnalysisService(registry, self.repository, assignments())
        with self.assertRaises(AnalysisError) as error:
            service.analyze("s-001", "broken")
        self.assertEqual(error.exception.code, "analyzer_error")
        self.assertEqual(self.repository.get("s-001"), self.submission)
        self.assertEqual(service.analyze("s-001", "length").analyzer_id, "length")

    def test_service_rejects_invalid_analyzer_result(self) -> None:
        class InvalidAnalyzer:
            def analyze(self, submission, context):
                return "wrong type"

        registry = default_registry()
        registry.register("invalid", InvalidAnalyzer)
        with self.assertRaises(AnalysisError):
            AnalysisService(registry, self.repository, assignments()).analyze(
                "s-001", "invalid"
            )

    def test_unknown_submission_and_analyzer(self) -> None:
        service = AnalysisService(default_registry(), self.repository, assignments())
        with self.assertRaises(SchemaError):
            service.analyze("missing", "length")
        with self.assertRaises(ConfigurationError):
            service.analyze("s-001", "missing")

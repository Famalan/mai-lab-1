import io
import json
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from labschool.cli import main
from labschool.registry import default_registry

ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def call_cli(self, *args: str) -> tuple[int, dict[str, object]]:
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(list(args))
        return code, json.loads(output.getvalue())

    def test_valid_import(self) -> None:
        code, report = self.call_cli(
            "import",
            str(ROOT / "data/submissions.jsonl"),
            "--assignments",
            str(ROOT / "data/assignments.json"),
        )
        self.assertEqual(code, 0)
        self.assertEqual(report["accepted"], ["demo-001", "demo-002"])
        self.assertEqual(report["duplicate"], ["demo-001"])
        self.assertEqual(report["errors"], [])

    def test_conflict_and_bad_rows_are_visible(self) -> None:
        code, report = self.call_cli(
            "import",
            str(ROOT / "data/invalid_submissions.jsonl"),
            "--assignments",
            str(ROOT / "data/assignments.json"),
        )
        self.assertEqual(code, 1)
        self.assertEqual(report["accepted"], ["demo-001", "demo-002"])
        self.assertEqual(len(report["errors"]), 7)
        self.assertIn(
            {
                "line": 6,
                "code": "conflict",
                "field": "submission_id",
                "message": "Идентификатор 'demo-001' уже принят с другим содержимым",
            },
            report["errors"],
        )

    def test_analysis_uses_each_unique_submission_once(self) -> None:
        code, report = self.call_cli(
            "analyze",
            str(ROOT / "data/submissions.jsonl"),
            "--assignments",
            str(ROOT / "data/assignments.json"),
        )
        self.assertEqual(code, 0)
        self.assertEqual(len(report["reports"]), 4)
        first = next(
            r
            for r in report["reports"]
            if r["analyzer_id"] == "template" and r["submission_id"] == "demo-001"
        )
        self.assertEqual(first["similarity"], 0.5)
        self.assertEqual(
            [(e["field"], e["start_line"]) for e in first["evidence"]],
            [("text", 1), ("code", 3)],
        )

    def test_unknown_analyzer_is_rejected_before_opening_source(self) -> None:
        with patch("labschool.cli.JsonlSource") as source:
            code, report = self.call_cli(
                "analyze",
                "missing.jsonl",
                "--assignments",
                str(ROOT / "data/assignments.json"),
                "--analyzer",
                "unknown",
            )
        source.assert_not_called()
        self.assertEqual(code, 2)
        self.assertEqual(report["errors"][0]["code"], "configuration_error")

    def test_io_and_configuration_failures(self) -> None:
        code, report = self.call_cli(
            "import",
            "missing.jsonl",
            "--assignments",
            str(ROOT / "data/assignments.json"),
        )
        self.assertEqual(code, 2)
        self.assertEqual(report["errors"][0]["code"], "io_error")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "bad.json"
            path.write_text("{broken")
            code, report = self.call_cli("import", "unused", "--assignments", str(path))
        self.assertEqual(code, 2)
        self.assertEqual(report["errors"][0]["code"], "invalid_json")

    def test_cli_continues_after_analyzer_error(self) -> None:
        class Broken:
            def analyze(self, submission, context):
                raise RuntimeError("expected failure")

        registry = default_registry()
        registry.register("broken", Broken)
        with patch("labschool.cli.default_registry", return_value=registry):
            code, report = self.call_cli(
                "analyze",
                str(ROOT / "data/submissions.jsonl"),
                "--assignments",
                str(ROOT / "data/assignments.json"),
            )
        self.assertEqual(code, 1)
        self.assertEqual(len(report["reports"]), 4)
        self.assertEqual(len(report["errors"]), 2)
        self.assertTrue(all(e["code"] == "analyzer_error" for e in report["errors"]))

    def test_bad_key_continues(self) -> None:
        with TemporaryDirectory() as directory:
            p = Path(directory) / "input.jsonl"
            p.write_bytes(
                b'{"\\ud800":0}\n' + (ROOT / "data/submissions.jsonl").read_bytes()
            )
            code, report = self.call_cli(
                "import", str(p), "--assignments", str(ROOT / "data/assignments.json")
            )
            self.assertEqual(code, 1)
            self.assertEqual(report["errors"][0]["line"], 1)
            self.assertEqual(report["accepted"], ["demo-001", "demo-002"])

    def test_batch_exit_code(self) -> None:
        code, r = self.call_cli(
            "batch",
            "data/submissions.jsonl",
            "--assignments",
            "data/assignments.json",
            "--timeout",
            "0.00001",
        )
        self.assertEqual(code, 1)
        self.assertEqual([j["status"] for j in r["jobs"]], ["timed_out"] * 2)
        self.assertEqual([e["code"] for e in r["errors"]], ["timeout"] * 2)

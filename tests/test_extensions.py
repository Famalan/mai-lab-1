import importlib.util
import inspect
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from labschool.analysis import validate_report
from labschool.contracts import AnalysisContext
from labschool.errors import ConfigurationError
from labschool.models import AIDeclaration
from labschool.parser import parse_submission
from labschool.registry import AnalyzerRegistry, default_registry
from labschool.repository import InMemoryRepository
from labschool.timing import timed
from tests.fixtures import assignments, submission


def plugin_class():
    path = (
        Path(__file__).resolve().parents[1]
        / "examples/ai-declaration-plugin/src/ai_declaration_plugin/__init__.py"
    )
    spec = importlib.util.spec_from_file_location("defense_example", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.AIDeclarationAnalyzer


class ExtensionTests(unittest.TestCase):
    def test_real_plugin_contract_including_defensive_invalid_declaration(self) -> None:
        analyzer = plugin_class()()
        sample = parse_submission(submission())
        context = AnalysisContext(assignments()["lab-1"], InMemoryRepository())
        for declaration, expected in (
            (AIDeclaration(False, None, None, False), 1),
            (AIDeclaration(True, "AI", "help", True), 1),
            (AIDeclaration(True, "ai", "  ", False), 0),
        ):
            with self.subTest(declaration=declaration):
                model = replace(sample, ai_declaration=declaration)
                report = analyzer.analyze(model, context)
                validate_report(report, model, "ai-declaration")
                self.assertEqual(dict(report.metrics)["declaration_valid"], expected)

    def test_entry_point_loads_external_factory(self) -> None:
        point = SimpleNamespace(name="ai-declaration", load=lambda: plugin_class())
        with patch("labschool.registry.entry_points", return_value=[point]) as loader:
            registry = default_registry(plugins=True)
        loader.assert_called_once_with(group="labschool.analyzers")
        self.assertIn("ai-declaration", registry.names())
        self.assertTrue(callable(registry.create("ai-declaration").analyze))

    def test_configuration_errors(self) -> None:
        registry = default_registry()
        with self.assertRaises(ConfigurationError):
            registry.register("length", object)
        with self.assertRaises(ConfigurationError):
            registry.register("", object)
        registry.register("bad", object)
        with self.assertRaises(ConfigurationError):
            registry.create("bad")
        point = SimpleNamespace(name="length", load=lambda: object)
        with (
            patch("labschool.registry.entry_points", return_value=[point]),
            self.assertRaises(ConfigurationError),
        ):
            registry.load_entry_points()

    def test_plugin_load_failure(self) -> None:
        def fail():
            raise ImportError("synthetic missing dependency")

        point = SimpleNamespace(name="broken", load=fail)
        with (
            patch("labschool.registry.entry_points", return_value=[point]),
            self.assertRaises(ConfigurationError),
        ):
            AnalyzerRegistry().load_entry_points()

    def test_typed_timing_decorator_preserves_signature_metadata_and_result(
        self,
    ) -> None:
        events: list[tuple[str, float]] = []

        def add(a: int, b: int = 2) -> int:
            return a + b

        wrapped = timed(lambda name, seconds: events.append((name, seconds)))(add)
        self.assertEqual(wrapped(3, b=4), 7)
        self.assertEqual(wrapped.__name__, add.__name__)
        self.assertEqual(wrapped.__annotations__, add.__annotations__)
        self.assertEqual(inspect.signature(wrapped), inspect.signature(add))
        self.assertIs(wrapped.__wrapped__, add)
        self.assertEqual(len(events), 1)
        self.assertGreaterEqual(events[0][1], 0)

    def test_timing_records_failed_calls(self) -> None:
        events = []

        @timed(lambda name, seconds: events.append((name, seconds)))
        def fail() -> None:
            raise ValueError("expected")

        with self.assertRaises(ValueError):
            fail()
        self.assertEqual(len(events), 1)

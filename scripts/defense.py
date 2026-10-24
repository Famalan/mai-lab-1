import json
from dataclasses import replace
from pathlib import Path

from labschool.analysis import AnalysisService, validate_report
from labschool.contracts import AnalysisContext
from labschool.intake import IntakeService
from labschool.models import AIDeclaration
from labschool.parser import parse_assignments
from labschool.registry import default_registry
from labschool.repository import InMemoryRepository
from labschool.sources import JsonlSource


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    assignments = parse_assignments((root / "data/assignments.json").read_bytes())
    repository = InMemoryRepository()
    with JsonlSource(root / "data/submissions.jsonl") as source:
        imported = IntakeService(repository, assignments).import_source(source)
    registry = default_registry(plugins=True)
    service = AnalysisService(registry, repository, assignments)
    valid = service.analyze("demo-002", "ai-declaration")
    sample = repository.get("demo-002")
    invalid_model = replace(
        sample, ai_declaration=AIDeclaration(True, "ai", "  ", False)
    )
    context = AnalysisContext(assignments[sample.assignment_id], repository)
    invalid_report = registry.create("ai-declaration").analyze(invalid_model, context)
    validate_report(invalid_report, invalid_model, "ai-declaration")
    print(
        json.dumps(
            {
                "import": imported.to_dict(),
                "registered_analyzers": registry.names(),
                "valid_declaration": valid.to_dict(),
                "defensive_check_without_intake": invalid_report.to_dict(),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

from .contracts import AnalysisContext
from .models import AnalysisReport, Evidence, RubricFeedback, Submission


class LengthAnalyzer:
    def analyze(
        self, submission: Submission, context: AnalysisContext
    ) -> AnalysisReport:
        text_count = sum(bool(line.strip()) for line in submission.text.splitlines())
        code_count = sum(bool(line.strip()) for line in submission.code.splitlines())
        return AnalysisReport(
            submission.submission_id,
            "length",
            "1.0.0",
            (
                RubricFeedback(
                    "length",
                    f"Непустые строки: текст - {text_count}, код - {code_count}. "
                    "Подсчёт не является оценкой качества решения.",
                ),
            ),
            metrics=(
                ("text_nonempty_lines", text_count),
                ("code_nonempty_lines", code_count),
            ),
        )


class TemplateAnalyzer:
    def analyze(
        self, submission: Submission, context: AnalysisContext
    ) -> AnalysisReport:
        evidence: list[Evidence] = []
        total = 0
        for field, content, template in (
            ("text", submission.text, context.assignment.template_text),
            ("code", submission.code, context.assignment.template_code),
        ):
            allowed = {line for line in template.splitlines() if line.strip()}
            for number, line in enumerate(content.splitlines(), 1):
                if line.strip():
                    total += 1
                if line in allowed:
                    evidence.append(
                        Evidence(
                            field,
                            number,
                            number,
                            line,
                            "Точная строка разрешённого шаблона; совпадение разрешено.",
                        )
                    )
        similarity = len(evidence) / total if total else 0.0
        return AnalysisReport(
            submission.submission_id,
            "template",
            "1.0.0",
            (
                RubricFeedback(
                    "template",
                    f"С шаблоном совпало {len(evidence)} из {total} непустых строк. "
                    "Это разрешённое совпадение, а не свидетельство плагиата.",
                ),
            ),
            evidence=tuple(evidence),
            similarity=similarity,
            metrics=(("matched_lines", len(evidence)), ("nonempty_lines", total)),
        )

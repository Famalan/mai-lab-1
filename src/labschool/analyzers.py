from .contracts import AnalysisContext, make_report
from .models import AnalysisReport, Evidence, RubricFeedback, Submission


class LengthAnalyzer:
    analyzer_id = "length"
    analyzer_version = "1.0.0"

    def analyze(
        self, submission: Submission, context: AnalysisContext
    ) -> AnalysisReport:
        text_count = sum(bool(line.strip()) for line in submission.text.splitlines())
        code_count = sum(bool(line.strip()) for line in submission.code.splitlines())
        return make_report(
            submission,
            context,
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


def template_ranges(content: str, template: str) -> tuple[tuple[int, int], ...]:
    if not template.strip():
        return ()
    lines, block = content.splitlines(), template.splitlines()
    return tuple(
        (i + 1, i + len(block))
        for i in range(len(lines) - len(block) + 1)
        if lines[i : i + len(block)] == block
    )


class TemplateAnalyzer:
    analyzer_id = "template"
    analyzer_version = "1.1.0"

    def analyze(
        self, submission: Submission, context: AnalysisContext
    ) -> AnalysisReport:
        evidence = []
        total = matched = 0
        for field, content, template in (
            ("text", submission.text, context.assignment.template_text),
            ("code", submission.code, context.assignment.template_code),
        ):
            lines = content.splitlines()
            covered = set()
            for a, b in template_ranges(content, template):
                covered.update(range(a, b + 1))
                evidence.append(
                    Evidence(
                        field,
                        a,
                        b,
                        "\n".join(lines[a - 1 : b]),
                        "Точное совпадение с шаблоном разрешено.",
                        submission.submission_id,
                    )
                )
            total += sum(bool(s.strip()) for s in lines)
            matched += sum(bool(lines[i - 1].strip()) for i in covered)
        return make_report(
            submission,
            context,
            self.analyzer_id,
            self.analyzer_version,
            (
                RubricFeedback(
                    "template",
                    f"Разрешённый шаблон занимает {matched} из {total} непустых строк.",
                ),
            ),
            evidence=tuple(evidence),
            similarity=matched / total if total else 0.0,
            metrics=(("matched_lines", matched), ("nonempty_lines", total)),
        )


class MissingExplanationAnalyzer:
    analyzer_id = "explanation"
    analyzer_version = "1.0.0"

    def analyze(
        self, submission: Submission, context: AnalysisContext
    ) -> AnalysisReport:
        missing = bool(submission.code.strip() and not submission.text.strip())
        return make_report(
            submission,
            context,
            self.analyzer_id,
            self.analyzer_version,
            (
                RubricFeedback(
                    "explanation",
                    "К коду нет пояснения" if missing else "Пояснение не пропущено",
                ),
            ),
            review_required=missing,
        )

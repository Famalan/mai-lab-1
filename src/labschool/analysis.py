import math
from collections.abc import Mapping
from datetime import datetime
from typing import NoReturn

from .contracts import AnalysisContext, SubmissionLookup
from .errors import AnalysisError, SchemaError, TransientError
from .models import AnalysisReport, Assignment, Evidence, RubricFeedback, Submission
from .registry import AnalyzerRegistry


def validate_report(
    report: object,
    submission: Submission,
    analyzer_id: str,
    context: AnalysisContext | None = None,
) -> AnalysisReport:
    def fail(message: str) -> NoReturn:
        raise AnalysisError(analyzer_id, message)

    def fraction(value: object) -> bool:
        return value is None or (
            type(value) in (int, float) and math.isfinite(value) and 0 <= value <= 1
        )

    if not isinstance(report, AnalysisReport):
        fail("Результат должен быть AnalysisReport")
    if (
        report.submission_hash != submission.content_hash
        or not report.config_hash
        or (context and report.config_hash != context.config_hash)
    ):
        fail("Другая версия сдачи или конфигурации")
    if (
        type(report.review_required) is not bool
        or not isinstance(report.report_id, str)
        or not report.report_id.strip()
    ):
        fail("Неверные метаданные")
    try:
        if datetime.fromisoformat(report.created_at).utcoffset() is None:
            raise ValueError
    except (TypeError, ValueError):
        fail("Некорректное время отчёта")
    if report.schema_version != "1.0":
        fail("Несовместимая версия схемы отчёта")
    if (
        report.submission_id != submission.submission_id
        or report.analyzer_id != analyzer_id
    ):
        fail("Отчёт относится к другой сдаче или анализатору")
    if (
        not isinstance(report.analyzer_version, str)
        or not report.analyzer_version.strip()
    ):
        fail("Отсутствует analyzer_version")
    if not fraction(report.score) or not fraction(report.similarity):
        fail("score и similarity должны быть null или числами в [0, 1]")
    if not isinstance(report.rubric_feedback, tuple) or not report.rubric_feedback:
        fail("Требуется непустой rubric_feedback")
    for feedback in report.rubric_feedback:
        if not isinstance(feedback, RubricFeedback):
            fail("Некорректный feedback")
        if not all(
            isinstance(s, str) and s.strip()
            for s in (feedback.criterion, feedback.message)
        ):
            fail("Пояснение и критерий должны быть непустыми строками")
        if not fraction(feedback.score):
            fail("Некорректная оценка критерия")
    if not isinstance(report.evidence, tuple):
        fail("evidence должен быть кортежем")
    for item in report.evidence:
        if (
            not isinstance(item, Evidence)
            or item.submission_id != submission.submission_id
            or item.field not in ("text", "code")
        ):
            fail("Некорректное поле evidence")
        lines = getattr(submission, item.field).splitlines()
        if (
            type(item.start_line) is not int
            or type(item.end_line) is not int
            or not 1 <= item.start_line <= item.end_line <= len(lines)
        ):
            fail("Диапазон evidence выходит за пределы исходного содержимого")
        if item.excerpt != "\n".join(lines[item.start_line - 1 : item.end_line]):
            fail("Текст evidence не совпадает с исходными строками")
        if not isinstance(item.message, str) or not item.message.strip():
            fail("Evidence требует пояснения")
    if not isinstance(report.metrics, tuple):
        fail("metrics должен быть кортежем")
    names: set[str] = set()
    for metric in report.metrics:
        if not isinstance(metric, tuple) or len(metric) != 2:
            fail("Некорректная метрика")
        key, value = metric
        if (
            not isinstance(key, str)
            or not key.strip()
            or key in names
            or type(value) is not int
            or value < 0
        ):
            fail("Метрики требуют уникальных имён и целых неотрицательных значений")
        names.add(key)
    return report


class AnalysisService:
    def __init__(
        self,
        registry: AnalyzerRegistry,
        submissions: SubmissionLookup,
        assignments: Mapping[str, Assignment],
    ) -> None:
        self._registry = registry
        self._submissions = submissions
        self._assignments = dict(assignments)

    def analyze(self, submission_id: str, analyzer_id: str) -> AnalysisReport:
        submission = self._submissions.get(submission_id)
        if submission is None:
            raise SchemaError("submission_id", "Сдача не найдена")
        assignment = self._assignments.get(submission.assignment_id)
        if assignment is None:
            raise SchemaError("assignment_id", "Задание не найдено")
        analyzer = self._registry.create(analyzer_id)
        context = AnalysisContext(assignment, self._submissions)
        try:
            report = validate_report(
                analyzer.analyze(submission, context), submission, analyzer_id, context
            )
            if (
                report.analyzer_version != analyzer.analyzer_version
                or analyzer.analyzer_id != analyzer_id
            ):
                raise AnalysisError(analyzer_id, "Версия или имя не совпадает")
            return report
        except (AnalysisError, TransientError):
            raise
        except Exception as exc:
            raise AnalysisError(
                analyzer_id, f"Ошибка анализатора: {type(exc).__name__}: {exc}"
            ) from exc

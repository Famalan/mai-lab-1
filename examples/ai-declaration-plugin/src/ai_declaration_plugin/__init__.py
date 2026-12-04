from labschool.contracts import AnalysisContext, make_report
from labschool.models import AnalysisReport, RubricFeedback, Submission


class AIDeclarationAnalyzer:
    analyzer_id = "ai-declaration"
    analyzer_version = "1.0.0"

    def analyze(
        self, submission: Submission, context: AnalysisContext
    ) -> AnalysisReport:
        declaration = submission.ai_declaration
        valid = not declaration.used or all(
            v and v.strip() for v in (declaration.tool, declaration.purpose)
        )
        message = (
            "AI-декларация заполнена корректно."
            if valid
            else "При used=true нужны инструмент и цель."
        )
        return make_report(
            submission,
            context,
            "ai-declaration",
            "1.0.0",
            (RubricFeedback("ai_declaration", message),),
            review_required=declaration.used and not declaration.verified_by_student,
            metrics=(("declaration_valid", int(valid)),),
        )


class BrokenAnalyzer:
    analyzer_id = "broken"
    analyzer_version = "1.0"

    def analyze(
        self, submission: Submission, context: AnalysisContext
    ) -> AnalysisReport:
        raise ValueError("fault demonstration")


class UnavailableAnalyzer:
    analyzer_id = "offline"
    analyzer_version = "1.0"

    def analyze(
        self, submission: Submission, context: AnalysisContext
    ) -> AnalysisReport:
        from labschool.errors import TransientError

        raise TransientError()

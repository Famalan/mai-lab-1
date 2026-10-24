from labschool.contracts import AnalysisContext
from labschool.models import AnalysisReport, RubricFeedback, Submission


class AIDeclarationAnalyzer:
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
        return AnalysisReport(
            submission.submission_id,
            "ai-declaration",
            "1.0.0",
            (RubricFeedback("ai_declaration", message),),
            metrics=(("declaration_valid", int(valid)),),
        )

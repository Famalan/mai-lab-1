from labschool.models import Assignment


def submission(**changes: object) -> dict[str, object]:
    value: dict[str, object] = {
        "submission_id": "s-001",
        "student_id": "student-demo",
        "assignment_id": "lab-1",
        "submitted_at": "2026-10-21T12:00:00+03:00",
        "text": "Введение\n\nМоё решение\n",
        "code": "def solve():\n\n    return 1\n",
        "schema_version": 1,
        "template_id": None,
        "ai_declaration": {
            "used": False,
            "tool": None,
            "purpose": None,
            "verified_by_student": False,
        },
    }
    value.update(changes)
    return value


def assignments() -> dict[str, Assignment]:
    return {
        "lab-1": Assignment(
            "lab-1", "Приём работ", ("Описать решение",), "Введение\n", "def solve():\n"
        )
    }

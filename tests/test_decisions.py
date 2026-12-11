from unittest import TestCase

from labschool.decisions import TeacherDecision
from labschool.errors import SchemaError
from tests import test_storage


class Decisions(TestCase):
    setUp = test_storage.Storage.setUp
    cli = test_storage.Storage.cli

    def test_policy(self) -> None:
        for outcome in ("policy_violation", "invalid"):
            with self.assertRaises(SchemaError):
                TeacherDecision("r", "t", outcome, " ")

    def test_history(self) -> None:
        a = ["--assignments", "data/assignments.json"]
        self.cli("submit", "data/submissions.jsonl", *a)
        j = self.cli("analyze", "demo-002", *a, "--key", "key", "--analyzer", "length")[
            "job_id"
        ]
        self.assertFalse(self.cli("history", j)["decisions"])
        for outcome in ("needs_clarification", "no_issue"):
            self.cli(
                "decide",
                j,
                "--teacher",
                "one",
                "--outcome",
                outcome,
                "--rationale",
                "private",
            )
        self.assertEqual(len(self.cli("history", j)["decisions"]), 2)
        self.cli("feedback", j, "--student", "unknown", code=2)
        view = self.cli("feedback", j, "--student", "student-demo-02")
        self.assertNotIn("private", str(view))
        self.assertEqual(
            [x["outcome"] for x in view["decisions"]],
            ["needs_clarification", "no_issue"],
        )

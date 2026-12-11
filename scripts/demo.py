import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def main() -> None:
    with TemporaryDirectory() as folder:

        def cli(*args: str, code: int = 0) -> dict:
            r = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "labschool",
                    *args,
                    "--db",
                    str(Path(folder) / "demo.db"),
                ],
                capture_output=True,
                text=True,
                timeout=20,
            )
            if r.returncode != code:
                raise RuntimeError((args, r.returncode, r.stdout, r.stderr))
            return json.loads(r.stdout) if r.stdout else {}

        config = ["--assignments", "data/assignments.json"]
        accepted = cli("submit", "data/submissions.jsonl", *config)
        args = ["analyze", "demo-002", *config, "--plugins", "--analyzer"]
        for point, status in [("before", 81), ("after", 82)]:
            cli(*args, "ai-declaration", "--key", point, "--crash", point, code=status)
            recovered = cli("recover")
            assert len(recovered["interrupted"]) == int(point == "before")
        for plugin in ("broken", "offline"):
            cli(*args, plugin, "--key", plugin, code=1)
        j = cli(*args, "ai-declaration", "--key", "after")
        jid = j["job_id"]
        initial = cli("history", jid)
        assert not initial["decisions"]
        decision = ["decide", jid, "--teacher", "teacher-demo", "--outcome"]
        cli(
            *decision,
            "needs_clarification",
            "--rationale",
            "Поясните, как проверен предложенный каркас.",
        )
        cli(*decision, "no_issue", "--rationale", "Учебная защита пройдена.")
        student = cli("feedback", jid, "--student", "student-demo-02")
        assert len(student["decisions"]) == 2
        print(
            json.dumps(
                dict(
                    submission=accepted,
                    teacher=cli("history", jid),
                    student=student,
                    diagnostics=cli("diagnostics"),
                ),
                indent=2,
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()

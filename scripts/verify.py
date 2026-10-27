import ast
import io
import json
import os
import subprocess
import sys
import tokenize
from pathlib import Path


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    results = root / "results"
    results.mkdir(exist_ok=True)
    environment = dict(os.environ)
    environment.pop("PYTHONPATH", None)
    checks = [
        ("tests.txt", ["-m", "unittest", "discover", "-v"], 0),
        (
            "import_valid.json",
            [
                "-m",
                "labschool",
                "import",
                "data/submissions.jsonl",
                "--assignments",
                "data/assignments.json",
            ],
            0,
        ),
        (
            "import_invalid.json",
            [
                "-m",
                "labschool",
                "import",
                "data/invalid_submissions.jsonl",
                "--assignments",
                "data/assignments.json",
            ],
            1,
        ),
        (
            "analysis.json",
            [
                "-m",
                "labschool",
                "analyze",
                "data/submissions.jsonl",
                "--assignments",
                "data/assignments.json",
            ],
            0,
        ),
        (
            "plugin_analysis.json",
            [
                "-m",
                "labschool",
                "analyze",
                "data/submissions.jsonl",
                "--assignments",
                "data/assignments.json",
                "--plugins",
                "--analyzer",
                "ai-declaration",
            ],
            0,
        ),
        ("defense.json", ["scripts/defense.py"], 0),
        ("benchmark.json", ["scripts/benchmark.py"], 0),
        (
            "installation.json",
            [
                "-c",
                "import json, importlib.metadata, labschool; print(json.dumps({'installed': 'site-packages' in labschool.__file__, 'version': importlib.metadata.version('labschool-core'), 'plugins': [p.name for p in importlib.metadata.entry_points(group='labschool.analyzers')]}))",
            ],
            0,
        ),
    ]
    checked = []
    for filename, args, expected in checks:
        result = subprocess.run(
            [sys.executable, *args],
            cwd=root,
            env=environment,
            text=True,
            capture_output=True,
            check=False,
        )
        (results / filename).write_text(result.stdout + result.stderr)
        if result.returncode != expected:
            raise RuntimeError(
                f"{filename}: ожидался код {expected}, получен {result.returncode}"
            )
        checked.append({"file": filename, "exit_code": result.returncode})
    paths = sorted(
        path
        for directory in ("src", "tests", "scripts", "examples")
        for path in (root / directory).rglob("*.py")
        if "build" not in path.parts
    )
    for path in paths:
        source = path.read_text()
        if any(
            t.type == tokenize.COMMENT
            for t in tokenize.generate_tokens(io.StringIO(source).readline)
        ):
            raise RuntimeError(f"Найден комментарий: {path}")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(
                node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                if ast.get_docstring(node) is not None:
                    raise RuntimeError(f"Найден docstring: {path}")
    summary = {
        "checks": checked,
        "python_files_without_comments_or_docstrings": len(paths),
    }
    (results / "verification.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

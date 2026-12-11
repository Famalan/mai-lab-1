import json
from pathlib import Path


def main() -> None:
    rows = [
        json.loads(line) for line in Path("data/lecture.jsonl").read_text().splitlines()
    ]
    meta = {}
    pairs = []
    for row, f in zip(rows, "AAABCGADEFB" + "A", strict=True):
        meta[row["submission_id"]] = dict(
            family_id=f,
            split="tune",
            origin="Лекция, " + row["submission_id"],
            assignment_id=row["assignment_id"],
        )

    def pair(a: str, b: str, derived: bool, template: bool = False) -> None:
        pairs.append(
            dict(
                left=a,
                right=b,
                derivation_relation=derived,
                template_only=template,
                split=meta[a]["split"],
            )
        )

    for i, j in [
        (1, 2),
        (1, 3),
        (1, 7),
        (4, 11),
        (2, 7),
        (2, 3),
        (3, 7),
        (1, 4),
        (1, 5),
        (1, 6),
        (4, 6),
        (5, 6),
        (8, 10),
        (9, 10),
        (2, 12),
    ]:
        a, b = f"sub-{i:03}", f"sub-{j:03}"
        pair(a, b, meta[a]["family_id"] == meta[b]["family_id"])
    recipes = [
        ("sum", "sum(v)", "acc = 0\n    for x in v:\n        acc += x\n    return acc"),
        ("max", "max(v)", "return sorted(v)[-1]"),
        ("min", "min(v)", "return sorted(v)[0]"),
        ("size", "len(v)", "return sum(1 for _ in v)"),
        ("reverse", "v[::-1]", "return list(reversed(v))"),
        ("copy", "v[:]", "return list(v)"),
        ("first", "v[0]", "return next(iter(v))"),
        ("last", "v[-1]", "return v[len(v)-1]"),
    ]
    header = "from typing import Iterable\n"
    for i, (name, expr, body) in enumerate(recipes):
        split = "tune" if i < 3 else "eval"

        def add(kind: str, content: str, name: str = name, split: str = split) -> str:
            sid = name + "-" + kind
            rows.append(
                dict(
                    rows[0],
                    student_id="demo-" + sid,
                    submission_id=sid,
                    code=header + content,
                    text="Учебный пример " + name,
                )
            )
            meta[sid] = dict(
                family_id=name,
                split=split,
                assignment_id="assignment-01",
                origin=kind,
                parent=None if kind in ("base", "template") else name + "-base",
            )
            return sid

        base = "def solve(v):\n    return " + expr
        a = add("base", base)
        for kind, variant in [
            ("copy", base),
            ("format", base.replace("solve(", "solve( ")),
            ("rename", base.replace("(v)", "(items)").replace(" v[", " items[")),
            ("rewrite", "def solve(v):\n    " + body),
        ]:
            pair(a, add(kind, variant), True)
        t = add("template", f"{name}_result = {i}")
        pair(a, t, False, True)
        for prev, _, _ in recipes[:i]:
            if meta[prev + "-base"]["split"] == split:
                pair(a, prev + "-base", False)
                pair(t, prev + "-template", False, True)
    Path("data/corpus.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    )
    Path("data/pairs.json").write_text(
        json.dumps(dict(submissions=meta, pairs=pairs), ensure_ascii=False, indent=2)
        + "\n"
    )


if __name__ == "__main__":
    main()

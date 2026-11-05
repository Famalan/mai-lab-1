from collections.abc import Iterable
from dataclasses import dataclass

Spans = dict[tuple, tuple[int, int]]


@dataclass(frozen=True)
class Features:
    tokens: Spans
    tree: Spans
    template: tuple[tuple[int, int], ...]
    error: str | None = None


@dataclass(frozen=True)
class Entry:
    id: str
    student: str
    assignment: str
    config_hash: str
    features: Features


def eligible(a: Entry, b: Entry) -> bool:
    return (
        a.id != b.id
        and a.student != b.student
        and a.assignment == b.assignment
        and a.config_hash == b.config_hash
    )


def compare(a: Entry, b: Entry, method: str = "token", threshold: float = 1) -> dict:
    if not eligible(a, b):
        raise ValueError("Несопоставимые сдачи")
    if method not in ("token", "ast") or not 0 <= threshold <= 1:
        raise ValueError("Параметры сравнения")
    errors = {e.id: e.features.error for e in (a, b) if e.features.error}
    actual = "token" if errors else method
    left, right = [
        e.features.tokens if actual == "token" else e.features.tree for e in (a, b)
    ]
    common = left.keys() & right.keys()
    size = len(left) + len(right) - len(common)
    score = len(common) / size if size else None
    return dict(
        analyzer_id=method,
        analyzer_version="1.1",
        config_hash=a.config_hash,
        threshold=threshold,
        method=actual,
        errors=errors,
        score=score,
        review_required=score is not None and score >= threshold,
        reason="Недостаточно данных"
        if score is None
        else "Совпадение признаков. Шаблон разрешён и исключён.",
        evidence=[
            dict(
                submission_id=e.id,
                field="code",
                ranges=sorted({m[k] for k in common}),
                template=e.features.template,
            )
            for e, m in [(a, left), (b, right)]
        ],
    )


def top_k(
    query: Entry, items: Iterable[Entry], k: int = 5, method: str = "token"
) -> list[dict]:
    import heapq

    return heapq.nlargest(
        k,
        (compare(query, b, method) for b in items if eligible(query, b)),
        key=lambda r: -1 if r["score"] is None else r["score"],
    )

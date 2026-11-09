import cProfile
import io
import json
import platform
import pstats
import random
import tracemalloc
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from labschool.comparison import compare
from labschool.parser import parse_assignments
from labschool.similarity import pipeline


def metrics(rows: list, threshold: float) -> dict:
    tp = tn = fp = fn = unknown = 0
    for p, r in rows:
        s = r["score"]
        if s is None:
            unknown += 1
        elif p["derivation_relation"]:
            if s >= threshold:
                tp += 1
            else:
                fn += 1
        elif s >= threshold:
            fp += 1
        else:
            tn += 1
    return dict(
        tp=tp,
        tn=tn,
        fp=fp,
        fn=fn,
        unknown=unknown,
        abstention=unknown / len(rows),
        precision=tp / max(tp + fp, 1),
        recall=tp / max(tp + fn, 1),
        f1=2 * tp / max(2 * tp + fp + fn, 1),
    )


def main() -> None:
    assignments = parse_assignments(Path("data/assignments.json").read_bytes())
    path = Path("data/corpus.jsonl")
    idx = {e.id: e for e in pipeline(path, assignments, True)}
    pairs = json.loads(Path("data/pairs.json").read_text())["pairs"]
    summary = dict(
        python=platform.python_version(),
        platform=platform.platform(),
        seed=42,
        records=len(idx),
        pairs=len(pairs),
        load=[],
    )
    with Path("results/comparisons.jsonl").open("w") as stream:
        for method in ("token", "ast"):
            rows = [
                (p, compare(idx[p["left"]], idx[p["right"]], method)) for p in pairs
            ]
            train, test = (
                [x for x in rows if x[0]["split"] == split]
                for split in ("tune", "eval")
            )
            t = max(
                [i / 100 for i in range(101)],
                key=lambda x: (metrics(train, x)["f1"], x),
            )
            summary[method] = dict(
                threshold=t, tune=metrics(train, t), evaluation=metrics(test, t)
            )
            for p, r in rows:
                r.update(
                    threshold=t,
                    review_required=r["score"] is not None and r["score"] >= t,
                )
                print(json.dumps({**p, **r}, ensure_ascii=False), file=stream)
                if (
                    p["split"] == "eval"
                    and p["derivation_relation"] != r["review_required"]
                ):
                    print(method, p["left"], p["right"], r["score"])
    print(summary, flush=True)
    raw = list(map(json.loads, path.read_text().splitlines()))
    with TemporaryDirectory() as folder:
        file = Path(folder) / "load.jsonl"
        for n in (100, 1000, 5000):
            rng = random.Random(42)
            with file.open("w") as f:
                for i in range(n):
                    print(
                        json.dumps(dict(rng.choice(raw), submission_id=str(i))), file=f
                    )
            if n == 1000:
                profile = cProfile.Profile()
                profile.runcall(list, pipeline(file, assignments, False))
                out = io.StringIO()
                pstats.Stats(profile, stream=out).strip_dirs().sort_stats(
                    "cumulative"
                ).print_stats(18)
                Path("results/profile.txt").write_text(out.getvalue())
            for cached in (False, True):
                samples = []
                for _ in range(3):
                    tracemalloc.start()
                    start = perf_counter()
                    index = list(pipeline(file, assignments, cached))
                    samples.append(
                        (perf_counter() - start, tracemalloc.get_traced_memory()[1])
                    )
                    tracemalloc.stop()
                    del index
                summary["load"].append(
                    dict(
                        n=n,
                        cache=cached,
                        samples=samples,
                        seconds=median(x for x, y in samples),
                        peak_bytes=median(y for x, y in samples),
                    )
                )
    Path("results/quality.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()

import json
import platform
import time
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from statistics import median

from labschool.similarity import extract


def io_task(code: str) -> int:
    time.sleep(0.02)
    return len(code)


def cpu_task(code: str) -> int:
    return sum(len(extract(code, "").tree) for _ in range(300))


from collections.abc import Callable


def attempt(work: tuple[Callable[[str], int], str]) -> int | None:
    fn, code = work
    try:
        return fn(code)
    except Exception:
        return None


def main() -> None:
    rows = [
        json.loads(line)["code"]
        for line in Path("data/corpus.jsonl").read_text().splitlines()
    ][:20]
    output = dict(
        python=platform.python_version(),
        platform=platform.platform(),
        workers=3,
        n=len(rows),
        runs=[],
    )
    for fn, pool in [(io_task, ThreadPoolExecutor), (cpu_task, ProcessPoolExecutor)]:
        reference = []
        work = [(fn, row) for row in rows]
        for cls in (None, pool):
            times = []
            counts = []
            for _ in range(3):
                start = time.perf_counter()
                if cls:
                    with cls(3) as executor:
                        values = list(executor.map(attempt, work))
                else:
                    values = list(map(attempt, work))
                times.append(time.perf_counter() - start)
                counts.append(values.count(None))
                if not counts[-1]:
                    if reference and reference != values:
                        raise ValueError("Разные результаты исполнителей")
                    reference = values
            output["runs"].append(
                dict(
                    load=fn.__name__,
                    mode=cls.__name__ if cls else "serial",
                    samples=times,
                    wall=median(times),
                    throughput=len(rows) / median(times),
                    errors=sum(counts),
                    errors_by_run=counts,
                )
            )
    print(json.dumps(output, indent=2))


if __name__ == "__main__":
    main()

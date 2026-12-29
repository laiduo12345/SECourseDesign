"""QT-01. Run both workloads, or recompute the results from the recorded requests."""

import argparse
import csv
import gzip
import http.client
import json
import math
import ssl
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Barrier
from urllib.parse import urlencode

if __package__:
    from .seed import SAMPLE
else:
    from seed import SAMPLE

CASES = {
    "latest": {"entry": "latest", "page": "1", "limit": "20"},
    "search": {
        "entry": "board",
        "boardId": "4",
        "kind": "question",
        "tag": "PostgreSQL",
        "q": "索引",
        "page": "1",
        "limit": "20",
    },
}
# Page-number requests include the visible count as well as the first page.
# The search matches IDs 24, 84, ..., 9984 in qt01-v1.
EXPECTED_TOTALS = {"latest": 10000, "search": 167}


@dataclass
class Sample:
    started_ns: int
    elapsed_ns: int
    status: int
    hits: int
    failure: str


def matches(case, items):
    if len(items) != 20:
        return False
    if case == "latest":
        return [i["id"] for i in items] == [str(10000 - n) for n in range(20)]
    # The seed assigns these intersections by i % 10, i % 3, i % 4 and i % 5.
    return all(
        item["id"] == str(9984 - n * 60)
        and item["boardId"] == "4"
        and item["kind"] == "question"
        and "PostgreSQL" in item["tags"]
        and "索引" in item["title"]
        for n, item in enumerate(items)
    )


def request_once(url, case, context=None):
    started = time.time_ns()
    status, hits, failure = 0, 0, ""
    start = time.perf_counter_ns()
    try:
        try:
            response = urllib.request.urlopen(url, timeout=10, context=context)
        except urllib.error.HTTPError as exc:
            response = exc
        with response:
            status = response.status
            body = response.read()
            elapsed = time.perf_counter_ns() - start
    except (OSError, http.client.HTTPException) as exc:
        elapsed = time.perf_counter_ns() - start
        cause = getattr(exc, "reason", exc)
        failure = "timeout" if isinstance(cause, TimeoutError) else "transport"
    else:
        if status == 200:
            try:
                payload = json.loads(body)
                items = payload["items"]
                if not isinstance(items, list):
                    raise TypeError
                hits = len(items)
                if payload.get("total") != EXPECTED_TOTALS[case] or not matches(case, items):
                    failure = "mismatch"
            except (ValueError, TypeError, KeyError):
                failure = "invalid_json"
        elif not 500 <= status < 600:
            failure = "unexpected_status"
    return Sample(started, elapsed, status, hits, failure)


def p95(latencies):
    if not latencies:
        raise ValueError("No measured requests")
    return sorted(latencies)[math.ceil(0.95 * len(latencies)) - 1]


def error_rate(statuses):
    return sum(500 <= status < 600 for status in statuses) / len(statuses)


def run(url, case, context, concurrency, seconds):
    if not seconds:
        return []
    deadline = 0.0

    def begin():
        nonlocal deadline
        deadline = time.monotonic() + seconds

    ready = Barrier(concurrency, action=begin)

    def worker():
        rows = []
        ready.wait()
        while time.monotonic() < deadline:
            rows.append(request_once(url, case, context))
        return rows

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [pool.submit(worker) for _ in range(concurrency)]
        return sorted(
            (row for f in futures for row in f.result()), key=lambda r: r.started_ns
        )


def save(path, rows):
    with gzip.open(path, "xt", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=Sample.__annotations__)
        writer.writeheader()
        writer.writerows(asdict(row) for row in rows)


def summary(rows, formal):
    statuses = [r.status for r in rows]
    latency = p95([r.elapsed_ns for r in rows]) / 1e9
    errors = error_rate(statuses)
    ok = sum(r.status == 200 and not r.failure for r in rows)
    failures = sum(bool(r.failure) for r in rows)
    return {
        "requests": len(rows),
        "verified": ok,
        "p95_seconds": latency,
        "5xx": sum(500 <= s < 600 for s in statuses),
        "5xx_rate": errors,
        "timeouts": sum(r.failure == "timeout" for r in rows),
        "client_failures": sum(
            r.failure in ("transport", "invalid_json") for r in rows
        ),
        "invalid_results": sum(
            r.failure in ("mismatch", "unexpected_status") for r in rows
        ),
        "passed": formal
        and ok >= 500
        and failures == 0
        and latency <= 2
        and errors < 0.01,
    }


def report(folder):
    config = json.loads((folder / "run.json").read_text("utf-8"))
    formal = (config["concurrency"], config["warmup"], config["measure"]) == (
        20,
        60,
        300,
    )
    results = {}
    for name in CASES:
        with gzip.open(
            folder / f"{name}.csv.gz", "rt", encoding="utf-8", newline=""
        ) as stream:
            reader = csv.reader(stream)
            if next(reader, None) != list(Sample.__annotations__):
                raise ValueError("Invalid QT-01 CSV header")
            rows = [
                Sample(int(a), int(b), int(c), int(d), e) for a, b, c, d, e in reader
            ]
        results[name] = summary(rows, formal)
    print(json.dumps(results, indent=2))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", default="https://localhost/api/v1")
    parser.add_argument("--ca", help="CA file for a local HTTPS deployment")
    parser.add_argument("--out", type=Path, default=Path("qt01-results"))
    parser.add_argument("--recompute", type=Path)
    parser.add_argument("--commit", help="Deployed API revision")
    parser.add_argument("--resources", help="CPU, memory, deployment topology")
    parser.add_argument("--warmup", type=int, default=60)
    parser.add_argument("--measure", type=int, default=300)
    parser.add_argument("--concurrency", type=int, default=20)
    args = parser.parse_args()
    if args.recompute:
        report(args.recompute)
        return
    if (
        not args.commit
        or not args.resources
        or args.warmup < 0
        or min(args.measure, args.concurrency) <= 0
    ):
        parser.error(
            "Specify --commit and --resources, positive concurrency/duration and nonnegative warmup"
        )
    ctx = ssl.create_default_context(cafile=args.ca)
    config = {
        "sample": SAMPLE,
        "commit": args.commit,
        "resources": args.resources,
        "base": args.base,
        "cases": CASES,
        "concurrency": args.concurrency,
        "warmup": args.warmup,
        "measure": args.measure,
    }
    args.out.mkdir(parents=True, exist_ok=False)
    (args.out / "run.json").write_text(
        json.dumps(config, indent=2, ensure_ascii=False) + "\n", "utf-8"
    )
    for name, filters in CASES.items():
        url = args.base.rstrip("/") + "/posts?" + urlencode(filters)
        check = request_once(url, name, ctx)
        if check.failure or check.status != 200:
            raise SystemExit(f"{name} sample preflight failed: {check}")
        for suffix, duration in [("-warmup", args.warmup), ("", args.measure)]:
            print(name + suffix, duration, "seconds", flush=True)
            rows = run(url, name, ctx, args.concurrency, duration)
            save(args.out / f"{name}{suffix}.csv.gz", rows)
            print(name + suffix, len(rows), "requests", flush=True)
    results = report(args.out)
    (args.out / "summary.json").write_text(
        json.dumps(results, indent=2) + "\n", "utf-8"
    )
    if not all(r["passed"] for r in results.values()):
        raise SystemExit("Not a passing formal run. Raw requests retained.")


if __name__ == "__main__":
    main()

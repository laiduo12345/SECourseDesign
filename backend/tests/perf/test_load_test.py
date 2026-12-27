import io
import json
import urllib.error
from http.client import IncompleteRead

import pytest

from backend.perf import load_test as perf


class Body(io.BytesIO):
    status = 200


def test_full_read_and_timestamp(monkeypatch):
    data = {"items": [{"id": str(i)} for i in range(10000, 9980, -1)]}
    response = Body(json.dumps(data).encode())
    stamps = iter([10, 20])

    def stamp():
        value = next(stamps)
        if value == 20:
            assert response.tell() == len(response.getvalue())
        return value

    monkeypatch.setattr(perf.time, "perf_counter_ns", stamp)
    monkeypatch.setattr(perf.urllib.request, "urlopen", lambda *a, **kw: response)
    row = perf.request_once("https://example.org", "latest")
    assert row.status == 200 and row.hits == 20 and not row.failure
    assert row.elapsed_ns == 10 and response.closed


def test_failed_transfers_and_wrong_results(monkeypatch):
    class Broken(Body):
        def read(self):
            raise IncompleteRead(b"abc")

    errors = [
        Broken(),
        Body(b'{"items":[]}'),
        Body(b"bad"),
        urllib.error.URLError(TimeoutError()),
        urllib.error.HTTPError("url", 503, "failed", {}, Body(b"busy")),
    ]

    def fetch(*args, **kwargs):
        response = errors.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(perf.urllib.request, "urlopen", fetch)
    rows = [perf.request_once("url", "latest") for _ in range(5)]
    assert [r.failure for r in rows] == [
        "transport",
        "mismatch",
        "invalid_json",
        "timeout",
        "",
    ]
    assert [r.status for r in rows] == [200, 200, 200, 0, 503]
    assert perf.summary(rows, True)["5xx_rate"] == 0.2
    assert not perf.summary(rows, True)["passed"]


def test_thresholds_and_replay(tmp_path):
    good = perf.Sample(1, 2_000_000_000, 200, 20, "")
    bad = perf.Sample(2, 2_100_000_000, 500, 0, "")
    assert perf.p95(list(range(1, 501))) == 475
    with pytest.raises(ValueError):
        perf.p95([])
    assert not perf.summary([good] * 499, True)["passed"]
    assert not perf.summary([good] * 500, False)["passed"]
    assert not perf.summary([good] * 990 + [bad] * 10, True)["passed"]
    assert perf.summary([good] * 991 + [bad] * 9, True)["passed"]
    (tmp_path / "run.json").write_text('{"warmup":60,"measure":300,"concurrency":20}')
    for name in perf.CASES:
        perf.save(tmp_path / f"{name}.csv.gz", [good] * 500)
        perf.save(tmp_path / f"{name}-warmup.csv.gz", [bad] * 500)
    assert all(v["passed"] for v in perf.report(tmp_path).values())

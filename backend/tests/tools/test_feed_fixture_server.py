"""I2-L02 #132: controllable local feed fixture service with versions/counts/reset."""

import json
import socket
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError

import pytest

from backend.app.harvest.feed import InvalidFeed, parse_feed
from backend.tools.feed_fixture_server import FixtureServer


def get(server: FixtureServer, path: str) -> bytes:
    with urllib.request.urlopen(server.base_url + path, timeout=5) as response:
        return response.read()


def control(server: FixtureServer, path: str, body: dict | None = None):
    data = json.dumps(body or {}).encode("utf-8") if body is not None else None
    request = urllib.request.Request(server.base_url + path, data=data, method="POST" if data is not None or path != "/_control/state" else "GET")
    if data is not None:
        request.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(request, timeout=5) as response:
        return json.loads(response.read())


def test_normal_rss_atom_version_switch_reset_and_counts():
    with FixtureServer(slow_delay=0.03) as server:
        rss_v1 = get(server, "/rss")
        atom_v1 = get(server, "/atom")
        assert next(iter(parse_feed(rss_v1, "rss").values()))["title"] == "Fixture RSS v1 first"
        assert next(iter(parse_feed(atom_v1, "atom").values()))["title"] == "Fixture Atom v1 first"
        assert json.loads(get(server, "/_control/counts")) == {"rss": 1, "atom": 1, "slow": 0, "bad": 0}

        control(server, "/_control/version", {"source": "rss", "version": 2})
        rss_v2 = get(server, "/rss")
        assert rss_v2 != rss_v1
        assert next(iter(parse_feed(rss_v2, "rss").values()))["title"] == "Fixture RSS v2 first"
        assert json.loads(get(server, "/_control/state"))["sources"]["rss"] == {
            "scenario": "ok", "version": 2, "delay": 0.0,
        }

        state = control(server, "/_control/reset", {})
        assert state["counts"] == {"rss": 0, "atom": 0, "slow": 0, "bad": 0}
        assert state["sources"]["rss"] == {"scenario": "ok", "version": 1, "delay": 0.0}
        assert get(server, "/rss") == rss_v1
        assert json.loads(get(server, "/_control/counts"))["rss"] == 1


def test_bad_feed_can_recover_and_reset_returns_to_fault():
    with FixtureServer() as server:
        with pytest.raises(InvalidFeed):
            parse_feed(get(server, "/bad"), "rss")
        recovered = control(server, "/_control/scenario", {"source": "bad", "scenario": "ok"})
        assert recovered["sources"]["bad"]["scenario"] == "ok"
        assert next(iter(parse_feed(get(server, "/bad"), "rss").values()))["title"] == "Fixture RSS v1 first"
        assert json.loads(get(server, "/_control/counts"))["bad"] == 2

        reset = control(server, "/_control/reset", {})
        assert reset["sources"]["bad"]["scenario"] == "bad"
        with pytest.raises(InvalidFeed):
            parse_feed(get(server, "/bad"), "rss")
        assert json.loads(get(server, "/_control/counts")) == {"rss": 0, "atom": 0, "slow": 0, "bad": 1}


def test_slow_delay_is_controllable_and_does_not_block_normal_source():
    with FixtureServer(slow_delay=1.0) as server:
        changed = control(server, "/_control/scenario", {"source": "slow", "scenario": "slow", "delay": 0.25})
        assert changed["sources"]["slow"]["delay"] == 0.25
        start = time.monotonic()
        assert next(iter(parse_feed(get(server, "/slow"), "rss").values()))["title"] == "Fixture RSS v1 first"
        assert time.monotonic() - start >= 0.22
        control(server, "/_control/reset", {})

        with ThreadPoolExecutor(max_workers=2) as pool:
            slow = pool.submit(get, server, "/slow")
            deadline = time.monotonic() + 2
            while json.loads(get(server, "/_control/counts"))["slow"] == 0:
                assert time.monotonic() < deadline
                time.sleep(0.01)
            normal_start = time.monotonic()
            normal = get(server, "/rss")
            normal_elapsed = time.monotonic() - normal_start
            assert normal_elapsed < 0.5
            assert not slow.done()
            assert b"Fixture RSS v1" in normal
            assert b"Fixture RSS v1" in slow.result(timeout=3)
        assert json.loads(get(server, "/_control/counts"))["slow"] == 1


def test_shutdown_endpoint_stops_server_and_releases_port():
    server = FixtureServer().start()
    port = server.port
    assert port is not None
    assert json.loads(get(server, "/_control/counts"))["rss"] == 0
    assert control(server, "/_control/shutdown", {}) == {"stopping": True}
    deadline = time.monotonic() + 3
    while True:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
        except OSError:
            break
        assert time.monotonic() < deadline
        time.sleep(0.02)
    server.close()


def test_invalid_control_requests_are_rejected():
    with FixtureServer() as server:
        with pytest.raises(HTTPError) as bad_version:
            control(server, "/_control/version", {"source": "rss", "version": 9})
        assert bad_version.value.code == 400
        with pytest.raises(HTTPError) as bad_scenario:
            control(server, "/_control/scenario", {"source": "missing", "scenario": "ok"})
        assert bad_scenario.value.code == 400

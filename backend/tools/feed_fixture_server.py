"""I2-L02 #132: local, controllable RSS/Atom subscription fixture server.

Start:
    python -m backend.tools.feed_fixture_server --host 127.0.0.1 --port 8765

Data endpoints: /rss, /atom, /slow, /bad.
Control endpoints (JSON): GET /_control/state, GET /_control/counts,
POST /_control/version, POST /_control/scenario, POST /_control/reset,
POST /_control/shutdown. The server is loopback-only by default and uses no
real credentials, business database, or external network.
"""

from __future__ import annotations

import argparse
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlsplit

SOURCES = ("rss", "atom", "slow", "bad")
VERSIONS = (1, 2)
SCENARIOS = ("ok", "slow", "bad")


def initial_sources(slow_delay: float) -> dict[str, dict[str, Any]]:
    return {
        "rss": {"scenario": "ok", "version": 1, "delay": 0.0},
        "atom": {"scenario": "ok", "version": 1, "delay": 0.0},
        "slow": {"scenario": "slow", "version": 1, "delay": slow_delay},
        "bad": {"scenario": "bad", "version": 1, "delay": 0.0},
    }


def rss(version: int) -> bytes:
    item = (
        "<item><guid>fixture-{v}-a</guid><title>Fixture RSS v{v} first</title>"
        "<link>https://articles.example.invalid/fixture-{v}-a</link>"
        "<description>Fixture version {v}.</description></item>"
        "<item><guid>fixture-{v}-b</guid><title>Fixture RSS v{v} second</title>"
        "<link>https://articles.example.invalid/fixture-{v}-b</link></item>"
    ).format(v=version)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<rss version="2.0"><channel><title>Fixture RSS v{v}</title>'
        '<link>https://feeds.example.invalid/fixture</link>'
        '<description>Controlled offline test feed</description>{item}</channel></rss>'
    ).format(v=version, item=item).encode("utf-8")


def atom(version: int) -> bytes:
    entries = (
        "<entry><id>fixture-atom-{v}-a</id><title>Fixture Atom v{v} first</title>"
        "<link rel=\"alternate\" href=\"https://articles.example.invalid/fixture-atom-{v}-a\"/>"
        "<updated>2026-12-31T08:00:00Z</updated><summary>Fixture version {v}.</summary></entry>"
        "<entry><id>fixture-atom-{v}-b</id><title>Fixture Atom v{v} second</title>"
        "<updated>2026-12-31T08:00:00Z</updated></entry>"
    ).format(v=version)
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<feed xmlns="http://www.w3.org/2005/Atom"><id>fixture-atom-feed-{v}</id>'
        '<title>Fixture Atom v{v}</title><updated>2026-12-31T08:00:00Z</updated>'
        '{entries}</feed>'
    ).format(v=version, entries=entries).encode("utf-8")


def bad_feed() -> bytes:
    return b'<?xml version="1.0"?><rss version="2.0"><channel><title>Broken fixture</title><item><title>not closed'


class FeedState:
    def __init__(self, slow_delay: float = 1.0):
        self._lock = threading.RLock()
        self._slow_delay = slow_delay
        self.reset()

    def reset(self) -> dict[str, Any]:
        with self._lock:
            self._sources = initial_sources(self._slow_delay)
            self._counts = {name: 0 for name in SOURCES}
            return self.snapshot_locked()

    def snapshot_locked(self) -> dict[str, Any]:
        return {"sources": {name: dict(value) for name, value in self._sources.items()},
                "counts": dict(self._counts)}

    def state(self) -> dict[str, Any]:
        with self._lock:
            return self.snapshot_locked()

    def counts(self) -> dict[str, int]:
        with self._lock:
            return dict(self._counts)

    def record(self, source: str) -> None:
        with self._lock:
            self._counts[source] += 1

    def configure(self, source: str, scenario: str | None = None,
                  version: int | None = None, delay: float | None = None) -> dict[str, Any]:
        if source not in SOURCES:
            raise ValueError("unknown source")
        if scenario is not None and scenario not in SCENARIOS:
            raise ValueError("scenario must be ok, slow or bad")
        if version is not None and (type(version) is not int or version not in VERSIONS):
            raise ValueError("version must be 1 or 2")
        if delay is not None:
            if isinstance(delay, bool) or not isinstance(delay, (int, float)) or not 0 <= delay <= 30:
                raise ValueError("delay must be between 0 and 30 seconds")
        with self._lock:
            target = self._sources[source]
            if scenario is not None:
                target["scenario"] = scenario
            if version is not None:
                target["version"] = version
            if delay is not None:
                target["delay"] = float(delay)
            return self.snapshot_locked()

    def read(self, source: str) -> tuple[bytes, str, float]:
        with self._lock:
            target = self._sources[source]
            scenario, version, delay = target["scenario"], target["version"], target["delay"]
        if scenario == "bad":
            return bad_feed(), "application/xml; charset=utf-8", 0.0
        payload = atom(version) if source == "atom" else rss(version)
        content_type = "application/atom+xml; charset=utf-8" if source == "atom" else "application/rss+xml; charset=utf-8"
        return payload, content_type, delay if scenario == "slow" else 0.0


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class FeedHandler(BaseHTTPRequestHandler):
    server_version = "DevForumFeedFixture/1.0"
    protocol_version = "HTTP/1.1"

    def handle(self) -> None:
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            # A timeout client can disconnect before reading the slow/error response.
            return

    def log_message(self, *args) -> None:  # keep test output free of noisy request logs
        return

    def _json(self, status: int, value: Any) -> None:
        body = json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict[str, Any]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if length < 0 or length > 16384:
            raise ValueError("invalid JSON body")
        raw = self.rfile.read(length) if length else b"{}"
        value = json.loads(raw.decode("utf-8"))
        if not isinstance(value, dict):
            raise ValueError("JSON body must be an object")
        return value

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        state: FeedState = self.server.state  # type: ignore[attr-defined]
        if path == "/_control/state":
            self._json(200, state.state())
            return
        if path == "/_control/counts":
            self._json(200, state.counts())
            return
        if path in ("/_control/reset", "/_control/shutdown"):
            self._json(405, {"error": "use POST"})
            return
        source = path.removeprefix("/")
        if source in SOURCES:
            state.record(source)
            payload, content_type, delay = state.read(source)
            if delay:
                time.sleep(delay)
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(payload)
            return
        self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        state: FeedState = self.server.state  # type: ignore[attr-defined]
        try:
            body = self._body()
            if path == "/_control/shutdown":
                self.close_connection = True
                try:
                    self._json(200, {"stopping": True})
                finally:
                    threading.Thread(target=self.server.shutdown, daemon=True).start()
            elif path == "/_control/reset":
                self._json(200, state.reset())
            elif path == "/_control/version":
                self._json(200, state.configure(
                    str(body.get("source")), version=_parse_version(body.get("version"))
                ))
            elif path == "/_control/scenario":
                delay = body.get("delay")
                self._json(200, state.configure(
                    str(body.get("source")), scenario=body.get("scenario"), delay=delay
                ))
            else:
                self._json(404, {"error": "not found"})
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            self.close_connection = True
            self._json(400, {"error": str(exc) or "invalid control request"})


def _parse_version(value: Any) -> int:
    if type(value) is int and value in VERSIONS:
        return value
    for version in VERSIONS:
        if value in (str(version), f"v{version}"):
            return version
    raise ValueError("version must be 1 or 2")


class FixtureServer:
    """In-process handle used by tests; ``with FixtureServer() as server``."""

    def __init__(self, host: str = "127.0.0.1", port: int = 0, slow_delay: float = 1.0):
        self.host = host
        self.requested_port = port
        self.state = FeedState(slow_delay)
        self.httpd: _Server | None = None
        self.thread: threading.Thread | None = None
        self.port: int | None = None

    def start(self) -> "FixtureServer":
        if self.httpd is not None:
            raise RuntimeError("close the existing server before starting it again")
        self.httpd = _Server((self.host, self.requested_port), FeedHandler)
        self.httpd.state = self.state  # type: ignore[attr-defined]
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self._serve, args=(self.httpd,), daemon=True)
        self.thread.start()
        return self

    @staticmethod
    def _serve(httpd: _Server) -> None:
        # shutdown() stops the loop but does not close the listening socket.
        # Both CLI and embedded control requests must release it before join().
        with httpd:
            httpd.serve_forever()

    def url(self, source: str) -> str:
        if self.port is None:
            raise RuntimeError("server is not started")
        return f"http://{self.host}:{self.port}/{source.lstrip('/')}"

    @property
    def base_url(self) -> str:
        if self.port is None:
            raise RuntimeError("server is not started")
        return f"http://{self.host}:{self.port}"

    def close(self) -> None:
        if self.httpd is not None:
            self.httpd.shutdown()
        if self.thread is not None:
            self.thread.join()
            self.thread = None
        self.httpd = None
        self.port = None

    def __enter__(self) -> "FixtureServer":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Controllable local subscription fixture server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--slow-delay", type=float, default=1.0, help="initial /slow delay in seconds")
    args = parser.parse_args(argv)
    if not 0 <= args.slow_delay <= 30:
        parser.error("--slow-delay must be between 0 and 30")
    server = FixtureServer(args.host, args.port, args.slow_delay).start()
    print(f"feed fixture server listening on http://{args.host}:{server.port}", flush=True)
    try:
        assert server.thread is not None
        server.thread.join()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

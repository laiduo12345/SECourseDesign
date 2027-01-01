"""#145. Test the approved images in two disposable Compose projects, without pulls."""

import argparse
import importlib.util
import json
import os
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT))
from backend.tools.feed_fixture_server import rss
from backend.tools.recovery_check import compare
from deploy.demo import certificate


def load_case(name, path):
    spec = importlib.util.spec_from_file_location(name, HERE.parent / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


k02 = load_case("k02", "137/smoke.py")
k06 = load_case("k06", "141/recovery.py")
HARVEST = ("--profile", "harvest")
UP = ("up", "-d", "--wait", "--no-build", "--pull", "never")


def port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return str(sock.getsockname()[1])


class Stack:
    def __init__(self, tls, proxy):
        self.proxy = proxy
        self.tls = tls
        self.name = "k10-" + secrets.token_hex(8)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("COMPOSE_")}
        self.api = self.env["DEVFORUM_API_IMAGE"]
        self.web = self.env["DEVFORUM_WEB_IMAGE"]
        self.db = self.env.get("DEVFORUM_DB_IMAGE") or "postgres:18"
        owner, app, csrf = [secrets.token_hex(24) for _ in range(3)]
        https_port, web_port = port(), port()
        while https_port == web_port:
            web_port = port()
        self.origin = "https://127.0.0.1:" + https_port
        self.env.update(
            COMPOSE_DISABLE_ENV_FILE="1",
            SMOKE_TLS=tls.as_posix(), SMOKE_PORT=https_port,
            DEVFORUM_WEB_PORT=web_port, DEVFORUM_PROXY_IP="10.239.145.4",
            POSTGRES_PASSWORD=owner, PUBLIC_ORIGIN=self.origin, CSRF_SECRET=csrf,
            MIGRATION_DATABASE_URL=f"postgresql+psycopg://postgres:{owner}@db:5432/devforum",
            DATABASE_URL=f"postgresql+psycopg://app:{app}@db:5432/devforum",
            EDGE_SUBNET="10.239.145.0/28", WEB_EDGE_IP="10.239.145.2", API_EDGE_IP="10.239.145.3",
            HARVEST_HOSTS="feeds.example.org",
        )
        self.command = ["docker", "compose", "-p", self.name, "-f", "compose.yaml"]
        if proxy:
            # #141 supplies only a fixture and an isolated worker. Exercise the
            # real host proxy template with Docker DNS in place of host loopback.
            template = (ROOT / "deploy/nginx/devforum.conf").read_text(encoding="utf-8")
            proxy_file = tls.parent / "proxy.conf"
            assert template.count("http://127.0.0.1:18445") == 1
            proxy_file.write_text(template.replace("http://127.0.0.1:18445", "http://web:80"),
                                  encoding="utf-8")
            self.env["SMOKE_PROXY"] = proxy_file.as_posix()
            self.command += ["-f", "docs/testing/i2/141/compose.recovery.yaml",
                             "-f", "deploy/compose.server.yaml",
                             "-f", "docs/testing/i2/145/compose.proxy.yaml"]
        else:
            self.command += ["-f", "docs/testing/i2/145/compose.smoke.yaml"]
        self.browser = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=tls / "fullchain.pem")),
        )

    def compose(self, *args, stdin="", expected=0):
        result = subprocess.run([*self.command, *args], cwd=ROOT, env=self.env,
                                input=stdin.encode(), stdout=subprocess.PIPE, timeout=180)
        if result.returncode != expected:
            raise RuntimeError(f"Compose {args[0]} exited {result.returncode}, expected {expected}")
        return result.stdout.decode().strip()

    def sql(self, statement):
        return self.compose("exec", "-T", "db", "psql", "-U", "postgres", "-d", "devforum",
                            "-qAt", "-v", "ON_ERROR_STOP=1", stdin=statement)

    def run(self, script, expected=0):
        self.compose(*HARVEST, "run", "--rm", "-T", "--no-deps", "worker", "python", "-u", "-",
                     stdin=script, expected=expected)

    def check_config(self):
        config = json.loads(self.compose(*HARVEST, "config", "--format", "json"))
        services = config["services"]
        assert all(not s.get("build") for s in services.values())
        assert all(not s.get("ports") for n, s in services.items() if n not in ("proxy", "web"))
        assert config["networks"]["egress"]["internal"]
        assert services["worker"]["image"] == services["api"]["image"] == self.api
        assert services["web"]["image"] == self.web
        assert services["db"]["image"] == self.db
        for service in services.values():
            for binding in service.get("ports", []):
                assert binding["host_ip"] == "127.0.0.1"
        if self.proxy:
            assert services["web"]["ports"][0]["target"] == 80
            assert services["web"]["environment"]["DEVFORUM_PROXY_IP"] == "10.239.145.4"
        else:
            assert services["web"]["ports"][0]["target"] == 443
            assert services["worker"]["command"] == ["python", "-m", "app.harvest.worker"]

    def get(self, path):
        request = urllib.request.Request(self.origin + path, headers={"X-Real-IP": "192.0.2.123"})
        with self.browser.open(request, timeout=10) as response:
            assert response.status == 200
            return response.read()

    def check_https(self):
        for attempt in range(20):
            try:
                assert json.loads(self.get("/api/v1/session"))["csrfToken"]
                break
            except (urllib.error.URLError, OSError):
                if attempt == 19:
                    raise
                time.sleep(0.5)
        home = self.get("/")
        assert b"<html" in home.lower() and self.get("/posts/1") == home
        try:
            self.get("/api/v1/nonexistent-test-route")
        except urllib.error.HTTPError as error:
            assert error.code == 404 and isinstance(json.load(error), dict)
        else:
            raise AssertionError("unknown API path returned a page")
        if self.proxy:
            assert self.get("/health/feed.rss").strip() == rss(1)
            for _ in range(10):
                logs = self.compose("logs", "--no-color", "web")
                if " GET 404 " in logs:
                    break
                time.sleep(0.2)
            assert " GET 404 " in logs
            assert "192.0.2.123 GET" not in logs and "10.239.145.4 GET" not in logs
        print("HTTPS session, SPA fallback, API 404 and proxy checks passed")


# Only this disposable project can reach #132. No production egress changes.
INTERRUPT = """
import os
from urllib.parse import urlsplit
from sqlalchemy import create_engine
from app.harvest import worker, egress
from app.intake.harvest import accept_item
def fetch(url):
    assert url == 'http://fixture/rss'
    return egress._read(urlsplit(url), 8001, 'fixture')
def stop(run, key):
    os._exit(86)
worker.tick(create_engine(os.environ['DATABASE_URL'], hide_parameters=True),
            fetch, accept_item, after_item=stop)
"""

SNAPSHOT = """
    SELECT jsonb_build_object(
        'id', r.id, 'batch', r.batch_key, 'status', r.status, 'lease', r.lease_until,
        'items', jsonb_agg(jsonb_build_object(
            'key', h.input_key, 'snapshot', h.snapshot, 'receipt', i.id,
            'initial', i.initial_outcome, 'current', i.outcome, 'candidate', i.candidate_id,
            'resource', i.resource_id, 'post', p.id
        ) ORDER BY h.input_key)
    ) FROM harvest_runs r JOIN harvest_items h ON h.run_id=r.id
      LEFT JOIN intake_records i USING (run_id, input_key)
      LEFT JOIN posts p ON p.resource_id=i.resource_id
    GROUP BY r.id
"""


def check_worker(stack):
    compose, sql = stack.compose, stack.sql
    compose(*UP)
    assert set(compose("ps", "--services").splitlines()) == {"web", "api", "db"}
    stack.check_https()
    session = k06.site(stack.origin, stack.tls)
    member = session("/session")["memberId"]
    compose(*HARVEST, *UP, "worker")
    assert session("/session")["memberId"] == member
    ids = [compose(*HARVEST, "ps", "-q", name) for name in ("api", "worker", "db", "web")]
    images = subprocess.check_output(
        ["docker", "inspect", "--format", "{{.Image}} {{len .HostConfig.PortBindings}}", *ids],
        text=True,
    ).splitlines()
    assert images[0] == images[1] and all(x.endswith(" 0") for x in images[:3])
    for actual, tag in zip(images, (stack.api, stack.api, stack.db, stack.web), strict=True):
        expected = subprocess.check_output(
            ["docker", "image", "inspect", "--format", "{{.Id}}", tag], text=True,
        ).strip()
        assert actual.split()[0] == expected
    print("Verified runtime images, API/Worker ID and zero host ports:", images[0])
    print("Container memory sample, not a peak:")
    subprocess.run(["docker", "stats", "--no-stream", "--format", "{{.Name}} {{.MemUsage}}", *ids],
                   timeout=30, check=True)
    compose(*HARVEST, "stop", "worker")
    compose(*HARVEST, "run", "--rm", "-T", "--no-deps", "-e", "HARVEST_HOSTS=",
            "worker", expected=1)
    compose(*HARVEST, *UP, "fixture")
    sql("""
        INSERT INTO boards(name) VALUES ('backend');
        INSERT INTO sources(feed_url,name,protocol,domain,reputation,policy,
                            interval_minutes,default_board_id) VALUES
            ('http://fixture/rss','K10','rss','DB',0,'review',60,1);
    """)
    stack.run(INTERRUPT, expected=86)
    before = json.loads(sql(SNAPSHOT))
    assert before["status"] == "running" and before["lease"] and len(before["items"]) == 2
    first, = (i for i in before["items"] if i["receipt"] is not None)
    assert first["initial"] == "pending" and first["candidate"]
    manifest = {"id": before["id"], "batch": before["batch"],
                "items": [{"key": i["key"], "snapshot": i["snapshot"]} for i in before["items"]]}
    k02.check_site(stack.origin, stack.tls)
    # Only the already persisted manifest may be used by the real restarted
    # worker. It has neither an exception to public egress nor access to #132.
    compose(*HARVEST, "stop", "fixture")
    assert sql("""
        UPDATE harvest_runs SET lease_until=clock_timestamp() - interval '1 second'
        WHERE status='running' RETURNING id
    """) == str(before["id"])
    compose(*HARVEST, *UP, "worker")
    for _ in range(30):
        if sql("SELECT status FROM harvest_runs") == "completed":
            break
        time.sleep(1)
    after = json.loads(sql(SNAPSHOT))
    report = compare(manifest, before, after)
    print("DEP-T3", json.dumps(report, sort_keys=True, ensure_ascii=True))
    assert after["status"] == "completed" and after["lease"] is None
    assert report["ok"] and len(report["added"]) == 1 and first in after["items"]
    assert report["firstCounts"]["after"]["pending"] == 2
    for table in ("resource_addresses", "intake_records", "candidates"):
        assert sql(f"SELECT count(*) FROM {table}") == "2"
    assert sql("SELECT count(*) FROM posts WHERE resource_id IS NOT NULL") == "0"
    print("Two RSS inputs, one missing receipt recovered, no automatic publication")
    for service in ("api", "worker", "db", "web"):
        # Linux cgroup v2 tracks the high-water mark for this container lifetime.
        # The restarted worker's value covers recovery, not the previous process.
        peak = compose(*HARVEST, "exec", "-T", service, "sh", "-c",
                       "cat /sys/fs/cgroup/memory.peak 2>/dev/null || echo unavailable")
        print("Container memory peak (bytes)", service, peak)


def check_proxy(stack):
    stack.compose(*HARVEST, *UP, "proxy", "fixture")
    stack.check_https()

    def run(script, expected=0):
        stack.run(k06.WORKER + script, expected=expected)

    # Original #141 lease race, failure isolation and replay assertions (3 + 2 items).
    k06.exercise(stack.sql, run, stack.compose, stack.origin, stack.tls)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config-only", action="store_true", help="only render and check both test configurations")
    args = parser.parse_args()
    if not __debug__:
        raise SystemExit("Run without -O so all acceptance checks are active")
    assert (ROOT / "deploy/nginx/feed.rss").read_bytes().strip() == rss(1)
    with tempfile.TemporaryDirectory(prefix="k10-") as tmp:
        tls = Path(tmp) / "tls"
        certificate(tls)
        for proxy, check in ((False, check_worker), (True, check_proxy)):
            stack = Stack(tls, proxy)
            stack.check_config()
            print("checked", stack.name, check.__name__)
            if args.config_only:
                continue
            try:
                check(stack)
            finally:
                stack.compose(*HARVEST, "down", "-v", "--remove-orphans")
                print("cleaned up", stack.name)


if __name__ == "__main__":
    main()

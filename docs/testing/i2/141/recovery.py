"""DEP-T3. Run from a local checkout, using only a disposable Compose project."""

import http.cookiejar
import json
import os
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT))
from deploy.demo import certificate


# This script runs inside an isolated Linux worker container. The two test URLs
# are the only exception to the public egress policy, only in this test process.
WORKER = """
import logging, os
from urllib.parse import urlsplit
from sqlalchemy import create_engine
from app.harvest import worker, egress
from app.intake.harvest import accept_item
logging.basicConfig(level=logging.INFO)
egress.TIMEOUT = 1
def fetch(url):
    assert url in ('http://fixture/feed.rss', 'http://fixture/feed.atom')
    return egress._read(urlsplit(url), 8001, 'fixture')
def engine():
    return create_engine(os.environ['DATABASE_URL'], hide_parameters=True)
"""

STOP = """
def stop(run, key):
    print('after commit, before confirmation', run, key)
    os._exit(86)
db = engine()
assert worker.tick(db, fetch, accept_item) == 1
worker.tick(db, fetch, accept_item, after_item=stop)
"""

RACE = """
import multiprocessing as mp
ctx = mp.get_context('fork')
gate = ctx.Barrier(2, timeout=10)
results = ctx.Queue()
def compete():
    db = engine()
    gate.wait()
    results.put(worker.tick(db, fetch, accept_item))
    db.dispose()
children = [ctx.Process(target=compete) for i in range(2)]
for child in children:
    child.start()
for child in children:
    child.join(20)
    assert child.exitcode == 0
assert {results.get(timeout=5), results.get(timeout=5)} == {None, 2}
print('two workers, one claim for run 2')
"""

SNAPSHOT = """
    SELECT jsonb_build_object(
      'id',r.id, 'batch',r.batch_key, 'status',r.status, 'lease',r.lease_until,
      'items',jsonb_agg(jsonb_build_object(
          'key',h.input_key, 'snapshot',h.snapshot, 'receipt',i.id,
          'initial',i.initial_outcome, 'current',i.outcome, 'candidate',i.candidate_id,
          'resource',i.resource_id, 'url',a.normalized_url, 'post',p.id,
          'versions',(SELECT count(*) FROM resource_versions WHERE resource_id=i.resource_id)
      ) ORDER BY h.input_key)
    ) FROM harvest_runs r JOIN harvest_items h ON h.run_id=r.id
      LEFT JOIN intake_records i USING (run_id, input_key)
      LEFT JOIN resource_addresses a ON a.id=i.address_id
      LEFT JOIN posts p ON p.resource_id=i.resource_id AND p.publication_state='public'
    WHERE r.id=2 GROUP BY r.id
"""


def site(origin, tls):
    browser = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
        urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=tls / "fullchain.pem")),
    )

    def call(path, body=None, key=None):
        headers = {"Origin": origin}
        if body is not None or key:
            headers.update({
                "Idempotency-Key": key or secrets.token_hex(12),
                "X-CSRF-Token": call("/session")["csrfToken"],
                "Content-Type": "application/json",
            })
        data = json.dumps(body).encode() if body is not None else b"" if key else None
        req = urllib.request.Request(origin + "/api/v1" + path, data, headers)
        with browser.open(req, timeout=10) as response:
            if path.endswith("/retry"):
                assert response.status == 202
            return json.load(response)

    credentials = {"login": "operator", "password": secrets.token_hex(16)}
    call("/members", credentials)
    call("/session", credentials)
    return call


def exercise(sql, run, compose, origin, tls):
    sql("""
        INSERT INTO boards(name) VALUES ('backend');
        INSERT INTO sources(feed_url,name,protocol,domain,reputation,policy,
                            interval_minutes,default_board_id,next_run_at) VALUES
        ('http://fixture/feed.atom','slow','atom','DB',60,'review',60,1,statement_timestamp()),
        ('http://fixture/feed.rss','good','rss','DB',80,'auto',60,1,statement_timestamp());
    """)
    run(STOP, expected=86)
    before = json.loads(sql(SNAPSHOT))
    print("interrupted", json.dumps(before, ensure_ascii=False))
    assert before["status"] == "running" and before["lease"] and len(before["items"]) == 3
    first, = (item for item in before["items"] if item["receipt"])
    call = site(origin, tls)
    assert call("/posts")["items"][0]["id"] == str(first["post"])
    assert call("/posts/" + str(first["post"]))["summary"]["title"] == first["snapshot"]["title"]
    print("worker exit=86, HTTPS list and detail readable")
    sql("INSERT INTO member_roles SELECT id, 'admin' FROM members WHERE login='operator'")
    receipt = "/receipts/" + str(first["receipt"])
    original = call(receipt)
    run("""
db = engine()
for expected in (1, 1, 1, None):
    assert worker.tick(db, fetch, accept_item) == expected
""")
    assert sql("SELECT status,retry_count,failure FROM harvest_runs WHERE id=1") == "failed|3|读取超时"
    assert compose("logs", "--no-color", "fixture").count("request /feed.atom") == 4
    # Shorten only the abandoned test lease and let the DB clock pass its deadline.
    deadline = sql("""
        UPDATE harvest_runs SET lease_until=clock_timestamp()+interval '1 second'
         WHERE id=2 AND status='running' RETURNING lease_until
    """)
    assert deadline
    time.sleep(1.1)
    print("expired test deadline", deadline)
    run(RACE)
    after = json.loads(sql(SNAPSHOT))
    assert after["status"] == "completed" and after["lease"] is None
    assert (before["id"], before["batch"]) == (after["id"], after["batch"])
    assert first in after["items"] and call(receipt) == original
    assert [(i["key"], i["snapshot"]) for i in before["items"]] == [
        (i["key"], i["snapshot"]) for i in after["items"]
    ]
    assert len({i["receipt"] for i in after["items"] if i["receipt"]}) == 3
    for table in ("resource_addresses", "resources", "resource_versions", "posts"):
        assert sql(f"SELECT count(*) FROM {table}") == "2"
    print("recovered", json.dumps(after, ensure_ascii=False))
    pending, = (i for i in after["items"] if i["current"] == "pending")
    decision = call(f"/candidates/{pending['candidate']}/decision", {"action": "return", "reason": "缺链接"})
    assert decision["outcome"] == "returned"
    pending["current"] = "returned"
    assert json.loads(sql(SNAPSHOT)) == after
    print("first counts published=2 pending=1, current published=2 returned=1")

    path = "/harvest-runs/1/retry"
    assert call(path, key="restore") == {"runId": "1", "status": "queued"}
    run("assert worker.tick(engine(), fetch, accept_item) == 1")
    assert call(path, key="restore") == {"runId": "1", "status": "completed"}
    assert sql("SELECT count(*) FROM intake_records WHERE run_id=1") == "2"
    assert sql("SELECT count(*) FROM audit_logs WHERE action='retry'") == "1"
    assert sql("SELECT count(*) FROM harvest_runs") == "2"
    assert json.loads(sql(SNAPSHOT)) == after
    logs = compose("logs", "--no-color", "fixture")
    assert logs.count("request /feed.atom") == 5 and logs.count("request /feed.rss") == 1
    print("RSS=1, Atom=4 timeouts + 1 recovery, 2 runs, 1 manual retry, 5 receipts")


def main(tls):
    certificate(tls)
    with socket.socket() as port:
        port.bind(("127.0.0.1", 0))
        origin = f"https://127.0.0.1:{port.getsockname()[1]}"
    project = "k06-" + secrets.token_hex(6)
    print("project", project, flush=True)
    owner, app, csrf = [secrets.token_hex(24) for _ in range(3)]
    env = {k: v for k, v in os.environ.items() if not k.startswith("COMPOSE_")}
    env.update(
        COMPOSE_DISABLE_ENV_FILE="1", SMOKE_TLS=tls.as_posix(), SMOKE_PORT=origin.split(":")[-1],
        POSTGRES_PASSWORD=owner, PUBLIC_ORIGIN=origin, CSRF_SECRET=csrf,
        MIGRATION_DATABASE_URL=f"postgresql+psycopg://postgres:{owner}@db:5432/devforum",
        DATABASE_URL=f"postgresql+psycopg://app:{app}@db:5432/devforum",
        EDGE_SUBNET="10.239.141.0/28", WEB_EDGE_IP="10.239.141.2", API_EDGE_IP="10.239.141.3",
    )

    def compose(*args, stdin="", expected=0, capture=True):
        result = subprocess.run(
            ["docker", "compose", "-p", project, "-f", "compose.yaml", "-f",
             "docs/testing/i2/141/compose.recovery.yaml", "--profile", "harvest", *args],
            cwd=ROOT, env=env, input=stdin.encode(), stdout=subprocess.PIPE if capture else None,
        )
        if result.returncode != expected:
            raise RuntimeError(f"{args[0]} exited with {result.returncode}, expected {expected}")
        return result.stdout.decode().strip() if capture else None

    def sql(statement):
        return compose("exec", "-T", "db", "psql", "-U", "postgres", "-d", "devforum",
                       "-qAt", "-v", "ON_ERROR_STOP=1", stdin=statement)

    def run(script, expected=0):
        print(compose("run", "--rm", "-T", "--no-deps", "worker",
                      stdin=WORKER + script, expected=expected))

    try:
        compose("up", "-d", "--build", "--wait", "web", "fixture", capture=False)
        exercise(sql, run, compose, origin, tls)
    finally:
        compose("down", "-v", "--rmi", "local")
        for name in (project + "-api", project + "-web"):
            if subprocess.check_output(["docker", "image", "ls", "-q", name]).strip():
                subprocess.run(["docker", "image", "rm", name], check=True, stdout=subprocess.PIPE)
        print("cleaned up", project)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="k06-") as work:
        main(Path(work))

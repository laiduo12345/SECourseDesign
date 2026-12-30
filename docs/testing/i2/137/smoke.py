"""Run the K02 smoke check in a fresh local Compose project, then discard only that project."""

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


def check_site(origin, tls):
    def account(name):
        browser = urllib.request.build_opener(
            urllib.request.ProxyHandler({}),
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
            urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=tls / "fullchain.pem")),
        )

        def call(path, payload=None, **extra):
            headers = {"Origin": origin}
            data = None
            if payload is not None:
                headers.update({
                    "Content-Type": "application/json",
                    "X-CSRF-Token": call("/session")["csrfToken"],
                    "Idempotency-Key": secrets.token_hex(8),
                    **extra,
                })
                data = json.dumps(payload).encode()
            req = urllib.request.Request(origin + "/api/v1" + path, data, headers)
            with browser.open(req, timeout=10) as response:
                return json.load(response)

        creds = {"login": name, "password": secrets.token_hex(16)}
        call("/members", creds)
        call("/session", creds)
        return call

    author, reader = account("author"), account("reader")
    draft = author("/drafts", {
        "kind": "article", "title": "K02", "boardId": "1", "bodyMarkdown": "K02 smoke article",
    })
    post = author("/drafts/" + draft["draftId"] + "/publication", {}, **{"X-Draft-Version": "1"})
    path = "/posts/" + post["postId"]
    assert reader(path)["bodyMarkdown"] == "K02 smoke article"
    assert reader("/posts")["items"][0]["id"] == post["postId"]
    reader(path + "/comments", {"body": "reply"})
    assert author("/inbox")["items"][0]["kind"] == "reply"
    print("HTTPS after worker stop: publish, list, detail, reply and inbox passed")


def smoke(tls):
    certificate(tls)
    with socket.socket() as port:
        port.bind(("127.0.0.1", 0))
        origin = f"https://127.0.0.1:{port.getsockname()[1]}"
    project = "k02-" + secrets.token_hex(6)
    owner, app, csrf = [secrets.token_hex(24) for _ in range(3)]
    env = {k: v for k, v in os.environ.items() if not k.startswith("COMPOSE_")}
    env.update(
        COMPOSE_DISABLE_ENV_FILE="1", SMOKE_TLS=tls.as_posix(), SMOKE_PORT=origin.split(":")[-1],
        POSTGRES_PASSWORD=owner, PUBLIC_ORIGIN=origin, CSRF_SECRET=csrf,
        MIGRATION_DATABASE_URL=f"postgresql+psycopg://postgres:{owner}@db:5432/devforum",
        DATABASE_URL=f"postgresql+psycopg://app:{app}@db:5432/devforum",
        EDGE_SUBNET="10.239.137.0/28", WEB_EDGE_IP="10.239.137.2", API_EDGE_IP="10.239.137.3",
    )

    def compose(*args, stdin="", capture=True):
        result = subprocess.run(
            ["docker", "compose", "-p", project, "-f", "compose.yaml", "-f",
             "docs/testing/i2/137/compose.smoke.yaml", *args],
            cwd=ROOT, env=env, input=stdin.encode(), stdout=subprocess.PIPE if capture else None,
            check=True,
        )
        return result.stdout.decode().strip() if capture else None

    def sql(statement):
        return compose("exec", "-T", "db", "psql", "-U", "postgres", "-d", "devforum",
                       "-qAt", "-v", "ON_ERROR_STOP=1", stdin=statement)

    profile = ("--profile", "harvest")
    try:
        compose("up", "-d", "--build", "--wait", capture=False)
        assert set(compose("ps", "--services").splitlines()) == {"web", "api", "db"}
        sql("""
            INSERT INTO boards(name) VALUES ('backend');
            INSERT INTO sources(feed_url,name,protocol,domain,reputation,enabled,
                                interval_minutes,default_board_id) VALUES
            ('http://fixture/manifest.json','bad','rss','DB',50,true,60,1),
            ('http://fixture/feed.rss','rss','rss','DB',60,true,60,1),
            ('http://fixture/feed.atom','atom','atom','DB',60,true,60,1),
            ('http://fixture/off','stopped','rss','DB',80,false,60,1);
        """)
        compose(*profile, "up", "-d", "--wait", "worker")
        ids = [compose(*profile, "ps", "-q", name) for name in ("api", "worker", "db")]
        images = subprocess.check_output(
            ["docker", "inspect", "--format", "{{.Image}} {{len .HostConfig.PortBindings}}", *ids],
            text=True,
        ).splitlines()
        assert images[0] == images[1] and all(row.endswith(" 0") for row in images)
        print("API + worker image and host port count", images[0])
        for _ in range(30):
            if sql("""
                SELECT (SELECT count(*) FROM harvest_items) = 5
                   AND (SELECT count(*) FROM harvest_runs WHERE lease_until IS NULL) = 3
            """) == "t":
                break
            time.sleep(1)
        else:
            raise AssertionError("no complete feed manifest")
        compose(*profile, "stop", "worker")
        output = sql("""
            SELECT source_id,status,count(input_key),COALESCE(failure,'')
            FROM harvest_runs LEFT JOIN harvest_items ON id=run_id GROUP BY id ORDER BY source_id
        """).splitlines()
        print("run results", output)
        assert len(output) == 3 and output[0] == "1|failed|0|订阅格式错误"
        assert output[1].split("|")[2] == "3" and output[2].split("|")[2] == "2"
        expected = "completed" if (ROOT / "backend/app/intake/harvest.py").exists() else "running"
        assert all(row.split("|")[1] == expected for row in output[1:])
        if expected == "completed":
            assert sql("SELECT count(*) FROM intake_records WHERE run_id IS NOT NULL") == "5"
        logs = compose(*profile, "logs", "--no-color", "worker")
        assert all(value not in logs for value in (owner, app, csrf, "fixture/", "articles.example.org"))
        requests = compose(*profile, "logs", "--no-color", "fixture")
        assert requests.count("GET /") == 3 and "/off" not in requests
        print("request count 3, disabled count 0")
        check_site(origin, tls)
    finally:
        compose(*profile, "down", "-v", "--rmi", "local")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="k02-") as work:
        smoke(Path(work))

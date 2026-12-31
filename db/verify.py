"""Run from any directory with Python 3.10+ and Docker. No host DB required."""
import hashlib
import secrets
import subprocess as sp
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
IMAGE = "postgres@sha256:3a82e1f56c8f0f5616a11103ac3d47e632c3938698946a7ad26da0df1334744a"


def run(*args, sql=None):
    p = sp.run(
        ["docker", *args], input=sql, encoding="utf-8", capture_output=True, timeout=90, check=False
    )
    if p.returncode:
        raise RuntimeError(p.stderr or p.stdout)
    return p.stdout.strip()


def client(cid, db="check1", app="test"):
    return ["exec", "-i", "-e", "PGAPPNAME=" + app, cid,
            "psql", "-XqAt", "-U", "postgres", "-d", db, "-v", "ON_ERROR_STOP=1",
            "-v", "VERBOSITY=verbose"]


def race(cid, label, insert, count, commit):
    # B must actually wait for A. A timeout or an unrelated SQL error is a test failure.
    a = sp.Popen(["docker", *client(cid, app="writer_a")], stdin=sp.PIPE,
                 stdout=sp.PIPE, stderr=sp.PIPE, encoding="utf-8")
    b = None
    try:
        a.stdin.write("BEGIN; SET LOCAL idle_in_transaction_session_timeout='25s';\n" +
                      insert + ";\nSELECT 'ready';\n")
        a.stdin.flush()
        if a.stdout.readline().strip() != "ready":
            raise RuntimeError("writer A failed to insert")
        b = sp.Popen(["docker", *client(cid, app="writer_b"), "-c", insert],
                     stdin=sp.DEVNULL, stdout=sp.PIPE, stderr=sp.PIPE, encoding="utf-8")
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            blocked = run(*client(cid), sql="""
                SELECT count(*) FROM pg_stat_activity b
                JOIN pg_stat_activity a ON a.pid = ANY(pg_blocking_pids(b.pid))
                WHERE a.application_name='writer_a' AND b.application_name='writer_b';
            """)
            if blocked == "1":
                break
            if b.poll() is not None:
                raise RuntimeError("writer B did not block: " + str(b.communicate()))
            time.sleep(.08)
        else:
            raise RuntimeError("lock wait not observed")
        _, err = a.communicate("COMMIT;\n" if commit else "ROLLBACK;\n", timeout=10)
        if a.returncode:
            raise RuntimeError(err)
        _, err = b.communicate(timeout=10)
        if (commit and (not b.returncode or "23505" not in err)) or (not commit and b.returncode):
            raise RuntimeError("unexpected writer B result: " + err)
        if run(*client(cid), sql=count) != "1":
            raise RuntimeError("expected one row after race")
        print(label, "A commits, B conflicts" if commit else "A rolls back, B succeeds", "PASS")
    finally:
        for process in (a, b):
            if process is not None and process.poll() is None:
                process.kill()
                process.wait()


def check(cid):
    for _ in range(90):
        try:
            run("exec", cid, "pg_isready", "-U", "postgres", "-h", "127.0.0.1")
            break
        except RuntimeError:
            time.sleep(.4)
    else:
        raise RuntimeError("PostgreSQL startup timeout")
    print("PostgreSQL", run(*client(cid, "postgres"), sql="SHOW server_version;"))
    schema = (ROOT / "schema.sql").read_text(encoding="utf-8")
    print("DDL SHA256", hashlib.sha256(schema.encode()).hexdigest())
    signature = None
    for db in ("check1", "check2"):
        run(*client(cid, "postgres"), sql="CREATE DATABASE " + db)
        run(*client(cid, db), sql=schema)
        catalog = run(*client(cid, db), sql="""
            SELECT table_name,column_name,udt_name,is_nullable,is_identity,column_default
            FROM information_schema.columns WHERE table_schema='public' ORDER BY 1,2;
            SELECT conrelid::regclass,contype,pg_get_constraintdef(oid)
            FROM pg_constraint WHERE connamespace='public'::regnamespace ORDER BY 1,2,3;
            SELECT indexdef FROM pg_indexes WHERE schemaname='public' ORDER BY 1;
        """)
        current = sorted(catalog.splitlines())
        if signature is not None and signature != current:
            raise RuntimeError("schema catalog drift")
        signature = current
        totals = run(*client(cid, db), sql="""
            SELECT count(DISTINCT table_name), count(*) FROM information_schema.columns
            WHERE table_schema = 'public';
        """)
        if totals != "53|290":
            raise RuntimeError("unexpected table and column counts: " + totals)
        run(*client(cid, db), sql=(ROOT / "checks.sql").read_text(encoding="utf-8"))
        print(db, totals, "schema and constraint checks PASS")
    for n, commit in [(2, True), (3, False)]:
        for label, table, fields, vals, where in [
            ("URL", "resource_addresses", "normalized_url", f"'https://example.org/race/{n}'",
             f"normalized_url='https://example.org/race/{n}'"),
            ("vote", "vote_submissions", "post_id,member_id,direction,eligibility,status",
             f"{n},2,'positive','regular','effective'", f"post_id={n} AND member_id=2 AND ended_at IS NULL"),
            ("closure", "moderation_decisions", "report_id,operator_id,post_id,kind,action,reason",
             f"{n},3,{n},'close','hide_post','spam'", f"report_id={n} AND kind='close'"),
        ]:
            race(cid, label, f"INSERT INTO {table}({fields}) VALUES ({vals})",
                 f"SELECT count(*) FROM {table} WHERE {where}", commit)


if __name__ == "__main__":
    container = run("run", "--pull=never", "--rm", "--network", "none", "-d",
                    "--tmpfs", "/var/lib/postgresql", "-e",
                    "POSTGRES_PASSWORD=" + secrets.token_hex(24), IMAGE)
    try:
        check(container)
    finally:
        run("stop", "-t", "3", container)

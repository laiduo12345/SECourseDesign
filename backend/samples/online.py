"""Explicit operations for the persistent I2 demo. See deploy/SAMPLES.md."""

import argparse
import json
import os
from pathlib import Path
import re
import sys

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.pool import NullPool

from backend.samples.online_seed import ORIGIN, initialize, password_for
from backend.samples.online_smoke import read_site, report_sources, smoke_feed

KEY_FILE = Path("/run/secrets/online_seed_key")


def read_key(stream):
    key = stream.read().rstrip(b"\r\n")
    if not re.fullmatch(rb"[!-~]{32,}", key):
        raise ValueError("expected one random printable master key")
    return key


def show_password(login):
    # A one-off interactive operator container is the only consumer of this file.
    if (not sys.stdin.isatty() or not sys.stdout.isatty() or os.environ.get("CI")
            or os.environ.get("GITHUB_ACTIONS") or not re.fullmatch(r"[a-z]+", login)):
        raise RuntimeError("interactive terminal required")
    with KEY_FILE.open("rb") as stream:
        print(password_for(read_key(stream), login))


def online_url(raw):
    url = make_url(raw)
    if (url.drivername, url.host, url.port or 5432, url.database, url.username) != (
        "postgresql+psycopg", "db", 5432, "devforum", "app"
    ) or url.query:
        raise ValueError("unexpected deployment database")
    return url


def run(action, key):
    if os.environ.get("PUBLIC_ORIGIN") != ORIGIN:
        raise ValueError("unexpected public origin")
    if action == "read":
        return read_site(key)
    engine = create_engine(online_url(os.environ["DATABASE_URL"]), poolclass=NullPool,
                           hide_parameters=True)
    try:
        with engine.begin() as db:
            db.exec_driver_sql("SET LOCAL search_path=public")
            db.exec_driver_sql("SET LOCAL lock_timeout='10s'")
            target = db.exec_driver_sql("SELECT current_database(),current_schema(),current_user").one()
            if tuple(target) != ("devforum", "public", "app"):
                raise RuntimeError("database identity mismatch")
            if action == "init":
                version = db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
                from alembic.script import ScriptDirectory
                migrations = Path(__file__).resolve().parents[1] / "migrations"
                if version != ScriptDirectory(str(migrations)).get_current_head():
                    raise RuntimeError("unexpected I2 schema")
                return {"initialized": initialize(db, key)}
        result = {}
        if action == "smoke":
            result.update(read_site(key))
            result.update(smoke_feed(engine))
        result["sources"] = report_sources(engine, wait=90 if action == "smoke" else 0)
        return result
    finally:
        engine.dispose()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name in ("init", "read", "smoke", "status"):
        commands.add_parser(name)
    commands.add_parser("password").add_argument("login")
    args = parser.parse_args()
    try:
        if args.action == "password":
            show_password(args.login)
            return
        key = None if args.action == "status" else read_key(sys.stdin.buffer)
        result = run(args.action, key)
    except Exception as error:
        # Never emit a traceback, response body, SQL parameter or URL from this CLI.
        print(json.dumps({"ok": False, "action": args.action, "error": type(error).__name__}))
        raise SystemExit(1) from None
    print(json.dumps({"ok": True, **result}))


if __name__ == "__main__":
    main()

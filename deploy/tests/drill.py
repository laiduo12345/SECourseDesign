"""Linux CI only. Exercise rollback and restore on an isolated PostgreSQL stack."""
import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tempfile
from unittest.mock import patch
from urllib.request import urlopen

from deploy import bundle, release


REPO = Path(__file__).resolve().parents[2]
# Compare the approved public revisions, current adoptions and audit identities.
# Only the counts leave this process.
RECORDS = """
SELECT version_num FROM alembic_version;
SELECT 'post',id,resource_id,public_revision FROM posts
 WHERE resource_id IS NOT NULL ORDER BY id;
SELECT 'adoption',id,question_id,answer_no FROM adoptions
 WHERE ended_at IS NULL ORDER BY id;
SELECT 'audit',id,action FROM audit_logs ORDER BY id;
"""


def exercise(root, images):
    project = "drill-" + secrets.token_hex(5)
    password = secrets.token_hex(24)
    app = secrets.token_hex(24)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    release.publish(root / "seed.key", secrets.token_hex(32))
    release.publish(root / ".env", "\n".join([
        f"POSTGRES_PASSWORD={password}",
        f"MIGRATION_DATABASE_URL=postgresql+psycopg://postgres:{password}@db:5432/devforum",
        f"DATABASE_URL=postgresql+psycopg://app:{app}@db:5432/devforum",
        "PUBLIC_ORIGIN=https://devforum.wyrnm.top",
        f"CSRF_SECRET={secrets.token_hex(32)}",
        "HARVEST_HOSTS=unused.example.invalid",
        f"DEVFORUM_WEB_PORT={port}",
    ]) + "\n")

    chain = bundle.migrations(REPO)
    suffix = secrets.randbelow(10**12) + 1
    sha = secrets.token_hex(20)
    entries = {}
    for key, source in images.items():
        tag = f"devforum-{key}:{sha}"
        identifier = release.run("docker", "image", "inspect", "--format", "{{.Id}}", source)
        release.run("docker", "image", "tag", identifier, tag)
        entries[key] = {"tag": tag, "id": identifier}

    def candidate(attempt):
        directory = root / "releases" / f"{suffix}-{attempt}"
        directory.mkdir(parents=True)
        for name in bundle.FILES:
            if name.endswith(".py"):
                continue
            path = directory / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(REPO / name, path)
            path.chmod(0o644)
        manifest = {"run_id": suffix, "attempt": attempt, "sha": sha,
                    "branch": "dev", "migration": chain[-1], "migrations": chain, "images": entries}
        (directory / "manifest.json").write_text(json.dumps(manifest))
        return release.Release(root, directory, project)

    first, bad = candidate(1), candidate(2)
    # Same app bits, broken candidate Web health probe. Live templates never change.
    conf = bad.path / "deploy/compose.server.yaml"
    conf.write_text(conf.read_text().replace(
        "http://127.0.0.1/health/feed.rss", "http://127.0.0.1/health/missing"
    ).replace("retries: 15", "retries: 1"))
    assert "/health/missing" in conf.read_text()

    real_online = release.Release.online
    checks = []

    def local_check(instance, action):
        if action == "init":
            real_online(instance, action)
            # Never contact public feeds from a drill.
            instance.sql("UPDATE sources SET next_run_at=clock_timestamp()+interval '1 day'")
        else:
            # No public hostname, ACME or host reverse proxy in this fixture.
            with urlopen(f"http://127.0.0.1:{port}/api/v1/session", timeout=8) as reply:
                assert json.load(reply)["csrfToken"]
            checks.append((instance.name, action))

    try:
        # docker load accepts an uncompressed docker save file too.
        archive = first.path / "images.tar.gz"
        subprocess.run(["docker", "image", "save", "-o", str(archive),
                        *(i["tag"] for i in entries.values())], check=True)
        os.link(archive, bad.path / archive.name)
        with patch.object(release.Release, "online", local_check):
            release.deploy(first)
            before = first.sql(RECORDS)
            assert all(item in before for item in ("post|", "adoption|", "audit|"))
            try:
                release.deploy(bad)
            except release.Failure as exc:
                assert "previous state checked" in str(exc)
            else:
                raise AssertionError("broken Web health probe was accepted")
        assert (root / "current").resolve() == first.path
        assert not (root / "pending.json").exists()
        assert checks[-1] == (first.name, "read")
        assert first.sql(RECORDS) == before
        assert set(first.compose("ps", "--status", "running", "--services").split()) == {
            "web", "api", "worker", "db"
        }

        upgrade, = (root / "backups").glob("*.dump")
        containers = first.compose("ps", "-q").split()
        with release.exclusive(root):
            release.backup_current(root, project)
        live, = (root / "backups").glob(f"*-{first.name}.dump")
        assert sorted(first.compose("ps", "-q").split()) == sorted(containers)
        for dump, database in ((upgrade, "isolated_restore"), (live, "live_restore")):
            assert release.digest(dump) == Path(str(dump) + ".sha256").read_text().split()[0]
            first.compose("exec", "-T", "db", "createdb", "-U", "postgres", database)
            with dump.open("rb") as data:
                first.compose("exec", "-T", "db", "pg_restore", "--exit-on-error",
                              "--no-owner", "--no-privileges", "-U", "postgres",
                              "-d", database, stdin=data)
            restored = first.compose("exec", "-T", "db", "psql", "-X", "-qAt", "-v",
                                     "ON_ERROR_STOP=1", "-U", "postgres", "-d", database,
                                     "-c", RECORDS)
            assert restored == before
        release.log("isolated-restore", compared=len(restored.splitlines()),
                    appRollback=True, liveBackup=True, migration=first.head)
    finally:
        # The random project and its volume exist only in this temporary directory.
        first.compose("down", "--volumes", "--remove-orphans")
        tags = {i["tag"] for i in entries.values()} | set(first.tags.values()) | set(bad.tags.values())
        subprocess.run(["docker", "image", "rm", *sorted(tags)],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def main():
    if not __debug__:
        raise SystemExit("run without -O")
    parser = argparse.ArgumentParser(description=__doc__)
    for name in bundle.SERVICES:
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="df-drill-") as folder:
        exercise(Path(folder).resolve(), vars(args))


if __name__ == "__main__":
    main()

"""Install a verified release or back up the running site on the Linux host."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


class Failure(Exception):
    """A non-sensitive failure category suitable for the Actions log."""


def check(condition, message):
    if not condition:
        raise Failure(message)


def private(path):
    return path.stat().st_mode & 0o077 == 0


def log(event, **fields):
    print(json.dumps(dict(event=event, **fields), separators=(",", ":")), flush=True)


def run(*args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, timeout=300, env=None, raw=False):
    # Docker, compose, pg_dump and the application can include private values in
    # diagnostics. Do not interpolate argv, environment or raw output into logs.
    try:
        result = subprocess.run(
            args, stdin=stdin, stdout=stdout, stderr=subprocess.DEVNULL,
            timeout=timeout, check=True, env=env,
        )
    except (OSError, subprocess.SubprocessError):
        raise Failure("command failed or timed out") from None
    if raw:
        return result.stdout
    return result.stdout.decode().strip() if result.stdout is not None else ""


def digest(file):
    value = hashlib.sha256()
    with file.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(chunk)
    return value.hexdigest()


def verified_blob(identifier):
    """Read only content addressed by its exact digest in Docker's local store."""
    check(re.fullmatch(r"sha256:[0-9a-f]{64}", identifier), "invalid OCI digest")
    data = run("ctr", "-n", "moby", "content", "get", identifier, raw=True, timeout=30)
    check("sha256:" + hashlib.sha256(data).hexdigest() == identifier, "OCI digest mismatch")
    return json.loads(data)


def verify_image(actual, expected, reason="image ID mismatch"):
    # A classic Docker image ID is the config digest. Docker's containerd
    # store can identify the same loaded image by its OCI manifest digest.
    if actual == expected:
        return
    check(re.fullmatch(r"sha256:[0-9a-f]{64}", actual), reason)
    manifest = verified_blob(actual)
    check(manifest.get("schemaVersion") == 2 and
          manifest.get("config", {}).get("digest") == expected, reason)
    config = verified_blob(expected)
    check((config.get("os"), config.get("architecture")) == ("linux", "amd64"),
          "unexpected OCI image platform")
    layers = json.loads(run("docker", "image", "inspect", "--format",
                            "{{json .RootFS.Layers}}", actual))
    check(layers and layers == config["rootfs"]["diff_ids"] and
          len(layers) == len(manifest["layers"]), "OCI image layers differ")
    log("verified-oci", manifest=actual, config=expected, layers=len(layers))


@contextmanager
def exclusive(root):
    import fcntl  # The server runs Linux. This lock covers both branches.

    with (root / ".deploy.lock").open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Failure("another deployment is active") from None
        yield


def publish(path, content):
    """Write markers and checksums atomically on the destination filesystem."""
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        tmp = Path(stream.name)
        try:
            stream.write(content.encode())
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            tmp.replace(path)
        finally:
            tmp.unlink(missing_ok=True)


class Release:
    def __init__(self, root, path, project="devforum"):
        self.root = root
        self.path = path.resolve(strict=True)
        self.project = project
        check(self.path.parent == root / "releases", "invalid release directory")
        manifest = json.loads((self.path / "manifest.json").read_text())
        self.order = (manifest["run_id"], manifest["attempt"])
        check(all(type(n) is int and n > 0 for n in self.order), "invalid run")
        self.name = "%d-%d" % self.order
        check(self.path.name == self.name, "unexpected release name")
        self.sha = manifest["sha"]
        check(re.fullmatch("[0-9a-f]{40}", self.sha), "invalid commit")
        self.branch = manifest["branch"]
        check(self.branch in ("dev", "main"), "invalid branch")
        self.revisions = manifest["migrations"]
        self.head = manifest["migration"]
        check(self.revisions and self.head == self.revisions[-1]
              and all(re.fullmatch(r"\w{1,64}", rev) for rev in self.revisions),
              "invalid migration chain")
        self.images = manifest["images"]
        self.tags = {}
        for name in ("api", "web", "db"):
            image = self.images[name]
            check(image["tag"] == f"devforum-{name}:{self.sha}"
                  and re.fullmatch("sha256:[0-9a-f]{64}", image["id"]), "invalid image")
            # A rebuilt SHA may reuse a tag. Preserve a unique handle for rollback.
            self.tags[name] = f"devforum-{name}:run-{self.name}"
        self.tags["db"] = f"devforum-db:site-{project}"

    def compose(self, *args, **options):
        # Host .env carries site settings. Override the two immutable image tags
        # explicitly, including when going back to the previous compose files.
        env = {k: os.environ[k] for k in ("PATH", "HOME", "DOCKER_CONFIG") if k in os.environ}
        env.update(DEVFORUM_API_IMAGE=self.tags["api"], DEVFORUM_WEB_IMAGE=self.tags["web"],
                   DEVFORUM_DB_IMAGE=self.tags["db"])
        return run(
            "docker", "compose", "--env-file", str(self.root / ".env"),
            "-p", self.project, "-f", str(self.path / "compose.yaml"),
            "-f", str(self.path / "deploy/compose.server.yaml"),
            "--profile", "harvest", *args, env=env, **options,
        )

    def prepare(self, *, load, first=False):
        self.compose("config", "--quiet")
        if load:
            archive = self.path / "images.tar.gz"
            run("docker", "image", "load", "--input", str(archive), timeout=600)
        for key, tag in self.tags.items():
            if key == "db" and not load:
                continue  # the database stays pinned across application versions
            image = self.images[key]
            reference = image["tag"] if load else tag
            actual = run("docker", "image", "inspect", "--format", "{{.Id}}", reference)
            verify_image(actual, image["id"])
            if key == "db":
                pin = self.root / "database-image"
                if first and not pin.exists():
                    run("docker", "image", "tag", actual, tag)
                    publish(pin, actual + "\n")
                actual = run("docker", "image", "inspect", "--format", "{{.Id}}", tag)
                check(actual == pin.read_text().strip(), "pinned database image changed")
            elif load:
                run("docker", "image", "tag", actual, tag)
            log("image", release=self.name, name=key, id=actual)

    def sql(self, query):
        return self.compose("exec", "-T", "db", "psql", "-X", "-qAt", "-v",
                            "ON_ERROR_STOP=1", "-U", "postgres", "-d", "devforum",
                            "-c", query, timeout=30)

    def revision(self):
        if self.sql("SELECT to_regclass('public.alembic_version') IS NULL") == "t":
            check(self.sql("SELECT count(*) FROM pg_tables WHERE schemaname='public'") == "0",
                  "database has tables but no migration history")
            return None
        revision = self.sql("SELECT version_num FROM public.alembic_version")
        check(re.fullmatch(r"\w{1,64}", revision), "unknown migration state")
        return revision

    def up(self, *services):
        log("starting", services=list(services), release=self.name)
        self.compose("up", "-d", "--no-build", "--pull", "never", "--no-deps",
                     "--wait", "--wait-timeout", "180", *services)
        for service in services:
            if service == "db":
                continue
            container = self.compose("ps", "-q", service)
            actual = run("docker", "inspect", "--format", "{{.Image}}", container)
            verify_image(actual, self.images["api" if service == "worker" else service]["id"],
                         "running image mismatch")

    def online(self, action):
        log("checking", action=action, release=self.name)
        with (self.root / "seed.key").open("rb") as seed:
            output = self.compose("exec", "-T", "-w", "/srv", "api", "python", "-m",
                                  "backend.samples.online", action, stdin=seed, timeout=420)
        result = json.loads(output)
        check(result.get("ok") is True, "application check failed")
        fields = {key: result[key] for key in ("initialized", "login", "page", "detail",
                  "runId", "receipts", "published", "disabled", "reused")
                  if type(result.get(key)) in (bool, int)}
        if action in ("read", "smoke"):
            check(all(fields.get(k) is True for k in ("login", "page", "detail")),
                  "login or read failed")
        if action == "smoke":
            check(fields.get("receipts") == 2 and fields.get("published") == 0
                  and fields.get("disabled") is True, "test feed failed")
            for source in result.get("sources", []):
                status = source.get("status")
                if status in ("queued", "running", "completed", "failed", "none"):
                    counts = {key: source[key] for key in ("sourceId", "enabled", "runId",
                              "pending", "linked", "published", "failed", "retries", "failureCode")
                              if type(source.get(key)) in (int, bool)}
                    log("source", status=status, **counts)
        log(action, **fields)

    def stop(self):
        self.compose("stop", "-t", "45", "worker", "web", "api")

    def backup(self, *, live=False):
        """Publish only verified archives. Live counts are sampled before pg_dump."""
        folder = self.root / "backups"
        folder.mkdir(mode=0o700, exist_ok=True)
        check(not folder.is_symlink() and private(folder),
              "backup directory must be private")
        size = int(self.sql("SELECT pg_database_size(current_database())"))
        check(shutil.disk_usage(folder).free > size, "insufficient backup space")
        counts = self.sql(
            "SELECT (SELECT count(*) FROM resource_versions), "
            "(SELECT count(*) FROM adoptions WHERE ended_at IS NULL), "
            "(SELECT count(*) FROM audit_logs)"
        )
        versions, adoptions, audits = map(int, counts.split("|"))
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        target = folder / f"{timestamp}-{self.name}.dump"
        check(not target.exists(), "backup already exists")
        with tempfile.NamedTemporaryFile(dir=folder, delete=False) as stream:
            temp = Path(stream.name)
            try:
                self.compose("exec", "-T", "db", "pg_dump", "-U", "postgres",
                             "-Fc", "--no-acl", "devforum", stdout=stream, timeout=900)
                stream.flush()
                os.fsync(stream.fileno())
                stream.close()
                with temp.open("rb") as archive:
                    check(temp.stat().st_size > 0, "empty backup")
                    self.compose("exec", "-T", "db", "pg_restore", "--exit-on-error",
                                 "-f", "/dev/null", stdin=archive, timeout=900)
                checksum = digest(temp)
                temp.replace(target)
                publish(folder / (target.name + ".sha256"), f"{checksum}  {target.name}\n")
            finally:
                temp.unlink(missing_ok=True)
        log("backup", file=target.name, bytes=target.stat().st_size,
            counts="pre_dump_sample" if live else "writers_stopped",
            versions=versions, active_adoptions=adoptions, audits=audits)

    def activate(self, *, initialize):
        self.up("api")
        check(self.revision() == self.head, "migration did not reach target")
        if initialize:
            self.online("init")
        self.up("web")
        self.online("read")  # verify HTTPS even with no worker
        self.up("worker")
        if initialize:
            self.online("smoke")
        else:
            check(self.compose("ps", "--status", "running", "--services", "worker") == "worker",
                  "worker did not resume")


def previous(root, project):
    current = root / "current"
    check(not current.exists() or current.is_symlink(), "invalid current marker")
    return Release(root, current, project) if current.is_symlink() else None


def commit(new):
    tmp = new.root / ".current-new"
    tmp.symlink_to(new.path)
    tmp.replace(new.root / "current")


def live_revision(site):
    database = site.compose("ps", "-q", "db")
    check(database and run("docker", "inspect", "--format", "{{.Image}}", database) ==
          (site.root / "database-image").read_text().strip(), "running database image mismatch")
    return site.revision()


def check_config(file):
    check(file.is_file() and not file.is_symlink() and private(file),
          "missing or unprotected host configuration")


def backup_current(root, project="devforum"):
    """Operator-only online dump. Caller holds the same lock as a deployment."""
    check(not (root / "pending.json").exists(), "interrupted deployment requires inspection")
    active = previous(root, project)
    check(active is not None, "no successful deployment")
    check_config(root / ".env")
    check(live_revision(active) == active.head, "live database differs from active release")
    log("online-backup", release=active.name, sha=active.sha, migration=active.head)
    active.backup(live=True)


def deploy(new):
    root = new.root
    pending = root / "pending.json"
    check(not pending.exists(), "interrupted deployment requires inspection")
    old = previous(root, new.project)
    if old:
        check(new.order > old.order, "stale deployment")
        if new.order[0] == old.order[0]:
            check(new.sha == old.sha and new.branch == old.branch, "run identity changed")
    for name in (".env", "seed.key"):
        check_config(root / name)
    check(re.fullmatch(rb"[!-~]{32,}", (root / "seed.key").read_bytes().rstrip(b"\r\n")),
          "invalid seed key")
    log("preflight", release=new.name, sha=new.sha, branch=new.branch, target=new.head)
    new.prepare(load=True, first=not old)
    if old:
        old.prepare(load=False)  # rollback must be possible before taking down the old version
    else:
        new.up("db")
    before = live_revision(new)
    check(not old or before == old.head, "live database differs from active release")
    check(before is None or before in new.revisions, "target does not recognize live migration")
    log("schema", previous=before, target=new.head)
    publish(pending, json.dumps(dict(previous=old.name if old else None, target=new.name,
                                     revision=before)) + "\n")
    stage = "stop"
    try:
        if old:
            old.compose("stop", "-t", "45", "worker")
            old.online("read")
            old.stop()
        elif before:
            new.stop()  # retry after initial deployment: do not let writers race a dump
        if before:
            stage = "backup"
            if new.sql("SELECT to_regclass('public.harvest_runs') IS NOT NULL") == "t":
                active = new.sql("SELECT id FROM harvest_runs WHERE status IN "
                                 "('queued','running') ORDER BY id")
                log("outstanding", runs=[int(i) for i in active.splitlines()])
            new.backup()
        stage = "activate"
        new.activate(initialize=True)
        stage = "commit"
        commit(new)
    except (Exception, KeyboardInterrupt) as error:
        reason = str(error) if isinstance(error, Failure) else type(error).__name__
        log("failure", stage=stage, reason=reason)
        if stage in ("activate", "commit"):
            new.stop()
        if old:
            # Failure can occur after Alembic commits. Never infer the actual DB
            # revision from the process exit status, and never run downgrade here.
            if new.revision() != before:
                raise Failure("schema changed; writes stopped, operator recovery required") from None
            log("rollback", target=old.name)
            old.activate(initialize=False)
        pending.unlink()
        raise Failure("update failed; previous state checked") from None
    pending.unlink()
    log("deployed", release=new.name, sha=new.sha, migration=new.head)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--release", type=Path)
    mode.add_argument("--backup-current", action="store_true",
                      help="administrator only: back up the active database without stopping writers")
    args = parser.parse_args()
    os.umask(0o077)
    failure = "backup stopped" if args.backup_current else "deployment stopped"
    try:
        if args.backup_current:
            check(os.geteuid() == 0, "online backup requires the site administrator")
        root = args.root.resolve(strict=True)
        with exclusive(root):
            if args.backup_current:
                backup_current(root)
            else:
                deploy(Release(root, args.release))
    except Failure as exc:
        log(failure, reason=str(exc))
        return 1
    except Exception:
        log(failure, reason="inspect local service health and pending marker")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

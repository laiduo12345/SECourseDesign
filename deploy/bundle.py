"""Package tested images in CI and receive them over the restricted SSH channel.

One bounded JSON line followed by a single docker-save archive. Host control
files are installed separately by the operator. No paths or scripts supplied
by the sender are unpacked or executed as host commands.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

FILES = ("compose.yaml", "deploy/compose.server.yaml", "deploy/nginx/inner.conf",
         "deploy/nginx/feed.rss", "deploy/release.py", "deploy/bundle.py")
MAX_ARCHIVE = 2 * 1024**3
MAX_HEADER = 16384
SERVICES = ("web", "api", "db")
ROOT = Path("/opt/devforum")


class Rejected(ValueError):
    """Public failure reason, without data from the SSH stream."""


def require(condition, reason):
    if not condition:
        raise Rejected(reason)


def sha256(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def controls(base):
    return {name: sha256(base / name) for name in FILES}


def check_header(header, base):
    require(header["branch"] in ("dev", "main"), "invalid branch")
    require(re.fullmatch("[a-f0-9]{40}", header["sha"]), "invalid SHA")
    for key in ("run_id", "attempt"):
        require(type(header[key]) is int and 0 < header[key] < 2**63, "invalid run number")
    require(header["files"] == controls(base), "host control files differ, operator update required")
    require(type(header["size"]) is int and 0 < header["size"] <= MAX_ARCHIVE, "archive size")
    require(re.fullmatch("[a-f0-9]{64}", header["archive"]), "invalid archive checksum")
    require(set(header["images"]) == set(SERVICES), "missing image")
    for name in SERVICES:
        image = header["images"][name]
        require(image["tag"] == f"devforum-{name}:{header['sha']}", "wrong image version")
        require(re.fullmatch("sha256:[a-f0-9]{64}", image["id"]), "invalid image ID")
    revisions = header["migrations"]
    require(isinstance(revisions, list) and revisions and revisions[-1] == header["migration"]
            and all(re.fullmatch(r"\w{1,64}", item) for item in revisions)
            and len(set(revisions)) == len(revisions), "invalid migration chain")


def migrations(base):
    # Offline metadata only. Never bind Alembic to a running database here.
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    scripts = ScriptDirectory.from_config(Config(str(base / "backend/alembic.ini")))
    chain = list(reversed(list(scripts.walk_revisions())))
    previous = None
    for revision in chain:
        require(revision.down_revision == previous, "nonlinear migration history")
        previous = revision.revision
    require(previous and previous == scripts.get_current_head(), "missing migration head")
    return [rev.revision for rev in chain]


def build(output):
    base = Path(__file__).resolve().parents[1]
    sha = os.environ["GITHUB_SHA"]
    images = {}
    for name in SERVICES:
        tag = f"devforum-{name}:{sha}"
        value = subprocess.check_output(
            ["docker", "image", "inspect", "--format", "{{.Os}}/{{.Architecture}} {{.Id}}", tag],
            text=True,
        )
        platform, identifier = value.split()
        require(platform == "linux/amd64", "unexpected image platform")
        images[name] = {"tag": tag, "id": identifier}
    chain = migrations(base)
    with tempfile.TemporaryDirectory() as folder:
        archive = Path(folder) / "images.tar.gz"
        with archive.open("wb") as dest:
            with subprocess.Popen(["docker", "image", "save", *(v["tag"] for v in images.values())],
                                  stdout=subprocess.PIPE) as save:
                subprocess.run(["gzip", "-1"], stdin=save.stdout, stdout=dest, check=True)
                require(save.wait() == 0, "docker save failed")
        header = dict(sha=sha, branch=os.environ["GITHUB_REF_NAME"],
                      run_id=int(os.environ["GITHUB_RUN_ID"]), attempt=int(os.environ["GITHUB_RUN_ATTEMPT"]),
                      images=images, migration=chain[-1], migrations=chain, files=controls(base),
                      archive=sha256(archive), size=archive.stat().st_size)
        check_header(header, base)
        with output.open("xb") as stream, archive.open("rb") as payload:
            stream.write(json.dumps(header, separators=(",", ":")).encode() + b"\n")
            shutil.copyfileobj(payload, stream)
    checksum = sha256(output)
    with open(os.environ["GITHUB_OUTPUT"], "a") as dest:
        print(f"checksum={checksum}", file=dest)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as dest:
        print(f"## DevForum · {header['branch']}\n\nCommit `{sha}` · Alembic `{chain[-1]}`\n", file=dest)
        for key, image in images.items():
            print(f"- {key} `{image['id']}`", file=dest)
        print(f"- Bundle `{checksum}`", file=dest)


def receive(stream, root):
    """Use only approved local templates, previous revisions remain immutable."""
    control = root / "control"
    releases = root / "releases"
    line = stream.readline(MAX_HEADER + 1)
    require(len(line) <= MAX_HEADER and line.endswith(b"\n"), "missing release header")
    header = json.loads(line)
    check_header(header, control)
    size = header["size"]
    # Leave headroom for imported layers, the previous release and a dump.
    require(shutil.disk_usage(root).free > 4 * size + 1024**3, "insufficient free space")
    release = releases / f"{header['run_id']}-{header['attempt']}"
    require(not release.exists(), "release already received")
    with tempfile.TemporaryDirectory(dir=releases) as temp:
        stage = Path(temp)
        archive = stage / "images.tar.gz"
        with archive.open("xb") as file:
            remaining = size
            while remaining:
                chunk = stream.read(min(remaining, 1024 * 1024))
                require(chunk, "incomplete transfer")
                file.write(chunk)
                remaining -= len(chunk)
        require(not stream.read(1) and sha256(archive) == header["archive"], "archive mismatch")
        (stage / "manifest.json").write_bytes(line)
        for path in FILES:
            if path.endswith(".py"):
                continue
            target = stage / path
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(control / path, target)
            if path.startswith("deploy/nginx/"):
                # Bind-mounted public files must be readable by the unprivileged nginx worker.
                target.chmod(0o644)
            require(sha256(target) == header["files"][path], "host template changed")
        stage.rename(release)
    return release


def host_ready(root):
    # Account for the running stack on upgrades. Keep room for image imports
    # and other sites on this shared machine, even before opening a release.
    memory = Path("/proc/meminfo").read_text()
    available = int(re.search(r"^MemAvailable:\s+(\d+) kB$", memory, re.M)[1]) // 1024
    minimum = 256 if (root / "current").is_symlink() else 512
    print(f"Available memory: {available} MiB, required: {minimum} MiB", flush=True)
    require(available >= minimum, "insufficient available memory")
    nginx = subprocess.run(["/usr/sbin/nginx", "-t"], capture_output=True, timeout=20)
    require(nginx.returncode == 0, "host nginx configuration invalid")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_mutually_exclusive_group(required=True)
    commands.add_argument("--build", type=Path)
    commands.add_argument("--receive", action="store_true")
    args = parser.parse_args()
    if args.build:
        build(args.build)
        return
    os.umask(0o077)
    try:
        host_ready(ROOT)
        release = receive(sys.stdin.buffer, ROOT)
    except (OSError, TypeError, ValueError, KeyError, subprocess.TimeoutExpired) as exc:
        # Only locally defined validation messages are safe for the Actions log.
        message = str(exc) if isinstance(exc, Rejected) else "invalid release or host state"
        raise SystemExit(message) from None
    try:
        subprocess.run([sys.executable, "-I", str(ROOT / "control/deploy/release.py"),
                        "--root", str(ROOT), "--release", str(release)], check=True)
    finally:
        # Images are loaded under release-specific tags. The transport copy isn't a backup.
        (release / "images.tar.gz").unlink(missing_ok=True)


if __name__ == "__main__":
    main()

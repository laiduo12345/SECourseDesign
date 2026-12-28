"""Run #72 against a clean archive of a local Git commit, never an existing stack."""

import argparse
import datetime as dt
import hashlib
import importlib.metadata
import ipaddress
import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from playwright.sync_api import sync_playwright

from .i1_browser import exercise

ROOT = Path(__file__).resolve().parents[1]


def run(*args, cwd=ROOT, env=None):
    return subprocess.run(
        args, check=True, cwd=cwd, env=env, stdout=subprocess.PIPE, encoding="utf-8"
    ).stdout.strip()


def certificate(tls):
    tls.mkdir()
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")])
    now = dt.datetime.now(dt.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=1))
        .not_valid_after(now + dt.timedelta(hours=2))
        .add_extension(
            x509.SubjectAlternativeName([x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    (tls / "fullchain.pem").write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    (tls / "privkey.pem").write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )


class Stack:
    def __init__(self, directory, sha):
        self.root = directory
        self.project = "i172" + secrets.token_hex(6)
        archive = directory / "source.zip"
        run(
            "git",
            "archive",
            "--format=zip",
            "-o",
            archive,
            sha,
            "--",
            "backend",
            "frontend",
            "db",
            "deploy",
            ".dockerignore",
            "compose.yaml",
        )
        with zipfile.ZipFile(archive) as files:
            files.extractall(directory)
        certificate(directory / "deploy" / "tls")
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        self.origin = f"https://127.0.0.1:{port}"
        (directory / "local.yaml").write_text(
            f'services:\n  web:\n    ports: !override ["127.0.0.1:{port}:443"]\n',
            encoding="utf-8",
        )
        password = secrets.token_hex(24)
        net = f"10.239.{secrets.randbelow(240) + 10}"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("COMPOSE_")}
        self.env.update(
            PUBLIC_ORIGIN=self.origin,
            CSRF_SECRET=secrets.token_hex(32),
            POSTGRES_PASSWORD=password,
            DATABASE_URL=f"postgresql+psycopg://app:{secrets.token_hex(24)}@db:5432/devforum",
            MIGRATION_DATABASE_URL=f"postgresql+psycopg://postgres:{password}@db:5432/devforum",
            EDGE_SUBNET=net + ".0/28",
            WEB_EDGE_IP=net + ".2",
            API_EDGE_IP=net + ".3",
        )

    def compose(self, *args):
        return run(
            "docker",
            "compose",
            "--progress",
            "quiet",
            "-p",
            self.project,
            "-f",
            "compose.yaml",
            "-f",
            "local.yaml",
            *args,
            cwd=self.root,
            env=self.env,
        )

    def sql(self, query):
        return self.compose(
            "exec",
            "-T",
            "db",
            "psql",
            "-XAt",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "postgres",
            "-d",
            "devforum",
            "-c",
            query,
        )

    def count(self, table, where="true"):
        return int(self.sql(f"SELECT count(*) FROM {table} WHERE {where}"))

    def status(self):
        result = {"postgres_started": self.sql("SELECT pg_postmaster_start_time()")}
        for service in ("db", "api", "web"):
            cid = self.compose("ps", "-q", service)
            result[service] = {
                "container": cid[:12],
                "image": run("docker", "inspect", "--format", "{{.Image}}", cid),
            }
        return result

    def restart(self):
        before = self.status()
        self.compose("restart", "db")
        self.compose("up", "-d", "--wait", "--no-recreate", "db")
        self.compose(
            "up", "-d", "--no-deps", "--force-recreate", "--no-build", "--wait", "api", "web"
        )
        after = self.status()
        assert before["postgres_started"] != after["postgres_started"]
        assert before["db"] == after["db"]
        for service in ("web", "api"):
            assert before[service]["container"] != after[service]["container"]
            assert before[service]["image"] == after[service]["image"]
        return {"before": before, "after": after}

    def start(self):
        self.compose("up", "-d", "--wait", "--no-build")
        # No sample accounts or pre-existing application content are allowed.
        empty = {key: self.count(key) for key in ("members", "posts", "boards")}
        assert not any(empty.values()), empty
        seed = ("exec", "-T", "-w", "/srv", "api", "python", "-m", "backend.samples.i1")
        self.compose(*seed)
        sample = self.compose(*seed, "--verify")
        assert "assertions PASS" in sample
        return {"empty": empty, "sample": sample, "database": self.sql("SHOW server_version")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ref", default="HEAD", help="application commit to archive")
    parser.add_argument("--out", required=True, type=Path, help="new evidence directory")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Assertions must be enabled. Do not use python -O.")
    sha = run("git", "rev-parse", "--verify", "--end-of-options", args.ref + "^{commit}")
    args.out.mkdir(exist_ok=False, parents=True)
    record = {
        "commit": sha,
        "started": dt.datetime.now().astimezone().isoformat(),
        "python": sys.version.split()[0],
        "packages": {p: importlib.metadata.version(p) for p in ("playwright", "cryptography")},
        "scripts": {
            name: hashlib.sha256(
                (ROOT / "deploy" / name).read_text(encoding="utf-8").encode()
            ).hexdigest()
            for name in ("i1_demo.py", "i1_browser.py")
        },
        "compose": run("docker", "compose", "version", "--short"),
        "engine": run("docker", "version", "--format", "{{.Server.Version}}"),
        "runs": [],
        "passed": False,
    }
    with tempfile.TemporaryDirectory(prefix="devforum72-") as directory, sync_playwright() as pw:
        stack = Stack(Path(directory), sha)
        print("Local project", stack.project, "commit", sha, flush=True)
        browser = pw.chromium.launch(headless=True, executable_path=os.getenv("I1_CHROMIUM"))
        record["chromium"] = browser.version
        try:
            stack.compose("config", "--quiet")
            stack.compose("build")
            for width in (360, 1280):
                print(f"[{width}] boot from an empty volume", flush=True)
                info = {"width": width, "passed": False}
                record["runs"].append(info)
                info.update(stack.start())
                exercise(pw, browser, stack, width, args.out, info)
                stack.compose("down", "--volumes")
                info["passed"] = True
                print(f"[{width}] PASS, isolated volume removed", flush=True)
        finally:
            try:
                stack.compose("down", "--volumes", "--rmi", "local")
                record["cleanup"] = True
                record["passed"] = len(record["runs"]) == 2 and all(
                    item["passed"] for item in record["runs"]
                )
            finally:
                record["finished"] = dt.datetime.now().astimezone().isoformat()
                (args.out / "results.json").write_text(
                    json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
                )
                browser.close()


if __name__ == "__main__":
    main()

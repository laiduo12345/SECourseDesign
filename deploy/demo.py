"""Start the loopback-only classroom stack without reading or rewriting .env."""

import argparse
import datetime as dt
import ipaddress
import json
import os
import secrets
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".env.demo-local"
ORIGIN = "https://127.0.0.1:8443"


def certificate(tls):
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    tls.mkdir(exist_ok=True)
    crt = tls / "fullchain.pem"
    pem = tls / "privkey.pem"
    now = dt.datetime.now(dt.UTC)
    if crt.exists() and pem.exists():
        cert = x509.load_pem_x509_certificate(crt.read_bytes())
        if cert.not_valid_after_utc > now + dt.timedelta(days=1):
            return
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "DevForum localhost")])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - dt.timedelta(minutes=1))
        .not_valid_after(now + dt.timedelta(days=90))
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.IPAddress(ipaddress.ip_address("127.0.0.1"))]
            ),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    pem.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
    )
    crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))


def compose(*args, password=None):
    LOCAL.mkdir(mode=0o700, exist_ok=True)
    keys = LOCAL / "secrets.json"
    if not keys.exists():
        with keys.open("x", encoding="utf-8") as fh:
            json.dump([secrets.token_hex(32) for _ in range(3)], fh)
    postgres, app, csrf = json.loads(keys.read_text(encoding="utf-8"))
    env = {k: v for k, v in os.environ.items() if not k.startswith("COMPOSE_")}
    env.pop("DEVFORUM_SEED_PASSWORD", None)
    env.update(
        COMPOSE_DISABLE_ENV_FILE="1",
        POSTGRES_PASSWORD=postgres,
        DATABASE_URL=f"postgresql+psycopg://demo_app:{app}@db:5432/devforum_demo",
        MIGRATION_DATABASE_URL=f"postgresql+psycopg://postgres:{postgres}@db:5432/devforum_demo",
        PUBLIC_ORIGIN=ORIGIN,
        CSRF_SECRET=csrf,
        EDGE_SUBNET="10.239.114.0/28",
        WEB_EDGE_IP="10.239.114.2",
        API_EDGE_IP="10.239.114.3",
    )
    # The account password travels on stdin, never through compose config or arguments.
    result = subprocess.run(
        [
            "docker",
            "compose",
            "-p",
            "devforum-demo",
            "-f",
            "compose.yaml",
            "-f",
            "deploy/compose.demo.yaml",
            *args,
        ],
        check=False,
        cwd=ROOT,
        env=env,
        input=password.encode("utf-8") if password else None,
    )
    if result.returncode:
        raise SystemExit(result.returncode)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--stop", action="store_true", help="停止演示，保留数据卷")
    mode.add_argument("--verify", action="store_true", help="只读检查已运行的演示库")
    mode.add_argument("--reset", action="store_true", help="清空并重建已标记的演示数据")
    args = parser.parse_args()
    seed = ("exec", "-T", "-w", "/srv", "api", "python", "-m", "backend.samples.demo")
    if args.stop:
        compose("down")
    elif args.verify:
        compose(*seed, "--verify")
    else:
        LOCAL.mkdir(mode=0o700, exist_ok=True)
        password = os.environ.get("DEVFORUM_SEED_PASSWORD")
        if not password:
            credentials = LOCAL / "login.txt"
            if not credentials.exists():
                with credentials.open("x", encoding="utf-8") as fh:
                    fh.write(secrets.token_urlsafe(16))
            password = credentials.read_text(encoding="utf-8").strip()
            print("默认演示口令文件", credentials)
        if len(password.strip()) < 8 or "\n" in password or "\r" in password:
            parser.error("请使用至少 8 位的单行演示口令")
        certificate(LOCAL / "tls")
        compose("up", "-d", "--build", "--wait")
        compose(*seed, "--reset" if args.reset else "--init", password=password)
        print(ORIGIN)


if __name__ == "__main__":
    main()

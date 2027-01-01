"""One-time setup by the site administrator. Takes one SSH public key on stdin."""

import os
from pathlib import Path
import pwd
import re
import runpy
import secrets
import shutil
import subprocess
import sys
import tempfile


SITE = Path("/opt/devforum")
HOME = Path("/var/lib/devforum-deploy")
ACCOUNT = "devforum-deploy"
SUDOERS = Path("/etc/sudoers.d/devforum-receive")
COMMAND = "/usr/bin/python3 -I /opt/devforum/control/deploy/bundle.py --receive"
BASE = Path(__file__).resolve().parents[1]


def write(path, data, mode=0o600):
    with path.open("x", encoding="ascii") as dest:
        dest.write(data + "\n")
    path.chmod(mode)


def prepare():
    controls = runpy.run_path(str(BASE / "deploy/bundle.py"))
    names = controls["FILES"]
    fingerprint = controls["controls"](BASE)
    SITE.mkdir(mode=0o700)
    for folder in ("control", "backups", "releases"):
        (SITE / folder).mkdir(mode=0o700)
    for path in names:
        target = SITE / "control" / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(BASE / path, target)
    if controls["controls"](SITE / "control") != fingerprint:
        raise SystemExit("control files changed")
    password, app = secrets.token_hex(32), secrets.token_hex(32)
    write(SITE / "seed.key", secrets.token_hex(32))
    write(SITE / ".env", "\n".join((
        f"POSTGRES_PASSWORD={password}",
        f"MIGRATION_DATABASE_URL=postgresql+psycopg://postgres:{password}@db:5432/devforum",
        f"DATABASE_URL=postgresql+psycopg://app:{app}@db:5432/devforum",
        f"CSRF_SECRET={secrets.token_hex(32)}",
        "PUBLIC_ORIGIN=https://devforum.wyrnm.top",
        "DEVFORUM_WEB_PORT=18445",
        "HARVEST_HOSTS=devforum.wyrnm.top,tech.meituan.com,go.dev,web.dev,"
        "www.pingcap.com,www.docker.com,www.microsoft.com",
    )))
    subprocess.run(
        ["docker", "compose", "--env-file", str(SITE / ".env"), "-p", "devforum",
         "-f", "compose.yaml", "-f", "deploy/compose.server.yaml",
         "--profile", "harvest", "config", "--quiet"],
        cwd=SITE / "control", check=True,
        env={"PATH": os.environ["PATH"], "HOME": "/root",
             "DEVFORUM_API_IMAGE": "devforum-api:check", "DEVFORUM_WEB_IMAGE": "devforum-web:check"},
    )


def main():
    os.umask(0o077)
    if os.getuid() != 0 or not sys.flags.isolated:
        raise SystemExit("run as root with python3 -I")
    key = sys.stdin.read(2048).strip().split(maxsplit=2)
    if len(key) < 2 or key[0] != "ssh-ed25519" or not re.fullmatch("[A-Za-z0-9+/]{68}", key[1]):
        raise SystemExit("one public ssh-ed25519 key required")
    if any(os.path.lexists(p) for p in (HOME, SITE, SUDOERS)):
        raise SystemExit("existing installation, inspect manually")
    try:
        pwd.getpwnam(ACCOUNT)
    except KeyError:
        pass
    else:
        raise SystemExit("account exists")
    with tempfile.TemporaryDirectory(dir=SUDOERS.parent, prefix=".devforum-") as folder:
        test = Path(folder) / "policy"
        write(test, f"Defaults:{ACCOUNT} !use_pty\n{ACCOUNT} ALL=(root) NOPASSWD: {COMMAND}", 0o440)
        subprocess.run(["visudo", "-cf", str(test)], check=True)
        prepare()
        subprocess.run(["useradd", "--system", "--no-create-home", "--home-dir", str(HOME),
                        "--shell", "/bin/sh", ACCOUNT], check=True)
        HOME.mkdir()
        HOME.chmod(0o755)
        ssh = HOME / ".ssh"
        ssh.mkdir()
        ssh.chmod(0o755)
        public = ssh / "authorized_keys"
        write(public, f'restrict,command="/usr/bin/sudo -n {COMMAND}" ssh-ed25519 {key[1]}', 0o644)
        subprocess.run(["ssh-keygen", "-l", "-f", str(public)], check=True, stdout=subprocess.DEVNULL)
        os.link(test, SUDOERS)
    print("Receiver installed. No application was started.")


if __name__ == "__main__":
    main()

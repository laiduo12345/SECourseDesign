"""Exercise the host's failure paths with a deterministic Docker boundary."""
import hashlib
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from deploy import release


class TestImageIdentity(unittest.TestCase):
    def setUp(self):
        self.store = {}
        self.layers = ["sha256:" + s * 64 for s in ("a", "b")]
        self.config = self.add({"os": "linux", "architecture": "amd64",
                                "rootfs": {"diff_ids": list(self.layers)}})
        self.manifest = self.add({"schemaVersion": 2, "config": {"digest": self.config},
                                  "layers": [{}, {}]})

    def add(self, obj):
        data = json.dumps(obj).encode() + b"\n"
        digest = "sha256:" + hashlib.sha256(data).hexdigest()
        self.store[digest] = data
        return digest

    def local(self, *args, **kwargs):
        if args[0] == "ctr":
            self.assertEqual(args[:-1], ("ctr", "-n", "moby", "content", "get"))
            self.assertTrue(kwargs["raw"])
            return self.store[args[-1]]
        self.assertEqual(args[-1], self.manifest)
        return json.dumps(self.layers)

    def test_classic_store_does_not_require_ctr(self):
        with patch.object(release, "run") as call:
            release.verify_image(self.config, self.config)
            call.assert_not_called()

    def test_containerd_verified_by_config_and_ordered_layers(self):
        with patch.object(release, "run", self.local):
            release.verify_image(self.manifest, self.config)
            self.layers.reverse()
            with self.assertRaisesRegex(release.Failure, "layers differ"):
                release.verify_image(self.manifest, self.config)

    def test_wrong_image_or_corrupted_blob_is_rejected(self):
        with patch.object(release, "run", self.local):
            with self.assertRaisesRegex(release.Failure, "image ID mismatch"):
                release.verify_image(self.manifest, "sha256:" + "f" * 64)
            for identifier in (self.manifest, self.config):
                before = self.store[identifier]
                self.store[identifier] = before.rstrip()
                with self.assertRaisesRegex(release.Failure, "digest mismatch"):
                    release.verify_image(self.manifest, self.config)
                self.store[identifier] = before


class Engine:
    def __init__(self):
        self.images = {}
        self.revision = None
        self.history = []
        self.fail = ""
        self.target = "0005"

    def __call__(self, binary, operation, *args, **kwargs):
        if operation == "image":
            if args[0] == "inspect":
                return self.images[args[-1]]
            if args[0] == "tag":
                self.images[args[-1]] = args[-2]
            return ""
        if operation == "inspect":
            return self.images[args[-1]]
        assert binary == "docker" and operation == "compose"
        env = kwargs["env"]
        cmd = args[args.index("--profile") + 2:]
        self.history.append((env["DEVFORUM_API_IMAGE"], cmd))
        if self.fail and self.fail in cmd:
            self.fail = ""
            raise release.Failure("disconnected")
        if cmd[0] == "up" and cmd[-1] == "api":
            self.revision = self.target
        if cmd[0] == "ps":
            if "--status" in cmd:
                return "worker"
            service = "api" if cmd[-1] == "worker" else cmd[-1]
            return env[f"DEVFORUM_{service.upper()}_IMAGE"]
        if "psql" in cmd:
            sql = cmd[-1]
            if "alembic_version') IS NULL" in sql:
                return "f" if self.revision else "t"
            if "IS NOT NULL" in sql:
                return "t"
            if "version_num" in sql:
                return self.revision
            if "harvest_runs" in sql:
                return "12\n13"
            if "resource_versions" in sql:
                return "3|2|20"
            return "0"
        if "pg_dump" in cmd:
            kwargs["stdout"].write(b"private backup")
        if "pg_restore" in cmd:
            assert kwargs["stdin"].read() == b"private backup"
        if "backend.samples.online" in cmd:
            assert kwargs["stdin"].read() == b"X" * 48
            return json.dumps(dict(ok=True, login=True, page=True, detail=True, disabled=True,
                                   receipts=2, published=0, secret="sensitive data",
                                   sources=[{"status": "failed", "pending": 2, "password": "secret"}]))
        return ""


class TestDeploy(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        release.publish(self.root / ".env", "secret")
        release.publish(self.root / "seed.key", "X" * 48)
        self.engine = Engine()
        self.logs = io.StringIO()
        self.start_patch(patch.object(release, "run", self.engine))
        if os.name != "posix":  # Windows CI cannot rely on permission bits or symlink privileges.
            self.start_patch(patch.object(release, "private", return_value=True))
            self.active = None
            self.start_patch(patch.object(release, "previous", lambda *args: self.active))
            self.start_patch(patch.object(release, "commit", lambda new: setattr(self, "active", new)))
        self.capture = redirect_stdout(self.logs)
        self.capture.__enter__()
        self.addCleanup(self.capture.__exit__, None, None, None)
        self.first = self.candidate(1)

    def start_patch(self, item):
        item.start()
        self.addCleanup(item.stop)

    def candidate(self, number, revisions=("0001", "0005"), attempt=1):
        path = self.root / "releases" / f"{number}-{attempt}"
        path.mkdir(parents=True)
        sha = str(number) * 40
        images = {}
        for i, key in enumerate(("api", "web", "db")):
            tag = f"devforum-{key}:{sha}"
            image_id = "sha256:" + str(number + i) * 64
            images[key] = dict(tag=tag, id=image_id)
            self.engine.images[tag] = image_id
        (path / "manifest.json").write_text(json.dumps(dict(
            branch="dev", sha=sha, run_id=number, attempt=attempt,
            images=images, migrations=revisions, migration=revisions[-1],
        )))
        return release.Release(self.root, path)

    def deploy_old(self):
        release.deploy(self.first)
        self.engine.history.clear()

    def assertActive(self, target):
        actual = release.previous(self.root, "devforum")
        self.assertEqual(actual and actual.name, target)
        self.assertFalse((self.root / "pending.json").exists())

    def test_first_deploy_and_upgrade(self):
        self.deploy_old()
        self.assertActive("1-1")
        self.assertFalse((self.root / "backups").exists())
        candidate = self.candidate(2)
        release.deploy(candidate)
        self.assertActive("2-1")
        self.assertEqual(self.engine.images[candidate.tags["db"]], self.first.images["db"]["id"])
        self.assertFalse(any(c[0] == "up" and c[-1] == "db" for _, c in self.engine.history))
        backup, = (self.root / "backups").glob("*.dump")
        self.assertEqual(backup.read_bytes(), b"private backup")
        self.assertEqual(Path(str(backup) + ".sha256").read_text(),
                         f"{release.digest(backup)}  {backup.name}\n")
        events = [c[-1] for _, c in self.engine.history]
        self.assertLess(events.index("worker"), events.index("read"))
        self.assertLess(events.index("devforum"), events.index("init"))
        self.assertNotRegex(self.logs.getvalue(), r"secret|sensitive|private backup|X{32}")
        self.assertIn('"counts":"writers_stopped"', self.logs.getvalue())

    def test_live_backup_keeps_services_running(self):
        self.deploy_old()
        args = ["release.py", "--root", str(self.root), "--backup-current"]
        with patch("sys.argv", args), patch.object(os, "geteuid", return_value=0, create=True), \
                patch.object(os, "umask"), patch.object(release, "exclusive") as lock:
            self.assertEqual(release.main(), 0)
            lock.assert_called_once_with(self.root)
        self.assertActive("1-1")
        self.assertTrue(all(cmd[0] in ("ps", "exec") for _, cmd in self.engine.history))
        self.assertFalse(any("backend.samples.online" in cmd for _, cmd in self.engine.history))
        backup, = (self.root / "backups").glob("*.dump")
        self.assertEqual(Path(str(backup) + ".sha256").read_text(),
                         f"{release.digest(backup)}  {backup.name}\n")
        self.assertIn('"counts":"pre_dump_sample"', self.logs.getvalue())

    def test_live_backup_refuses_unverified_state(self):
        with self.assertRaisesRegex(release.Failure, "no successful"):
            release.backup_current(self.root)
        self.deploy_old()
        self.engine.revision = "0006"
        with self.assertRaisesRegex(release.Failure, "differs"):
            release.backup_current(self.root)
        self.engine.revision = "0005"
        (self.root / "database-image").write_text("other")
        with self.assertRaisesRegex(release.Failure, "image mismatch"):
            release.backup_current(self.root)
        (self.root / "pending.json").write_text("{}")
        with self.assertRaisesRegex(release.Failure, "interrupted"):
            release.backup_current(self.root)
        self.assertFalse((self.root / "backups").exists())

    def test_live_backup_requires_admin_and_separate_mode(self):
        args = ["release.py", "--root", str(self.root), "--backup-current"]
        with patch("sys.argv", args), patch.object(os, "geteuid", return_value=1000, create=True), \
                patch.object(os, "umask"), patch.object(release, "exclusive") as lock:
            self.assertEqual(release.main(), 1)
            lock.assert_not_called()
        with patch("sys.argv", [*args, "--release", str(self.first.path)]), \
                patch("sys.stderr", io.StringIO()), self.assertRaises(SystemExit) as exit_code:
            release.main()
        self.assertEqual(exit_code.exception.code, 2)

    def test_stale_approval_and_rerun(self):
        self.deploy_old()
        with self.assertRaisesRegex(release.Failure, "stale"):
            release.deploy(self.first)
        self.assertEqual(self.engine.history, [])
        release.deploy(self.candidate(1, attempt=2))
        self.assertActive("1-2")

    def test_schema_and_image_preflight_before_stop(self):
        self.deploy_old()
        candidate = self.candidate(2, ("0001",))
        with self.assertRaisesRegex(release.Failure, "recognize"):
            release.deploy(candidate)
        self.engine.images[candidate.images["web"]["tag"]] = "wrong"
        with self.assertRaisesRegex(release.Failure, "mismatch"):
            release.deploy(candidate)
        self.assertFalse(any(c[0] == "stop" for _, c in self.engine.history))
        self.assertActive("1-1")

    def test_incomplete_backup_does_not_publish_or_upgrade(self):
        self.deploy_old()
        self.engine.fail = "pg_restore"
        with self.assertRaises(release.Failure):
            release.deploy(self.candidate(2))
        self.assertEqual(list((self.root / "backups").iterdir()), [])
        self.assertFalse(any(c[0] == "up" and tag.endswith("2-1") for tag, c in self.engine.history))
        self.assertActive("1-1")

    def test_rollback_uses_original_images(self):
        self.deploy_old()
        self.engine.fail = "smoke"
        with self.assertRaises(release.Failure):
            release.deploy(self.candidate(2))
        self.assertActive("1-1")
        self.assertTrue(any(tag.endswith("1-1") and c[0] == "up" and c[-1] == "worker"
                            for tag, c in self.engine.history))

    def test_migration_changed_requires_manual_recovery(self):
        self.deploy_old()
        self.engine.target = "0006"
        self.engine.fail = "init"
        candidate = self.candidate(2, ("0001", "0005", "0006"))
        with self.assertRaisesRegex(release.Failure, "operator recovery"):
            release.deploy(candidate)
        self.assertTrue((self.root / "pending.json").exists())
        self.assertEqual([c[0] for _, c in self.engine.history if c[0] in ("up", "stop")][-1], "stop")
        self.assertFalse(any(c[0] == "up" and tag.endswith("1-1") for tag, c in self.engine.history))
        with self.assertRaisesRegex(release.Failure, "interrupted"):
            release.deploy(candidate)

    def test_failed_first_deploy_has_no_current_version(self):
        self.engine.fail = "smoke"
        with self.assertRaises(release.Failure):
            release.deploy(self.first)
        self.assertActive(None)
        self.assertEqual(self.engine.history[-1][1][0], "stop")
        self.assertFalse(any("down" in c for _, c in self.engine.history))

    @unittest.skipUnless(os.name == "posix", "Linux file locking")
    def test_both_branches_share_one_lock(self):
        with release.exclusive(self.root):
            with self.assertRaisesRegex(release.Failure, "active"):
                with release.exclusive(self.root):
                    self.fail("two concurrent deployments")


if __name__ == "__main__":
    unittest.main()

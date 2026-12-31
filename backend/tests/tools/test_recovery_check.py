"""I2-L06 #136: offline recovery checker, good/bad fixtures and read-only CLI."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from backend.tools.recovery_check import compare, main

ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "backend/samples/fixtures/i2/recovery"


def load(name: str):
    return json.loads((FIXTURES / (name + ".json")).read_text(encoding="utf-8"))


def codes(report):
    return {violation["code"] for violation in report["violations"]}


def test_recovery_snapshot_passes_and_reports_filled_and_shared_resources():
    report = compare(load("manifest"), load("before"), load("after"))
    assert report["ok"] is True
    assert report["added"] == ["alias", "missing"]
    assert report["beforeUnfilled"] == ["alias", "missing"]
    assert report["missing"] == [] and report["unexpected"] == []
    assert report["duplicates"] == {"before": [], "after": [], "manifest": []}
    assert report["run"]["batchChanged"] is False
    assert report["firstCounts"]["match"] is True
    assert report["firstCounts"]["before"] == {"published": 1, "linked": 1, "pending": 1, "failed": 0}
    assert report["firstCounts"]["after"] == {"published": 1, "linked": 2, "pending": 2, "failed": 0}
    assert report["firstCounts"]["expectedDelta"] == {"published": 0, "linked": 1, "pending": 1, "failed": 0}
    shared = report["sharedResources"]
    assert {"resourceId": "1", "inputKeys": ["alias", "fresh", "known"], "postIds": ["1"]} in shared
    assert report["violations"] == []


def test_manual_review_only_changes_current_result_and_is_not_an_anomaly():
    report = compare(load("manifest"), load("before"), load("after_review"))
    assert report["ok"] is True
    assert report["currentOutcomeChanges"] == [
        {"inputKey": "reviewed", "before": "pending", "after": "returned"}
    ]
    assert report["firstCounts"]["match"] is True
    assert "initialOutcome_changed" not in codes(report)
    assert "first_statistics_changed" not in codes(report)


@pytest.mark.parametrize(
    "name, expected_code, expected_key",
    [
        ("bad_missing", "missing_input", "missing"),
        ("bad_duplicate_post", "duplicate_publication", "known"),
        ("bad_duplicate_post", "postIds_changed", "known"),
        ("bad_batch", "batch_changed", None),
        ("bad_first_changed", "initialOutcome_changed", "fresh"),
        ("bad_first_changed", "first_statistics_changed", None),
    ],
)
def test_bad_recovery_is_identifiable(name, expected_code, expected_key):
    report = compare(load("manifest"), load("before"), load(name))
    assert report["ok"] is False
    assert expected_code in codes(report)
    if expected_key is not None:
        matching = [v for v in report["violations"] if v["code"] == expected_code]
        assert any(
            v.get("inputKey") == expected_key or expected_key in v.get("inputKeys", [])
            for v in matching
        )


def test_k06_real_snapshot_field_names_are_supported():
    manifest = {"runId": 2, "batchKey": "b", "items": [{"inputKey": "k", "snapshot": {"title": "A"}}]}
    before = {"id": 2, "batch": "b", "status": "running", "items": [
        {"key": "k", "receipt": None, "initial": None, "current": None, "snapshot": {"title": "A"}}
    ]}
    after = {"id": 2, "batch": "b", "status": "completed", "items": [
        {"key": "k", "receipt": 1, "initial": "published", "current": "published",
         "resource": 1, "post": 1, "snapshot": {"title": "A"}}
    ]}
    report = compare(manifest, before, after)
    assert report["ok"] is True
    assert report["added"] == ["k"]
    assert report["run"]["after"]["runId"] == "2"


def test_cli_exit_codes_json_and_input_files_are_not_changed(tmp_path):
    argv = ["--manifest", str(FIXTURES / "manifest.json"), "--before", str(FIXTURES / "before.json")]
    files = [FIXTURES / "manifest.json", FIXTURES / "before.json", FIXTURES / "after.json"]
    fingerprint = lambda: [hashlib.sha256(path.read_bytes()).hexdigest() for path in files]
    before_hash = fingerprint()
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    command = [sys.executable, "-m", "backend.tools.recovery_check", *argv, "--after", str(FIXTURES / "after.json"), "--json"]
    good = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")
    assert good.returncode == 0, good.stderr
    parsed = json.loads(good.stdout)
    assert parsed["ok"] is True and parsed["added"] == ["alias", "missing"]
    assert fingerprint() == before_hash

    bad = subprocess.run(
        [*command[:-2], str(FIXTURES / "bad_missing.json"), "--json"],
        cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
    )
    assert bad.returncode == 1
    assert "missing_input" in {v["code"] for v in json.loads(bad.stdout)["violations"]}
    assert fingerprint() == before_hash

    # Same files can be checked repeatedly without changing their bytes.
    repeat = subprocess.run(command, cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8")
    assert repeat.returncode == 0 and repeat.stdout == good.stdout
    assert fingerprint() == before_hash

    invalid = subprocess.run(
        [sys.executable, "-m", "backend.tools.recovery_check", "--manifest", "/no/such/file",
         "--before", str(files[1]), "--after", str(files[2])],
        cwd=ROOT, env=env, capture_output=True, text=True, encoding="utf-8",
    )
    assert invalid.returncode == 2

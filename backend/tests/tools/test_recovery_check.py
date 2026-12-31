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


def entry(snapshot, key):
    return next(row for row in snapshot["items"] if row["inputKey"] == key)


@pytest.mark.parametrize("decision", ["published", "linked"])
@pytest.mark.parametrize("with_resource", [True, False])
def test_approval_can_fill_missing_references_without_replacing_them(decision, with_resource):
    before, after = load("before"), load("after")
    row = entry(after, "reviewed")
    # The API keeps the original candidate at the item level after review.
    row.pop("outcome")
    row["receipt"] = {"receiptId": "9", "outcome": decision, "postId": "2"}
    if with_resource:
        row["resourceId"] = "2"
    report = compare(load("manifest"), before, after)
    assert report["ok"] and not report["changedReferences"]
    assert report["currentOutcomeChanges"] == [
        {"inputKey": "reviewed", "before": "pending", "after": decision}
    ]
    row["receipt"]["postId"] = "3"
    row["postIds"] = ["3", "4"]
    assert "duplicate_publication" in codes(compare(load("manifest"), before, after))


@pytest.mark.parametrize("where", ["before", "after"])
def test_duplicate_receipt_locates_all_owners(where):
    before, after = load("before"), load("after")
    snapshot = before if where == "before" else after
    entry(snapshot, "known")["receipt"]["receiptId"] = 10
    report = compare(load("manifest"), before, after)
    issue = next(v for v in report["violations"] if v["code"] == "duplicate_receipt")
    assert issue["where"] == where and issue["receiptId"] == "10"
    assert issue["inputKeys"] == ["fresh", "known"]


@pytest.mark.parametrize("field", ["runId", "batchKey"])
@pytest.mark.parametrize("missing", ["before", "after"])
def test_missing_batch_identity_is_not_evidence_of_same_batch(field, missing):
    before, after = load("before"), load("after")
    (before if missing == "before" else after)["run"].pop(field)
    report = compare(load("manifest"), before, after)
    assert not report["ok"] and report["run"]["batchChanged"]
    assert report["run"]["batchChanges"][0]["field"] == field
    assert report["run"]["batchChanges"][0]["where"] == missing


def test_alias_conflicts_and_original_candidate_change():
    after = load("after")
    entry(after, "known")["receipt"]["postId"] = "999"
    row = entry(after, "reviewed")
    row["candidateId"] = row["receipt"]["candidateId"] = "99"
    report = compare(load("manifest"), load("before"), after)
    assert {"candidateId_changed", "field_conflict"} <= codes(report)
    assert any(v.get("inputKey") == "known" and v.get("field") == "postId"
               for v in report["violations"])


def test_unknown_initial_outcome_is_invalid_without_summary():
    after = load("after")
    after["run"].pop("initialCounts")
    entry(after, "alias")["initialOutcome"] = "unknown"
    assert "invalid_initial_outcome" in codes(compare(load("manifest"), load("before"), after))


def test_cli_new_receipt_cannot_reuse_old_number(tmp_path, capsys):
    after = load("after")
    entry(after, "alias")["receipt"]["receiptId"] = "10"
    path = tmp_path / "duplicate.json"
    path.write_text(json.dumps(after), encoding="utf-8")
    result = main(["--manifest", str(FIXTURES / "manifest.json"), "--before",
                   str(FIXTURES / "before.json"), "--after", str(path), "--json"])
    assert result == 1
    report = json.loads(capsys.readouterr().out)
    assert not report["ok"] and "duplicate_receipt" in codes(report)


def test_real_k06_evidence_report_is_unchanged():
    def read(name):
        path = ROOT / "docs/testing/i2/136" / f"real-{name}.json"
        return json.loads(path.read_text(encoding="utf-8"))

    assert compare(read("manifest"), read("before"), read("after")) == read("report")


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

"""I2-L06 #136: read-only comparison of harvest recovery snapshots.

Usage:
    python -m backend.tools.recovery_check --manifest M --before B --after A
    python -m backend.tools.recovery_check --manifest M --before B --after A --json

The tool only reads JSON files. It never connects to a database and never
writes an input/output file. Exit codes: 0 pass, 1 recovery anomaly, 2 invalid
arguments/JSON.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

OUTCOMES = ("published", "linked", "pending", "failed")


@dataclass(frozen=True)
class Snapshot:
    run_id: str | None
    batch_key: str | None
    status: str | None
    retries: int | None
    initial_counts: dict[str, int] | None
    items: list[dict[str, Any]]


@dataclass(frozen=True)
class Item:
    key: str | None
    initial: str | None
    current: str | None
    receipt: str | None
    resource: str | None
    posts: tuple[str, ...]
    candidate: str | None
    snapshot: Any
    index: int


def _first(*values):
    for value in values:
        if value is not None and value != "":
            return value
    return None


def _ident(value) -> str | None:
    if value is None or value == "" or isinstance(value, bool):
        return None
    if isinstance(value, (int, str)):
        return str(value)
    return None


def _count_map(value) -> dict[str, int] | None:
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ValueError("initialCounts must be an object")
    result = {name: 0 for name in OUTCOMES}
    for name, count in value.items():
        if name not in result or not isinstance(count, int) or isinstance(count, bool) or count < 0:
            raise ValueError("initialCounts must contain non-negative integer outcome counts")
        result[name] = count
    return result


def _snapshot(document: Any) -> Snapshot:
    if isinstance(document, list):
        run = {}
        items = document
    elif isinstance(document, dict):
        run = document.get("run") if isinstance(document.get("run"), dict) else {}
        items = document.get("items")
    else:
        raise ValueError("snapshot must be an object or an item list")
    if not isinstance(items, list):
        raise ValueError("snapshot items must be a list")

    run_id = _ident(_first(document.get("runId") if isinstance(document, dict) else None,
                           run.get("runId"), run.get("id"),
                           document.get("id") if isinstance(document, dict) else None))
    batch = _first(
        document.get("batchKey") if isinstance(document, dict) else None,
        document.get("batch") if isinstance(document, dict) else None,
        run.get("batchKey"), run.get("batch"),
    )
    status = _first(run.get("status"), document.get("status") if isinstance(document, dict) else None)
    retries = _first(run.get("retries"), run.get("retry_count"),
                     document.get("retries") if isinstance(document, dict) else None,
                     document.get("retry_count") if isinstance(document, dict) else None)
    if retries is not None:
        if isinstance(retries, bool) or not isinstance(retries, int):
            raise ValueError("retries must be an integer")
    initial_counts = _count_map(_first(
        run.get("initialCounts"), run.get("initial_counts"),
        document.get("initialCounts") if isinstance(document, dict) else None,
        document.get("initial_counts") if isinstance(document, dict) else None,
    ))
    return Snapshot(
        run_id=run_id,
        batch_key=str(batch) if batch is not None else None,
        status=str(status) if status is not None else None,
        retries=retries,
        initial_counts=initial_counts,
        items=[_item(raw, index) for index, raw in enumerate(items)],
    )


def _item(raw: Any, index: int) -> Item:
    if not isinstance(raw, dict):
        raise ValueError(f"snapshot item {index} must be an object")
    key = _ident(_first(raw.get("inputKey"), raw.get("key")))
    receipt_raw = raw.get("receipt")
    receipt_obj = receipt_raw if isinstance(receipt_raw, dict) else {}
    receipt_id = _first(
        _ident(receipt_raw) if not isinstance(receipt_raw, dict) else None,
        _ident(receipt_obj.get("receiptId")),
        _ident(raw.get("receiptId")),
    )
    initial = _first(raw.get("initialOutcome"), raw.get("initial"))
    current = _first(raw.get("outcome"), receipt_obj.get("outcome"), raw.get("current"))
    receipt_post = _ident(receipt_obj.get("postId"))
    receipt_candidate = _ident(receipt_obj.get("candidateId"))

    posts: list[str] = []
    raw_posts = raw.get("postIds")
    if isinstance(raw_posts, list):
        posts = [post for value in raw_posts if (post := _ident(value)) is not None]
    else:
        one_post = _ident(_first(raw.get("postId"), raw.get("post"), receipt_post))
        if one_post is not None:
            posts = [one_post]

    return Item(
        key=key,
        initial=str(initial) if initial is not None else None,
        current=str(current) if current is not None else None,
        receipt=receipt_id,
        resource=_ident(_first(raw.get("resourceId"), raw.get("resource"))),
        posts=tuple(posts),
        candidate=_ident(_first(raw.get("candidateId"), raw.get("candidate"), receipt_candidate)),
        snapshot=raw.get("snapshot"),
        index=index,
    )


def _manifest(document: Any) -> tuple[str | None, str | None, list[dict[str, Any]], list[dict[str, Any]]]:
    if isinstance(document, list):
        run = {}
        raw_items = document
    elif isinstance(document, dict):
        run = document.get("run") if isinstance(document.get("run"), dict) else {}
        raw_items = document.get("items")
    else:
        raise ValueError("manifest must be an object or an item list")
    if not isinstance(raw_items, list):
        raise ValueError("manifest items must be a list")
    run_id = _ident(_first(document.get("runId") if isinstance(document, dict) else None,
                           run.get("runId"), run.get("id"),
                           document.get("id") if isinstance(document, dict) else None))
    batch = _first(
        document.get("batchKey") if isinstance(document, dict) else None,
        document.get("batch") if isinstance(document, dict) else None,
        run.get("batchKey"), run.get("batch"),
    )
    entries = []
    violations = []
    for index, raw in enumerate(raw_items):
        if not isinstance(raw, dict):
            raise ValueError(f"manifest item {index} must be an object")
        key = _ident(_first(raw.get("inputKey"), raw.get("key")))
        if key is None:
            violations.append({"code": "invalid_input_key", "inputKey": None,
                               "message": f"manifest item {index} has no inputKey"})
        entries.append({"key": key, "snapshot": raw.get("snapshot")})
    return run_id, str(batch) if batch is not None else None, entries, violations


def _index(items: list[Item]) -> tuple[dict[str, Item], list[str], list[Item]]:
    groups: dict[str, list[Item]] = defaultdict(list)
    unnamed = []
    for item in items:
        if item.key is None:
            unnamed.append(item)
        else:
            groups[item.key].append(item)
    duplicates = sorted(key for key, values in groups.items() if len(values) > 1)
    return ({key: values[0] for key, values in groups.items()}, duplicates, unnamed)


def _outcome_counts(items: list[Item]) -> dict[str, int]:
    counts = {name: 0 for name in OUTCOMES}
    for item in items:
        if item.initial in counts:
            counts[item.initial] += 1
    return counts


def _add(violations: list[dict], code: str, message: str, **extra) -> None:
    violations.append({"code": code, "message": message, **extra})


def compare(manifest_document: Any, before_document: Any, after_document: Any) -> dict[str, Any]:
    """Return a deterministic report without modifying any input object."""
    manifest_run, manifest_batch, manifest_entries, violations = _manifest(manifest_document)
    before = _snapshot(before_document)
    after = _snapshot(after_document)

    manifest_map: dict[str, dict[str, Any]] = {}
    duplicate_manifest = []
    for entry in manifest_entries:
        key = entry["key"]
        if key is None:
            continue
        if key in manifest_map:
            duplicate_manifest.append(key)
        else:
            manifest_map[key] = entry
    for key in sorted(set(duplicate_manifest)):
        _add(violations, "duplicate_input", "manifest 含重复 inputKey", inputKey=key, where="manifest")
    manifest_keys = sorted(manifest_map)

    before_map, before_duplicates, before_unnamed = _index(before.items)
    after_map, after_duplicates, after_unnamed = _index(after.items)
    for key in before_duplicates:
        _add(violations, "duplicate_input", "恢复前快照含重复 inputKey", inputKey=key, where="before")
    for key in after_duplicates:
        _add(violations, "duplicate_input", "恢复后快照含重复 inputKey", inputKey=key, where="after")
    for label, items in (("before", before_unnamed), ("after", after_unnamed)):
        for item in items:
            _add(violations, "invalid_input_key", f"{label} 第 {item.index} 项缺少 inputKey", inputKey=None, where=label)

    # Batch identity: manifest, pre-recovery and post-recovery must describe
    # the same task. A changed run id or batch key is never a normal recovery.
    batch_checks = [
        ("manifest", manifest_run, manifest_batch),
        ("before", before.run_id, before.batch_key),
        ("after", after.run_id, after.batch_key),
    ]
    batch_changes = []
    for label, run_id, batch_key in batch_checks:
        if manifest_run is not None and run_id is not None and run_id != manifest_run:
            batch_changes.append({"field": "runId", "where": label, "expected": manifest_run, "actual": run_id})
        if manifest_batch is not None and batch_key is not None and batch_key != manifest_batch:
            batch_changes.append({"field": "batchKey", "where": label, "expected": manifest_batch, "actual": batch_key})
    if before.run_id is not None and after.run_id is not None and before.run_id != after.run_id:
        batch_changes.append({"field": "runId", "where": "before->after", "expected": before.run_id, "actual": after.run_id})
    if before.batch_key is not None and after.batch_key is not None and before.batch_key != after.batch_key:
        batch_changes.append({"field": "batchKey", "where": "before->after", "expected": before.batch_key, "actual": after.batch_key})
    for change in batch_changes:
        _add(violations, "batch_changed", "采集批次标识发生变化", **change)

    before_keys = set(before_map)
    after_keys = set(after_map)
    before_missing = sorted(set(manifest_keys) - before_keys)
    before_unfilled = sorted(key for key in manifest_keys if key not in before_map or before_map[key].receipt is None)
    missing = sorted(key for key in manifest_keys if key not in after_map or after_map[key].receipt is None)
    unexpected = sorted(after_keys - set(manifest_keys))
    for key in sorted(key for key in manifest_keys if key not in after_map):
        _add(violations, "missing_input", "恢复后快照遗漏原始清单条目", inputKey=key)
    for key in sorted(key for key in manifest_keys if key in after_map and after_map[key].receipt is None):
        _add(violations, "missing_receipt", "恢复后条目仍没有回执", inputKey=key)
    for key in unexpected:
        _add(violations, "unexpected_input", "恢复后出现原始清单之外的输入", inputKey=key)
    for key in before_missing:
        # Not an anomaly by itself: recovery is allowed to add records that
        # were not present when the first snapshot was taken.
        pass

    added = sorted(
        key for key, item in after_map.items()
        if item.receipt is not None and (key not in before_map or before_map[key].receipt is None)
    )
    for key in sorted(key for key, item in after_map.items() if item.receipt is not None and item.initial is None):
        _add(violations, "missing_initial_outcome", "恢复后回执缺少首次处理结果", inputKey=key)

    changed_references = []
    initial_changes = []
    current_changes = []
    snapshot_changes = []
    for key in sorted(before_keys & after_keys):
        old, new = before_map[key], after_map[key]
        if old.snapshot is not None and new.snapshot is not None and old.snapshot != new.snapshot:
            snapshot_changes.append({"inputKey": key, "where": "before->after"})
        if old.receipt is not None:
            for field, old_value, new_value in (
                ("receiptId", old.receipt, new.receipt),
                ("resourceId", old.resource, new.resource),
                ("postIds", list(old.posts), list(new.posts)),
                ("initialOutcome", old.initial, new.initial),
            ):
                if old_value != new_value:
                    changed_references.append({
                        "inputKey": key, "field": field, "before": old_value, "after": new_value,
                    })
                    _add(violations, field + "_changed", "旧条目的既有引用被改写",
                         inputKey=key, field=field, before=old_value, after=new_value)
            if old.current != new.current:
                current_changes.append({
                    "inputKey": key, "before": old.current, "after": new.current,
                })
        elif new.receipt is not None:
            # Placeholder item present before, filled during recovery. This is
            # the expected path and is reported in ``added``.
            if new.initial is not None and old.initial is not None and old.initial != new.initial:
                initial_changes.append({
                    "inputKey": key, "before": old.initial, "after": new.initial,
                })
                _add(violations, "initialOutcome_changed", "旧条目首次结果被改写",
                     inputKey=key, before=old.initial, after=new.initial)

    for value in snapshot_changes:
        _add(violations, "snapshot_changed", "同一输入的快照内容发生变化", **value)
    for key, item in sorted(after_map.items()):
        manifest_snapshot = manifest_map.get(key, {}).get("snapshot")
        if manifest_snapshot is not None and item.snapshot is not None and manifest_snapshot != item.snapshot:
            _add(violations, "snapshot_changed", "恢复后条目与原始清单快照不一致", inputKey=key)
    for key, item in sorted(before_map.items()):
        manifest_snapshot = manifest_map.get(key, {}).get("snapshot")
        if manifest_snapshot is not None and item.snapshot is not None and manifest_snapshot != item.snapshot:
            _add(violations, "snapshot_changed", "恢复前条目与原始清单快照不一致", inputKey=key)

    # Duplicate publications: multiple inputs may legally share one resource
    # and one post, but one resource must not acquire multiple posts and one
    # post must not point at multiple resources.
    resource_posts: dict[str, set[str]] = defaultdict(set)
    resource_keys: dict[str, set[str]] = defaultdict(set)
    post_resources: dict[str, set[str | None]] = defaultdict(set)
    duplicate_publications = []
    for key, item in after_map.items():
        if item.resource is not None:
            resource_keys[item.resource].add(key)
            for post in item.posts:
                resource_posts[item.resource].add(post)
        if len(set(item.posts)) > 1:
            duplicate_publications.append({
                "inputKey": key, "resourceId": item.resource, "postIds": list(item.posts),
            })
            _add(violations, "duplicate_publication", "一条输入对应多个公开帖",
                 inputKey=key, postIds=list(item.posts))
        for post in item.posts:
            post_resources[post].add(item.resource)
    for resource, posts in sorted(resource_posts.items()):
        if len(posts) > 1:
            duplicate_publications.append({
                "resourceId": resource, "postIds": sorted(posts),
                "inputKeys": sorted(resource_keys[resource]),
            })
            _add(violations, "duplicate_publication", "同一原文出现多个公开帖",
                 resourceId=resource, postIds=sorted(posts),
                 inputKeys=sorted(resource_keys[resource]))
    for post, resources in sorted(post_resources.items()):
        if len(resources) > 1:
            duplicate_publications.append({
                "postId": post, "resourceIds": sorted(value for value in resources if value is not None),
            })
            _add(violations, "post_resource_mismatch", "同一公开帖对应多个原文",
                 postId=post, resourceIds=sorted(value for value in resources if value is not None))
    shared_resources = [
        {"resourceId": resource, "inputKeys": sorted(resource_keys[resource]),
         "postIds": sorted(resource_posts[resource])}
        for resource in sorted(resource_keys)
        if len(resource_keys[resource]) > 1
    ]

    before_counts = _outcome_counts(list(before_map.values()))
    after_counts = _outcome_counts(list(after_map.values()))
    added_counts = _outcome_counts([
        after_map[key] for key in added
    ])
    delta = {name: after_counts[name] - before_counts[name] for name in OUTCOMES}
    expected = added_counts
    first_counts_match = delta == expected

    summary_mismatches = []
    for label, snapshot in (("before", before), ("after", after)):
        if snapshot.initial_counts is not None:
            computed = before_counts if label == "before" else after_counts
            if snapshot.initial_counts != computed:
                summary_mismatches.append({"where": label, "reported": snapshot.initial_counts, "computed": computed})
                _add(violations, "initial_counts_mismatch", "快照汇总的首次统计与条目不一致", where=label)
    if not first_counts_match:
        _add(violations, "first_statistics_changed", "首次处理结果计数发生了非补齐导致的差异",
             before=before_counts, after=after_counts, expectedDelta=expected, actualDelta=delta)
    for change in initial_changes:
        _add(violations, "initialOutcome_changed", "旧条目首次结果被改写", **change)

    report = {
        "ok": not violations,
        "run": {
            "manifest": {"runId": manifest_run, "batchKey": manifest_batch},
            "before": {"runId": before.run_id, "batchKey": before.batch_key,
                       "status": before.status, "retries": before.retries},
            "after": {"runId": after.run_id, "batchKey": after.batch_key,
                      "status": after.status, "retries": after.retries},
            "batchChanged": bool(batch_changes),
            "batchChanges": batch_changes,
        },
        "items": {"manifest": len(manifest_keys), "before": len(before.items), "after": len(after.items)},
        "added": added,
        "beforeMissing": before_missing,
        "beforeUnfilled": before_unfilled,
        "missing": missing,
        "unexpected": unexpected,
        "duplicates": {"before": before_duplicates, "after": after_duplicates,
                       "manifest": sorted(set(duplicate_manifest))},
        "changedReferences": changed_references,
        "initialOutcomeChanges": initial_changes,
        "currentOutcomeChanges": current_changes,
        "firstCounts": {"before": before_counts, "after": after_counts,
                        "delta": delta, "expectedDelta": expected,
                        "match": first_counts_match},
        "summaryMismatches": summary_mismatches,
        "snapshotChanges": snapshot_changes,
        "sharedResources": shared_resources,
        "duplicatePublications": duplicate_publications,
        "violations": sorted(
            violations,
            key=lambda value: (value.get("code", ""), str(value.get("inputKey", "")), str(value.get("where", ""))),
        ),
    }
    return report


def _load(path: str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _print_human(report: dict[str, Any]) -> None:
    label = "OK" if report["ok"] else "FAILED"
    run = report["run"]
    print(f"{label} run={run['after']['runId'] or run['manifest']['runId']} "
          f"batch={run['after']['batchKey'] or run['manifest']['batchKey']}")
    print("added: " + (", ".join(report["added"]) or "none"))
    print("missing: " + (", ".join(report["missing"]) or "none"))
    print("unexpected: " + (", ".join(report["unexpected"]) or "none"))
    print("duplicates: " + (", ".join(report["duplicates"]["after"]) or "none"))
    print("batchChanged: " + str(run["batchChanged"]))
    print("firstCounts: " + json.dumps(report["firstCounts"], ensure_ascii=False, sort_keys=True))
    print("currentOutcomeChanges: " + json.dumps(report["currentOutcomeChanges"], ensure_ascii=False))
    print("sharedResources: " + json.dumps(report["sharedResources"], ensure_ascii=False))
    if report["violations"]:
        print("violations:")
        for violation in report["violations"]:
            print(" - " + json.dumps(violation, ensure_ascii=False, sort_keys=True))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only harvest recovery snapshot checker")
    parser.add_argument("--manifest", required=True, help="original harvest manifest JSON")
    parser.add_argument("--before", required=True, help="pre-recovery snapshot JSON")
    parser.add_argument("--after", required=True, help="post-recovery snapshot JSON")
    parser.add_argument("--json", action="store_true", help="print the full machine-readable report")
    args = parser.parse_args(argv)
    try:
        manifest = _load(args.manifest)
        before = _load(args.before)
        after = _load(args.after)
        report = compare(manifest, before, after)
    except (OSError, UnicodeError, json.JSONDecodeError, ValueError) as exc:
        print(f"invalid recovery input: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True))
    else:
        _print_human(report)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

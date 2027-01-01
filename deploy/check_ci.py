"""Tie the separate design/database workflow to this application push."""

import argparse
import json
import os
import re
import subprocess
import time


def api(path):
    return json.loads(subprocess.check_output(
        ["gh", "api", path], timeout=45, text=True, encoding="utf-8",
    ))


def verify(repo, branch, sha, query=api):
    root = f"repos/{repo}/actions"
    runs = query(f"{root}/workflows/verify.yml/runs?event=push&branch={branch}&head_sha={sha}")
    matches = [r for r in runs["workflow_runs"] if
               r["event"] == "push" and r["head_sha"] == sha and r["head_branch"] == branch
               and r["head_repository"]["full_name"] == repo]
    if not matches:
        return None
    run = max(matches, key=lambda r: r["id"])
    if run["status"] != "completed":
        return None
    if run["conclusion"] != "success":
        raise SystemExit("Verification failed or was cancelled")
    jobs = query(f"{root}/runs/{run['id']}/attempts/{run['run_attempt']}/jobs")["jobs"]
    for name in ("design", "postgres"):
        selected = [j for j in jobs if j["name"] == name]
        if len(selected) != 1 or selected[0]["conclusion"] != "success":
            raise SystemExit(f"Missing or unsuccessful {name} check")
    return run["id"]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--approved", action="store_true")
    args = parser.parse_args()
    repo, branch, sha = (os.environ[k] for k in ("GITHUB_REPOSITORY", "GITHUB_REF_NAME", "GITHUB_SHA"))
    if (os.environ["GITHUB_EVENT_NAME"] != "push" or branch not in ("dev", "main")
            or not re.fullmatch("[0-9a-f]{40}", sha)
            or not re.fullmatch("[0-9a-f]{64}", os.environ["CHECKSUM"])
            or not re.fullmatch("[1-9][0-9]*", os.environ["ARTIFACT"])):
        raise SystemExit("Missing artifact or invalid push identity")
    deadline = time.monotonic() + (0 if args.approved else 720)
    while True:
        run_id = verify(repo, branch, sha)
        if run_id:
            break
        if time.monotonic() >= deadline:
            raise SystemExit("No completed verification for this push")
        time.sleep(15)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as file:
        print(f"Verified {branch} at {sha} · [design and postgres]"
              f"(https://github.com/{repo}/actions/runs/{run_id})", file=file)
        print(f"\nBundle SHA-256: {os.environ['CHECKSUM']}", file=file)


if __name__ == "__main__":
    main()

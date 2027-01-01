import hashlib
from io import BytesIO
import json
from pathlib import Path
import shutil
import sys

import pytest
import yaml

from deploy import bundle, check_ci


REPO = "laiduo12345/SECourseDesign"
SHA = "a" * 40
BASE = Path(__file__).resolve().parents[2]


def test_environment_secrets_are_explicitly_passed_to_the_protected_job():
    def workflow(name):
        path = BASE / ".github/workflows" / name
        return yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)

    caller = workflow("i1.yml")["jobs"]["delivery"]
    callee = workflow("deploy-i2.yml")
    assert caller["uses"] == "./.github/workflows/deploy-i2.yml"
    assert caller["needs"] == "application"
    expected = {"DEPLOY_KEY": "DEVFORUM_SSH_KEY", "HOST_KEY": "DEVFORUM_KNOWN_HOSTS"}
    references = {name: "${{ secrets." + name + " }}" for name in expected.values()}
    assert caller.get("secrets") == references
    required = callee["on"]["workflow_call"]["secrets"]
    assert required == {name: {"required": "true"} for name in expected.values()}
    protected = callee["jobs"]["deploy"]
    assert protected["environment"]["name"] == "devforum"
    assert protected["needs"] == "gate"
    delivery, = [step["env"] for step in protected["steps"] if "DEPLOY_KEY" in step.get("env", {})]
    for key, name in expected.items():
        assert delivery[key] == references[name]


def results(**changes):
    run = dict(id=90, run_attempt=2, status="completed", conclusion="success",
               head_branch="dev", head_sha=SHA, head_repository={"full_name": REPO}, event="push")
    jobs = changes.pop("jobs", ["postgres", "design"])
    run.update(changes)

    def query(path):
        if "/workflows/verify.yml/" in path:
            return {"workflow_runs": [run]}
        assert path.endswith("/runs/90/attempts/2/jobs")
        return {"jobs": [{"name": name, "conclusion": "success"} for name in jobs]}

    return query


def test_only_checks_from_the_same_push():
    assert check_ci.verify(REPO, "dev", SHA, results()) == 90
    for change in ({"event": "pull_request"}, {"head_branch": "main"}, {"head_sha": "b"*40},
                   {"status": "queued"}, {"head_repository": {"full_name": "other/project"}}):
        assert check_ci.verify(REPO, "dev", SHA, results(**change)) is None
    for change in ({"conclusion": "failure"}, {"conclusion": "cancelled"}, {"jobs": ["postgres"]}):
        with pytest.raises(SystemExit):
            check_ci.verify(REPO, "dev", SHA, results(**change))


@pytest.fixture
def payload(tmp_path):
    for name in bundle.FILES:
        file = tmp_path / "control" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(BASE / name, file)
    (tmp_path / "releases").mkdir()
    data = b"image archive"
    chain = bundle.migrations(BASE)
    header = dict(run_id=35, attempt=2, branch="dev", sha=SHA, migrations=chain,
                  migration=chain[-1], size=len(data), archive=hashlib.sha256(data).hexdigest(),
                  images={k: {"tag": f"devforum-{k}:{SHA}", "id": "sha256:" + "f"*64}
                          for k in bundle.SERVICES}, files=bundle.controls(BASE))
    return header, data


def stream(header, data):
    return BytesIO(json.dumps(header).encode() + b"\n" + data)


def test_receive_is_immutable_and_preserves_local_controls(tmp_path, payload):
    release = bundle.receive(stream(*payload), tmp_path)
    assert release.name == "35-2"
    assert (release / "images.tar.gz").read_bytes() == payload[1]
    assert (release / "compose.yaml").read_bytes() == (BASE / "compose.yaml").read_bytes()
    assert not (release / "deploy/release.py").exists()
    if sys.platform != "win32":
        assert (release / "deploy/nginx/feed.rss").stat().st_mode & 0o004
    with pytest.raises(bundle.Rejected):
        bundle.receive(stream(*payload), tmp_path)


@pytest.mark.parametrize("error", ["branch", "config", "tag", "truncated", "changed", "extra"])
def test_invalid_bundle_never_becomes_a_release(tmp_path, payload, error):
    header, data = payload
    if error == "branch":
        header["branch"] = "other"
    if error == "config":
        header["files"]["compose.yaml"] = "d"*64
    if error == "tag":
        header["images"]["api"]["tag"] = "devforum-api:latest"
    if error == "truncated":
        data = data[:-2]
    if error == "changed":
        data = b"!" + data[1:]
    if error == "extra":
        data += b"!"
    with pytest.raises(bundle.Rejected):
        bundle.receive(stream(header, data), tmp_path)
    assert not list((tmp_path / "releases").iterdir())

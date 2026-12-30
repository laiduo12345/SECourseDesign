"""Check the JSON consumed by UI mocks against the hand-written OpenAPI document."""

import json
from pathlib import Path
from urllib.parse import urlsplit

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from backend.app.intake.models import CandidatesPage
from backend.app.reading.models import Post, PostPage, VoteResult
from backend.tests.contract import SPEC, resolve

EXAMPLES = Path(__file__).resolve().parents[2] / "api/examples/i2"
CASES = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in EXAMPLES.glob("*.json")}
OPERATIONS = {
    op["operationId"]: op
    for methods in SPEC["paths"].values()
    for op in methods.values()
}


def validator(schema):
    return Draft202012Validator(
        {**schema, "components": SPEC["components"]}, format_checker=FormatChecker()
    )


@pytest.mark.parametrize("group,name", [(g, k) for g, cases in CASES.items() for k in cases])
def test_mock_exchange(group, name):
    case = CASES[group][name]
    operation = OPERATIONS[case["operationId"]]
    params = [resolve(item) for item in operation.get("parameters", [])]
    fields = {p["name"]: p for p in params if p["in"] in ("path", "query")}
    assert case["params"].keys() <= fields.keys()
    for field, param in fields.items():
        if param.get("required") or field in case["params"]:
            validator(param["schema"]).validate(case["params"][field])
    if "requestBody" in operation:
        schema = operation["requestBody"]["content"]["application/json"]["schema"]
        assert validator(schema).is_valid(case["body"]) == (case["status"] != 422)
    response = resolve(operation["responses"][str(case["status"])])
    schema = response["content"]["application/json"]["schema"]
    validator(schema).validate(case["response"])
    model = {"Post": Post, "VoteResult": VoteResult, "PostPage": PostPage,
             "CandidatesPage": CandidatesPage}.get(schema["$ref"].split("/")[-1])
    if model:
        model.model_validate(case["response"])


def test_source_rules_and_retries():
    cases = CASES["sources"]
    assert cases["create"] == cases["replay"]
    assert cases["conflict"]["idempotencyKey"] == cases["create"]["idempotencyKey"]
    assert cases["conflict"]["body"] != cases["create"]["body"]
    config = cases["enableAuto"]["body"]
    assert config["domain"] == "数据库"
    assert urlsplit(config["feedUrl"]).hostname == "feeds.example.org"
    assert config["defaultBoardId"] == "1"
    valid = validator(SPEC["components"]["schemas"]["SourceInput"])
    for score in (-1, 0, 79, 80, 100, 101, 80.5):
        assert valid.is_valid(dict(config, reputation=score)) == (score in (0, 79, 80, 100))
    assert not valid.is_valid(dict(config, defaultBoardId="0"))


def test_refresh_is_personal_and_feature_text_is_public():
    cases = CASES["votes"]
    for key in ("positive", "negative", "personal"):
        refreshed = cases[key + "Refresh"]
        assert refreshed["actor"] == cases[key]["actor"]
        assert refreshed["response"]["myVote"] == cases[key]["response"]
        assert cases[key]["body"]["direction"] == cases[key]["response"]["direction"]
    for key in ("anotherRefresh", "withdrawRefresh"):
        assert "myVote" not in cases[key]["response"]
    assert cases["personalRefresh"]["response"]["summary"]["positiveVotes"] == 0
    assert not validator(SPEC["components"]["schemas"]["VoteResult"]).is_valid(
        {"status": "effective", "direction": "withdraw"}
    )
    featured = CASES["featured"]
    current, legacy = featured["publicList"]["response"]["items"]
    assert current["featureReason"] == featured["approve"]["body"]["reason"]
    assert "featureReason" not in legacy
    assert featured["restore"]["body"]["reason"] not in str(featured["publicList"])


def test_trace_from_harvest_to_decision():
    cases = CASES["intake"]
    candidate = cases["linked"]["response"]["items"][0]
    entry = cases["run"]["response"]["items"][0]
    assert entry["initialOutcome"] == "pending" and entry["receipt"]["outcome"] == "linked"
    assert candidate["receiptIds"] == [x["receiptId"] for x in candidate["inputs"]]
    assert candidate["inputs"][-1]["runId"] == cases["run"]["params"]["runId"]
    assert candidate["inputs"][-1]["receiptId"] == entry["receipt"]["receiptId"]
    decision = cases["decision"]["response"]["items"][0]
    assert decision["targetKey"] == "candidate/" + entry["candidateId"]
    check = validator(SPEC["components"]["schemas"]["AuditPage"])
    assert not check.is_valid({"items": [dict(decision, taskKey="harvest/3")]})
    assert not check.is_valid({"items": [{k: v for k, v in decision.items() if k != "operatorId"}]})
    member = candidate["inputs"][2]
    assert not validator(SPEC["components"]["schemas"]["MemberInput"]).is_valid(
        dict(member, inputKey="private")
    )

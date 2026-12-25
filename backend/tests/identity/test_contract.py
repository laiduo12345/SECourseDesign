"""Compare the implemented identity subset, not all future community endpoints."""

from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator, FormatChecker

from .helpers import CREDS, MEMBERS, SESSION, headers, login

SPEC = yaml.safe_load((Path(__file__).resolve().parents[3] / "api/openapi.yaml").read_text("utf-8"))
PREFIX = SPEC["servers"][0]["url"]
CASES = [("/session", "get"), ("/session", "post"), ("/session", "delete"), ("/members", "post")]


def resolve(value):
    if "$ref" not in value:
        return value
    target = SPEC
    for key in value["$ref"].removeprefix("#/").split("/"):
        target = target[key]
    return target


def shape(schema):
    if isinstance(schema, list):
        return [shape(value) for value in schema]
    if isinstance(schema, dict):
        return {
            key: shape(value)
            for key, value in schema.items()
            if key not in {"description", "examples", "example", "title", "default"}
            and (key, value) != ("format", "password")
        }
    return schema


@pytest.mark.parametrize("path,method", CASES)
def test_exported_contract(app, path, method):
    published = app.openapi()
    expected = SPEC["paths"][path][method]
    actual = published["paths"][PREFIX + path][method]
    assert actual["operationId"] == expected["operationId"]
    # Anonymous and cookie authentication are alternatives, in either order.
    assert sorted(actual["security"], key=len) == sorted(
        expected.get("security", SPEC["security"]), key=len
    )
    assert shape(actual.get("parameters", [])) == [
        shape(resolve(item)) for item in expected.get("parameters", [])
    ]
    assert shape(actual.get("requestBody")) == shape(expected.get("requestBody"))
    assert shape(actual["responses"]) == {
        code: shape(resolve(response)) for code, response in expected["responses"].items()
    }


def test_schemas_and_no_test_probe(app, client):
    components = app.openapi()["components"]
    for name in ("Credentials", "Session", "Error", "Register"):
        assert shape(components["schemas"][name]) == shape(SPEC["components"]["schemas"][name])
    assert (
        components["securitySchemes"]["sessionCookie"]
        == SPEC["components"]["securitySchemes"]["sessionCookie"]
    )
    assert client.post("/test/write").status_code == 404


def test_real_responses(client):
    def check(response):
        path = response.request.url.path.removeprefix(PREFIX)
        operation = SPEC["paths"][path][response.request.method.lower()]
        expected = resolve(operation["responses"][str(response.status_code)])
        if "content" in expected:
            schema = resolve(expected["content"]["application/json"]["schema"])
            Draft202012Validator(schema, format_checker=FormatChecker()).validate(response.json())
        else:
            assert response.content == b""
        for name in expected.get("headers", {}):
            assert name in response.headers

    check(client.get(SESSION))
    check(client.post(MEMBERS, headers=headers(client), json=CREDS))
    check(client.post(MEMBERS, headers=headers(client), json=CREDS))
    check(client.post(SESSION, headers=headers(client), json=dict(CREDS, password="wrong")))
    check(client.post(SESSION, headers=headers(client), json={}))
    check(login(client))
    check(client.get(SESSION))
    check(client.delete(SESSION))
    check(client.delete(SESSION, headers=headers(client)))
    check(client.delete(SESSION, headers=headers(client)))
    for _ in range(6):
        check(client.post(SESSION, headers=headers(client), json=dict(CREDS, password="wrong")))

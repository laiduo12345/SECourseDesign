"""Compare the implemented identity subset, not all future community endpoints."""

import pytest
from jsonschema import Draft202012Validator, FormatChecker

from backend.tests.contract import PREFIX, SPEC, resolve, shape

from .helpers import CREDS, MEMBERS, SESSION, headers, login

CASES = [
    ("/session", "get"), ("/session", "post"), ("/session", "delete"), ("/members", "post"),
    ("/members/{memberId}", "get"), ("/me/profile", "put"),
]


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
    actual_parameters = shape(actual.get("parameters", []))
    expected_parameters = [shape(resolve(item)) for item in expected.get("parameters", [])]
    assert sorted(actual_parameters, key=lambda p: p["name"]) == sorted(expected_parameters, key=lambda p: p["name"])
    assert shape(actual.get("requestBody")) == shape(expected.get("requestBody"))
    assert shape(actual["responses"]) == {
        code: shape(resolve(response)) for code, response in expected["responses"].items()
    }


def test_schemas_and_no_test_probe(app, client):
    components = app.openapi()["components"]
    for name in ("Credentials", "Session", "Error", "Register", "ProfileInput", "Profile"):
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

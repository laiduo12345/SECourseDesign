from jsonschema import Draft202012Validator, FormatChecker

from backend.tests.contract import PREFIX, SPEC, resolve, shape

from .helpers import ARTICLE, DRAFTS, EXTERNAL, write_headers


def parameters(op):
    # Header order is not significant. Optional query parameters default to required=false.
    params = [resolve(item) for item in op["parameters"]]
    return {p["name"]: shape({"required": False, **p}) for p in params}


def test_exported_contract(app):
    published = app.openapi()
    for path in ["/drafts", "/drafts/{draftId}"]:
        for method, expected in SPEC["paths"][path].items():
            actual = published["paths"][PREFIX + path][method]
            assert actual["operationId"] == expected["operationId"]
            assert actual["security"] == SPEC["security"]
            assert parameters(actual) == parameters(expected)
            assert shape(actual.get("requestBody")) == shape(expected.get("requestBody"))
            assert shape(actual["responses"]) == {
                code: shape(resolve(v)) for code, v in expected["responses"].items()
            }
    for name in ("Draft", "DraftResult", "DraftView", "DraftsPage"):
        assert shape(published["components"]["schemas"][name]) == shape(
            SPEC["components"]["schemas"][name]
        )


def test_real_responses(author):
    def check(response, status):
        assert response.status_code == status
        route = "/drafts" if response.request.url.path == DRAFTS else "/drafts/{draftId}"
        operation = SPEC["paths"][route][response.request.method.lower()]
        expected = resolve(operation["responses"][str(status)])
        if "content" not in expected:
            assert response.content == b""
            return
        schema = resolve(expected["content"]["application/json"]["schema"])
        validator = Draft202012Validator(
            {**schema, "components": SPEC["components"]}, format_checker=FormatChecker()
        )
        validator.validate(response.json())
        if status < 300:
            assert response.headers["Cache-Control"] == "no-store"
        return response.json()

    h = write_headers(author)
    result = check(author.post(DRAFTS, headers=h, json=ARTICLE), 201)
    url = DRAFTS + "/" + result["draftId"]
    check(author.get(url), 200)
    check(author.get(DRAFTS), 200)
    check(author.put(url, json=EXTERNAL, headers=h), 422)
    check(author.put(url, json=EXTERNAL, headers=write_headers(author, "save", 1)), 200)
    check(author.get(url), 200)
    check(author.delete(url, headers=write_headers(author, "delete", 1)), 409)
    check(author.delete(url, headers=write_headers(author, "delete", 2)), 204)
    check(author.get(url), 404)

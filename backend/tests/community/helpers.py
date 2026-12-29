from concurrent.futures import ThreadPoolExecutor
from time import monotonic, sleep

from jsonschema import Draft202012Validator, FormatChecker
from sqlalchemy import text

from backend.tests.contract import PREFIX, SPEC, resolve, shape
from backend.tests.drafts.helpers import create, write_headers
from backend.tests.identity.helpers import SESSION, client_for, error, headers


def question(author, *, publish=True):
    path = create(
        author,
        {"kind": "question", "title": "Q", "boardId": "1", "bodyMarkdown": "Body"},
    )
    post = path.split("/")[-1]
    if publish:
        response = author.post(
            path + "/publication", headers=write_headers(author, "pub", version=1)
        )
        assert response.status_code == 200 and response.json() == {"postId": post}
    return post


def assert_contract(app, paths, models, *, methods=None):
    def params(op):
        items = [resolve(v) for v in op["parameters"]]
        return {p["name"]: shape({"required": False, **p}) for p in items}

    schema = app.openapi()
    for path in paths:
        for method in methods or SPEC["paths"][path]:
            expected = SPEC["paths"][path][method]
            actual = schema["paths"][PREFIX + path][method]
            assert actual["operationId"] == expected["operationId"]
            assert sorted(actual["security"], key=len) == sorted(
                expected.get("security", SPEC["security"]), key=len
            )
            assert params(actual) == params(expected)
            assert shape(actual.get("requestBody")) == shape(
                expected.get("requestBody")
            )
            assert shape(actual["responses"]) == {
                code: shape(resolve(v)) for code, v in expected["responses"].items()
            }
    for name in models:
        assert shape(schema["components"]["schemas"][name]) == shape(
            SPEC["components"]["schemas"][name]
        )


def check_response(response, path, status):
    assert response.status_code == status, response.text
    operation = SPEC["paths"][path][response.request.method.lower()]
    entry = resolve(operation["responses"][str(status)])
    schema = entry["content"]["application/json"]["schema"]
    Draft202012Validator(
        {**schema, "components": SPEC["components"]}, format_checker=FormatChecker()
    ).validate(response.json())
    return response.json()


def assert_logout_while_waiting(
    app,
    author,
    db,
    method,
    path,
    body=None,
    *,
    extra_headers=None,
    lock_sql="SELECT id FROM posts FOR UPDATE",
):
    def snapshot():
        return db.execute(
            text("""
            SELECT publication_state, post_version, (SELECT count(*) FROM audit_logs),
                (SELECT count(*) FROM comments),
                (SELECT count(*) FROM answers), (SELECT count(*) FROM adoptions),
                (SELECT count(*) FROM request_receipts), (SELECT count(*) FROM publication_actions),
                (SELECT count(*) FROM adoption_requests), (SELECT count(*) FROM notification_events)
            FROM posts
        """)
        ).one()

    h = write_headers(author, "queued")
    h.update(extra_headers or {})
    h["Cookie"] = "df_session=" + author.cookies["df_session"]
    with client_for(app) as writer, ThreadPoolExecutor(1) as pool:
        with db.begin():
            db.execute(text(lock_sql))
            before = snapshot()
            job = pool.submit(writer.request, method, path, headers=h, json=body)
            deadline = monotonic() + 5
            while not db.scalar(
                text("""
                SELECT EXISTS (SELECT 1 FROM pg_locks WHERE NOT granted
                    AND pg_backend_pid() = ANY(pg_blocking_pids(pid)))
            """)
            ):
                assert monotonic() < deadline, "write did not reach the row lock"
                sleep(0.01)
            assert author.delete(SESSION, headers=headers(author)).status_code == 204
        error(job.result(timeout=5), 401, "SESSION_EXPIRED")
        assert snapshot() == before

from pathlib import Path

import jsonschema
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

from backend import community


def test_api(engine):
    contract = yaml.safe_load((Path(__file__).parents[2] / "api/openapi.yaml").read_text("utf8"))
    app = FastAPI()
    actor = 1

    def guard(db, request):
        if not actor:
            raise community.Rejected(401, "请登录")
        return actor

    app.add_exception_handler(community.Rejected, community.error_response)
    app.include_router(community.router(engine.begin, guard))
    client = TestClient(app)
    seen = set()

    def send(method, path, key, body=None, error=None):
        url = "/api/v1" + path
        response = client.request(method, url, headers={"Idempotency-Key": key}, json=body)
        if error:
            assert response.status_code == error, response.text
            return
        import re
        template = next(p for p in contract["paths"]
                        if re.fullmatch(re.sub(r"\{[^}]+\}", "[0-9]+", p), path))
        operation = contract["paths"][template][method.lower()]
        seen.add(operation["operationId"])
        schema = operation["responses"][str(response.status_code)]["content"]["application/json"]["schema"]
        jsonschema.validate(response.json(), {**schema, "components": contract["components"]})
        assert response.is_success, response.text
        return response.json()

    actor = 0
    send("POST", "/drafts/1/publication", "p", error=401)
    actor = 1
    send("POST", "/drafts/1/publication", "p")
    actor = 2
    send("POST", "/posts/1/comments", "comment", {"body":"why"})
    send("GET", "/posts/1/comments", "list")
    send("POST", "/posts/1/answers", "answer", {"body":"solution"})
    actor = 1
    send("PUT", "/questions/1/adoption", "choose", {"answerNo":1})
    send("GET", "/posts/1/answers", "list")
    assert len(seen) == 6
    print("Deferred operations:", sorted(
        op["operationId"] for path in contract["paths"].values()
        for op in path.values() if isinstance(op, dict) and "operationId" in op
        and op["operationId"] not in seen))
    with engine.begin() as db:
        db.execute(text("""INSERT INTO account_restrictions(member_id,operator_id,action,reason)
            VALUES(1,2,'mute','test')"""))
    send("POST", "/drafts/2/publication", "mute", error=403)
    send("POST", "/posts/1/comments", "mute", {"body":"hi"}, error=403)

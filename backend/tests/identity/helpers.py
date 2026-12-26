from fastapi.testclient import TestClient

ORIGIN = "https://forum.example.org"
SESSION = "/api/v1/session"
MEMBERS = "/api/v1/members"
CREDS = {"login": "alice", "password": "synthetic-example-only"}


def client_for(app, ip="192.0.2.1"):
    return TestClient(app, base_url=ORIGIN, client=(ip, 12345), headers={"Origin": ORIGIN})


def headers(browser):
    response = browser.get(SESSION)
    assert response.status_code == 200
    return {"X-CSRF-Token": response.json()["csrfToken"]}


def register(browser, credentials=CREDS):
    response = browser.post(MEMBERS, headers=headers(browser), json=credentials)
    assert response.status_code == 201
    return response.json()["memberId"]


def login(browser, credentials=CREDS):
    response = browser.post(SESSION, headers=headers(browser), json=credentials)
    assert response.status_code == 200
    return response


def error(response, status, code):
    assert response.status_code == status
    assert response.json()["code"] == code
    assert response.json()["message"]

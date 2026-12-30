"""Check the rendered API environment without printing secrets or starting services."""

import ipaddress
import json
import os
import secrets
import subprocess
from unittest.mock import patch

from fastapi import Request
from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware


def render(**overrides):
    return subprocess.run(
        ["docker", "compose", "config", "--format", "json"],
        env={**os.environ, **overrides}, capture_output=True, check=False,
    )


def main():
    env = dict(
        POSTGRES_PASSWORD=secrets.token_hex(16),
        DATABASE_URL="postgresql+psycopg://app@db/devforum",
        MIGRATION_DATABASE_URL="postgresql+psycopg://migration@db/devforum",
        CSRF_SECRET=secrets.token_hex(32),
        PUBLIC_ORIGIN="https://localhost",
    )
    for key in ("CSRF_SECRET", "POSTGRES_PASSWORD", "DATABASE_URL", "MIGRATION_DATABASE_URL"):
        assert render(**{**env, key: ""}).returncode != 0, f"missing {key} accepted"
    result = render(**env)
    result.check_returncode()
    config = json.loads(result.stdout)
    services = config["services"]
    api = services["api"]["environment"]
    assert api["CSRF_SECRET"] == env["CSRF_SECRET"]
    proxy = services["web"]["networks"]["edge"]["ipv4_address"]
    assert api["FORWARDED_ALLOW_IPS"] == proxy
    api_ip = services["api"]["networks"]["edge"]["ipv4_address"]
    subnet = ipaddress.ip_network(config["networks"]["edge"]["ipam"]["config"][0]["subnet"])
    assert api_ip != proxy
    for address in (api_ip, proxy):
        assert ipaddress.ip_address(address) in subnet
    assert not services["db"].get("ports") and not services["api"].get("ports")
    assert [str(p["published"]) for p in services["web"]["ports"]] == ["443"]
    assert "worker" not in services
    with_worker = render(**env, COMPOSE_PROFILES="harvest", HARVEST_HOSTS="feeds.example.org")
    with_worker.check_returncode()
    enabled = json.loads(with_worker.stdout)
    worker = enabled["services"]["worker"]
    assert worker["image"] == services["api"]["image"]
    assert worker["command"] == ["python", "-m", "app.harvest.worker"]
    assert not worker.get("ports") and not enabled["services"]["db"].get("ports")
    assert set(worker["networks"]) == {"data", "egress"}
    assert enabled["networks"]["data"]["internal"]
    assert worker["environment"] == {
        "DATABASE_URL": env["DATABASE_URL"], "HARVEST_HOSTS": "feeds.example.org",
    }

    with patch.dict(os.environ, api, clear=True):
        from backend.app.main import app

        @app.get("/_check/peer")
        def peer(request: Request):
            return request.client.host

        forwarded = ProxyHeadersMiddleware(app, trusted_hosts=api["FORWARDED_ALLOW_IPS"])
        with TestClient(forwarded, client=(proxy, 1234)) as client:
            assert client.get("/api/v1/session").json()["csrfToken"]
            for addr in ("192.0.2.1", "192.0.2.2"):
                assert client.get("/_check/peer", headers={"X-Forwarded-For": addr}).json() == addr
        with TestClient(forwarded, client=("192.0.2.3", 1234)) as client:
            assert client.get("/_check/peer", headers={"X-Forwarded-For": "192.0.2.4"}).json() == "192.0.2.3"
    print("Compose configuration, session and proxy checks passed")


if __name__ == "__main__":
    main()

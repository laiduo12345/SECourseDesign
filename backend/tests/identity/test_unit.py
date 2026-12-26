"""In-process checks without a running database."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Event

import pytest
from pydantic import ValidationError

from backend.app.config import Settings
from backend.app.errors import Rejected
from backend.app.identity.rate_limit import RateLimiter


@pytest.fixture
def config(monkeypatch):
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://localhost/unused")
    monkeypatch.setenv("PUBLIC_ORIGIN", "https://local.example.org")
    monkeypatch.setenv("CSRF_SECRET", "test-only-key-without-a-real-service")


def test_settings(config, monkeypatch):
    settings = Settings()
    assert (settings.session_hours, settings.rate_window_seconds) == (8, 600)
    assert (settings.registration_limit, settings.login_limit, settings.login_ip_limit) == (
        10,
        5,
        50,
    )
    assert settings.csrf_secret.get_secret_value() not in repr(settings)
    monkeypatch.setenv("SESSION_HOURS", "2")
    monkeypatch.setenv("REGISTRATION_LIMIT", "7")
    assert Settings().session_hours == 2 and Settings().registration_limit == 7


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("CSRF_SECRET", "short-secret"),
        ("PUBLIC_ORIGIN", "https://example.org/path"),
        ("PUBLIC_ORIGIN", "https://user@example.org"),
        ("PUBLIC_ORIGIN", "http://example.org"),
        ("DATABASE_URL", "sqlite:///test"),
        ("RATE_WINDOW_SECONDS", "0"),
        ("LOGIN_LIMIT", "0"),
    ],
)
def test_invalid_settings(config, monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError) as error:
        Settings()
    assert "input_value" not in str(error.value)
    if name in {"DATABASE_URL", "CSRF_SECRET"}:
        assert value not in str(error.value)


def test_login_slots_released_on_success_and_error(config):
    limiter = RateLimiter(Settings(login_limit=1), clock=lambda: 1000)
    ready = Event()
    done = Event()

    def first():
        with limiter.login("ip", "alice"):
            ready.set()
            assert done.wait(5)

    def second():
        with limiter.login("ip", "alice"):
            raise RuntimeError("database unavailable")

    with ThreadPoolExecutor(2) as pool:
        one = pool.submit(first)
        assert ready.wait(5)
        two = pool.submit(second)
        done.set()
        one.result(timeout=5)
        with pytest.raises(RuntimeError, match="database unavailable"):
            two.result(timeout=5)
    with limiter.login("ip", "alice"):
        pass


def test_registration_cutoff(config):
    now = 1000
    limiter = RateLimiter(Settings(registration_limit=1, rate_window_seconds=2), clock=lambda: now)
    limiter.register("ip")
    now += 1
    with pytest.raises(Rejected) as limit:
        limiter.register("ip")
    assert limit.value.error.retryAt == datetime.fromtimestamp(1002, UTC)
    now += 1
    limiter.register("ip")

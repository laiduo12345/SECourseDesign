"""Exercise the deployed policy, including the address boundary shared by seed rows."""

from runpy import run_module

import pytest
from sqlalchemy import text

from backend.app.errors import Rejected
from backend.app.intake.resources import MAX_NORMALIZED_URL_BYTES
from backend.tests.identity.helpers import ORIGIN, client_for, error

from .helpers import ITEM, SIMILAR, VARIANT, counts, recommend, seed, submit


@pytest.mark.parametrize(
    "title, expected", [("ABCDEF", "pending"), ("ABCDEFG", "published")]
)
def test_application_entry_point(
    database_url, monkeypatch, author, db, title, expected
):
    # Boot the real entry point with the same test session, without setting app.state.
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("PUBLIC_ORIGIN", ORIGIN)
    monkeypatch.setenv(
        "CSRF_SECRET", author.app.state.settings.csrf_secret.get_secret_value()
    )
    app = run_module("backend.app.main")["app"]
    with client_for(app) as browser:
        browser.cookies.update(author.cookies)
        variant = dict(ITEM, originalUrl=VARIANT)
        first = recommend(browser, variant)
        assert first["outcome"] == "published"
        assert recommend(browser, variant) == first
        linked = recommend(browser, ITEM, "equivalent")
        assert linked["outcome"] == "linked" and linked["postId"] == first["postId"]
        result = recommend(browser, dict(SIMILAR, title=title), "compare")
        assert result["outcome"] == expected
        if expected == "pending":
            assert "4/5" in db.scalar(text("SELECT review_reason FROM candidates"))
        assert db.scalar(text("SELECT count(*) FROM intake_records")) == 3


@pytest.mark.parametrize(
    "url",
    [
        "https:///example.org/Article",
        "https://example.org/" + "文" * 861,
        "https://example.org/article?state=" + "a" * 3500,
    ],
)
def test_bad_address_rejected_before_lookup(
    author, policy, db, batch, monkeypatch, url
):
    def unexpected_lookup(*args):
        pytest.fail("invalid URL reached the address table")

    monkeypatch.setattr(policy, "lookup", unexpected_lookup)
    item = dict(ITEM, originalUrl=url)
    error(submit(author, item), 422, "INVALID_INPUT")
    with pytest.raises(Rejected) as exc, db.begin():
        seed(db, policy, batch, item=item)
    assert exc.value.status == 422 and exc.value.error.code == "INVALID_INPUT"
    assert counts(db) == (0,) * 8


def test_url_limit_applies_to_normalized_bytes(author, db, policy):
    prefix = "https://example.org/文?id="
    canonical = prefix + "x" * (MAX_NORMALIZED_URL_BYTES - len(prefix.encode("utf-8")))
    raw = canonical + "&utm_source=" + "y" * 3000 + "#section"
    error(submit(author, dict(ITEM, originalUrl=canonical + "z")), 422, "INVALID_INPUT")
    assert recommend(author, dict(ITEM, originalUrl=raw))["outcome"] == "published"
    assert db.scalar(text("SELECT normalized_url FROM resource_addresses")) == canonical
    assert db.scalar(text("SELECT original_url FROM intake_records")) == raw

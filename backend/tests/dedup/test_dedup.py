"""I1-12 / #73: URL normalization, alias lookup and similarity decisions."""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine, text

from backend.app.dedup import (
    Match,
    Similarity,
    UrlDedupPolicy,
    compare_articles,
    lookup_address,
    match_resources,
    normalize_url,
)
from backend.samples.i1 import (
    EXTERNAL_ALIAS_URL,
    EXTERNAL_PRIMARY_URL,
    PUBLIC_EXTERNAL_TITLE,
    run_seed,
)


def test_normalization_examples_idempotence_and_distinctions():
    raw = "https://EXAMPLE.org/A?id=7&utm_source=feed#p"
    assert normalize_url(raw) == "https://example.org/A?id=7"
    canonical = normalize_url(raw)
    assert normalize_url(canonical) == canonical

    # Path case and business query values stay distinguishable.
    assert normalize_url("https://example.org/A?id=7") != normalize_url(
        "https://example.org/a?id=7"
    )
    assert normalize_url("https://example.org/A?id=7") != normalize_url(
        "https://example.org/A?id=8"
    )
    # Non-tracking query order/encoding and host ports are preserved.
    assert (
        normalize_url("https://EXAMPLE.org:8443/A?b=2&utm_source=x&a=1")
        == "https://example.org:8443/A?b=2&a=1"
    )
    assert normalize_url("https://example.org/utm_source/x") == (
        "https://example.org/utm_source/x"
    )
    assert normalize_url("HTTPS://EXAMPLE.ORG/A#section") == "https://example.org/A"
    assert normalize_url("https://example.org/A?utm_medium=x&utm_source=y") == (
        "https://example.org/A"
    )
    assert normalize_url("https://example.org/A?UTM_CAMPAIGN=x&id=7") == (
        "https://example.org/A?id=7"
    )


@pytest.mark.parametrize(
    "raw",
    [
        "ftp://EXAMPLE.org/A",
        "https:///example.org/Article",
        "https://:443/A",
        "https://example.org:abc/A",
        "https://example.org:/A",
        "https://example.org:0/A",
        "https://[::1]:65536/A",
        "https://example.org/a b",
        "https://example.org/a\nb",
        "https://example.org\\A",
    ],
)
def test_reject_invalid_http_address(raw):
    with pytest.raises(ValueError):
        normalize_url(raw)


def test_ipv6_address_preserves_port_and_encoded_query():
    raw = "HTTPS://[2001:DB8::1]:65535/A?x=Ab%2FC&utm_source=r#f"
    assert normalize_url(raw) == "https://[2001:db8::1]:65535/A?x=Ab%2FC"


def test_similarity_acceptance_examples_and_short_text_rules():
    threshold = compare_articles("ABCDE", None, "ABCDEF", None)
    assert threshold == Similarity(4, 5)
    assert threshold.is_match is True

    below = compare_articles("ABCDE", None, "ABCDEFG", None)
    assert below == Similarity(4, 6)
    assert below.is_match is False

    assert compare_articles("", None, "", None) == Similarity(0, 0)
    assert compare_articles("A", None, "A", None) == Similarity(1, 1)
    assert compare_articles("A", None, "B", None).is_match is False
    assert compare_articles("A", None, "AB", None).is_match is False

    # Duplicate bigrams count once; case and punctuation/whitespace are ignored.
    assert compare_articles("AAAA", None, "AAAA", None) == Similarity(1, 1)
    assert compare_articles("A-B C", None, "abc", None) == Similarity(2, 2)
    assert compare_articles("ABC", None, "abc", None).is_match is True
    # Changing a recommendation reason is not an input to this comparison.
    assert compare_articles("ABC", None, "ABC", None).is_match is True


def test_summary_participation_requires_both_sides():
    # With only one summary, only the two titles are compared.
    assert compare_articles("ABC", "ZZZ", "ABC", None) == Similarity(2, 2)
    # With both summaries, title+summary participate and can change the result.
    assert compare_articles("ABC", "DEF", "ABC", "XYZ").is_match is False
    assert compare_articles("ABCDE", "K", "ABCDEF", "K") == Similarity(4, 7)
    # Empty summaries count as absent.
    assert compare_articles("ABCDE", "", "ABCDEF", "  ") == Similarity(4, 5)


def test_lookup_main_and_alias_returns_the_address_row(database_url):
    manifest = run_seed(database_url, password="test-only-synthetic-password")
    engine = create_engine(database_url)
    try:
        with engine.connect() as db:
            primary = lookup_address(db, EXTERNAL_PRIMARY_URL)
            alias = lookup_address(db, EXTERNAL_ALIAS_URL)
            assert primary is not None
            assert alias is not None and alias != primary
            resource_ids = (
                db.execute(
                    text(
                        "SELECT DISTINCT resource_id FROM resource_addresses "
                        "WHERE id IN (:primary, :alias)"
                    ),
                    {"primary": primary, "alias": alias},
                )
                .scalars()
                .all()
            )
            assert resource_ids == [manifest["resource_id"]]
            assert lookup_address(db, "https://example.org/seed/unknown") is None

            policy = UrlDedupPolicy()
            assert policy.lookup(db, EXTERNAL_ALIAS_URL) == alias
            assert policy.normalize(EXTERNAL_PRIMARY_URL) == EXTERNAL_PRIMARY_URL

            matches = policy.matches(db, PUBLIC_EXTERNAL_TITLE, None)
            assert [m.resource_id for m in matches] == [manifest["resource_id"]]
            assert matches[0].intersection == matches[0].union > 0
            assert policy.matches(db, "与样本完全无关的标题", None) == []
    finally:
        engine.dispose()


def test_matches_uses_latest_version_and_exact_bigram_evidence(database_url):
    engine = create_engine(database_url)
    try:
        with engine.begin() as db:
            resource_id = db.execute(
                text("INSERT INTO resources DEFAULT VALUES RETURNING id")
            ).scalar_one()
            db.execute(
                text(
                    """
                    INSERT INTO resource_versions
                        (resource_id, revision, fingerprint, title, summary)
                    VALUES (:rid, 1, 'dedup-test-v1', 'ABCDE', NULL)
                    """
                ),
                {"rid": resource_id},
            )
        with engine.connect() as db:
            matches = match_resources(db, "ABCDEF", None)
            assert matches == [Match(resource_id, 4, 5, revision=1)]
            assert match_resources(db, "ABCDEFG", None) == []

        # A newer source version is the current comparison target.
        with engine.begin() as db:
            db.execute(
                text(
                    """
                    INSERT INTO resource_versions
                        (resource_id, revision, fingerprint, title, summary)
                    VALUES (:rid, 2, 'dedup-test-v2', 'unrelated newer title', NULL)
                    """
                ),
                {"rid": resource_id},
            )
        with engine.connect() as db:
            assert match_resources(db, "ABCDEF", None) == []
    finally:
        engine.dispose()

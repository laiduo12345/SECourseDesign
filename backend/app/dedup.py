"""Offline URL normalization, content similarity and the I1 dedup adapter.

The module is deliberately independent of HTTP: #78's intake transaction calls
``normalize`` before opening an address row, ``lookup`` for main/alias matches
and ``matches`` while holding its transaction-level dedup lock.  No function
opens another connection, performs network I/O or commits.

Rules (SRS §3.4 and issue #73):

* Only scheme and hostname are lower-cased.  Path case and business query
  parameters are preserved; the fragment and every ``utm_*`` query parameter
  are removed.  Query order and existing percent-encoding are left untouched.
* Two articles with non-empty summaries compare title+summary; otherwise only
  titles are compared.  Text is lower-cased, whitespace/punctuation removed,
  and the set of adjacent character bigrams is used for intersection/union.
  A text shorter than two characters only matches an identical non-empty text
  (represented as 1/1); everything else short scores zero.
* A pair needs at least 0.80 (4/5) to require human review.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass
from fractions import Fraction
from urllib.parse import unquote_plus, urlsplit, urlunsplit

from sqlalchemy import Connection, text

MATCH_THRESHOLD = Fraction(4, 5)


def _lower_host(netloc: str) -> str:
    """Lowercase only the hostname portion of a netloc."""
    userinfo, separator, hostport = netloc.rpartition("@")
    prefix = userinfo + separator if separator else ""
    if hostport.startswith("["):
        closing = hostport.find("]")
        host = hostport[: closing + 1].lower()
        rest = hostport[closing + 1 :]
    else:
        host, colon, port = hostport.partition(":")
        host = host.lower()
        rest = colon + port
    return prefix + host + rest


def normalize_url(raw_url: str) -> str:
    """Return the offline canonical URL; the input is never modified."""
    if not isinstance(raw_url, str):
        raise TypeError("raw_url must be a string")
    # urlsplit silently strips some controls. Validate the original spelling first.
    if "\\" in raw_url or any(
        c.isspace() or ord(c) < 32 or ord(c) == 127 for c in raw_url
    ):
        raise ValueError("invalid character in URL")
    parts = urlsplit(raw_url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError("expected an absolute HTTP(S) URL with a host")
    # Reading .port also checks for non-numeric and out-of-range values.
    if parts.port == 0 or parts.netloc.endswith(":"):
        raise ValueError("expected a port between 1 and 65535")

    kept_query = []
    for segment in parts.query.split("&") if parts.query else []:
        if not segment:
            continue
        raw_key = segment.split("=", 1)[0]
        if unquote_plus(raw_key).lower().startswith("utm_"):
            continue
        kept_query.append(segment)

    return urlunsplit(
        (
            parts.scheme.lower(),
            _lower_host(parts.netloc),
            parts.path,
            "&".join(kept_query),
            "",
        )
    )


def _clean(value: str) -> str:
    """Lower-case, then remove whitespace and Unicode punctuation."""
    return "".join(
        character
        for character in value.lower()
        if not character.isspace()
        and not unicodedata.category(character).startswith("P")
    )


def _bigrams(cleaned: str) -> set[str]:
    if len(cleaned) < 2:
        return set()
    return {cleaned[index : index + 2] for index in range(len(cleaned) - 1)}


@dataclass(frozen=True)
class Similarity:
    """Exact bigram evidence; compare with integers, never rounded floats."""

    intersection: int
    union: int

    @property
    def ratio(self) -> Fraction:
        return Fraction(self.intersection, self.union) if self.union else Fraction(0)

    @property
    def is_match(self) -> bool:
        # intersection > 0 also guards the empty/short-string union == 0 case.
        return self.intersection > 0 and self.intersection * 5 >= self.union * 4


@dataclass(frozen=True)
class Match:
    """One resource at or above the review threshold."""

    resource_id: int
    intersection: int
    union: int
    revision: int | None = None

    @property
    def similarity(self) -> Fraction:
        return Fraction(self.intersection, self.union) if self.union else Fraction(0)


def compare_articles(
    left_title: str,
    left_summary: str | None,
    right_title: str,
    right_summary: str | None,
) -> Similarity:
    """Compare two article snapshots using the SRS §3.4 dedup rule.

    Summaries participate only when both sides have a non-empty one.  Incoming
    recommendation reasons are not parameters and therefore cannot influence
    the result.
    """
    left_has_summary = bool(left_summary and left_summary.strip())
    right_has_summary = bool(right_summary and right_summary.strip())
    if left_has_summary and right_has_summary:
        left_text = (left_title or "") + (left_summary or "")
        right_text = (right_title or "") + (right_summary or "")
    else:
        left_text = left_title or ""
        right_text = right_title or ""

    left_clean = _clean(left_text)
    right_clean = _clean(right_text)
    left_bigrams = _bigrams(left_clean)
    right_bigrams = _bigrams(right_clean)

    if len(left_clean) < 2 or len(right_clean) < 2:
        if left_clean and left_clean == right_clean:
            return Similarity(1, 1)
        return Similarity(0, len(left_bigrams | right_bigrams))

    return Similarity(
        len(left_bigrams & right_bigrams),
        len(left_bigrams | right_bigrams),
    )


def lookup_address(db: Connection, normalized_url: str) -> int | None:
    """Return ``resource_addresses.id`` for a main URL or confirmed alias."""
    return db.scalar(
        text("SELECT id FROM resource_addresses WHERE normalized_url = :url"),
        {"url": normalized_url},
    )


def match_resources(db: Connection, title: str, summary: str | None) -> list[Match]:
    """Compare against the latest version and the one readers can still see.

    The caller owns the transaction (the #78 intake service holds its
    transaction-level comparison lock around this call).  Query failures are
    deliberately propagated: an unavailable comparison is never treated as
    "no match".
    """
    rows = db.execute(
        text(
            """
            WITH targets AS (
                SELECT resource_id, max(revision) AS revision
                FROM resource_versions GROUP BY resource_id
                UNION
                SELECT resource_id, public_revision FROM posts
                WHERE resource_id IS NOT NULL AND publication_state = 'public'
            )
            SELECT resource_id, revision, title, summary
            FROM targets JOIN resource_versions USING (resource_id, revision)
            ORDER BY resource_id, revision
            """
        )
    ).all()

    matches: dict[int, Match] = {}
    for resource_id, revision, existing_title, existing_summary in rows:
        similarity = compare_articles(title, summary, existing_title, existing_summary)
        # The pinned revision comes first. Keep it on a tie, and never
        # associate a title from one version with a score from another.
        prior = matches.get(resource_id)
        if similarity.is_match and (prior is None or similarity.ratio > prior.similarity):
            matches[resource_id] = Match(
                resource_id=resource_id,
                intersection=similarity.intersection,
                union=similarity.union,
                revision=revision,
            )
    return list(matches.values())


class UrlDedupPolicy:
    """Adapter matching the ``DedupPolicy`` protocol expected by intake #78."""

    def normalize(self, raw_url: str) -> str:
        return normalize_url(raw_url)

    def lookup(self, db: Connection, normalized_url: str) -> int | None:
        return lookup_address(db, normalized_url)

    def matches(self, db: Connection, title: str, summary: str | None) -> list[Match]:
        return match_resources(db, title, summary)


# Convenient name for a future factory injection.
DedupPolicy = UrlDedupPolicy

__all__ = [
    "MATCH_THRESHOLD",
    "DedupPolicy",
    "Match",
    "Similarity",
    "UrlDedupPolicy",
    "compare_articles",
    "lookup_address",
    "match_resources",
    "normalize_url",
]

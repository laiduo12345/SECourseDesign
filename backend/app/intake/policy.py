"""Boundary to #73. No permissive fallback when the real policy is absent."""

from typing import Protocol

from sqlalchemy import Connection

from ..dedup import Match


class DedupPolicy(Protocol):
    def normalize(self, raw_url: str) -> str:
        """Return the canonical URL offline or raise ValueError for invalid input."""
        ...

    def lookup(self, db: Connection, normalized_url: str) -> int | None:
        """Return resource_addresses.id for a known address, including aliases."""
        ...

    def matches(self, db: Connection, title: str, summary: str | None) -> list[Match]:
        """Return one match per resource, pinning the revision that gave its score."""
        ...

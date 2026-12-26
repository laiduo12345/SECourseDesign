"""Boundary to #73. No permissive fallback when the real policy is absent."""

from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import Connection


@dataclass(frozen=True)
class Match:
    resource_id: int
    intersection: int
    union: int


class DedupPolicy(Protocol):
    def normalize(self, raw_url: str) -> str:
        """Return the canonical URL, without network I/O."""
        ...

    def lookup(self, db: Connection, normalized_url: str) -> int | None:
        """Return resource_addresses.id for a known address, including aliases."""
        ...

    def matches(self, db: Connection, title: str, summary: str | None) -> list[Match]:
        """Return matches requiring review, one per resource, on this transaction."""
        ...

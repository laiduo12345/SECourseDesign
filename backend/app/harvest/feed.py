"""Offline RSS/Atom parsing for I2-L01 (#131).

The parser accepts XML bytes and the source's protocol only. It never fetches a
URL, reads a database, uses a default clock, or substitutes the subscription's
own address for a missing article link. Fields that are absent or unusable are
left out of the returned mapping: callers can distinguish "unknown" from an
invented author/date, and the intake path can still retain an entry without an
``originalUrl`` for later completion.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from xml.etree import ElementTree as ET

from ..dedup import normalize_url

MAX_ENTRIES = 1000
ATOM = "{http://www.w3.org/2005/Atom}"
RSS1 = "{http://purl.org/rss/1.0/}"
RDF = "{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
DC = "{http://purl.org/dc/elements/1.1/}"
CONTENT = "{http://purl.org/rss/1.0/modules/content/}"


class InvalidFeed(ValueError):
    """The XML document or its subscription envelope cannot be parsed."""


class _Tree(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        # DTDs are not needed for RSS/Atom metadata and are a common entity
        # expansion/XXE vector. Reject them at the XML boundary.
        raise InvalidFeed("DOCTYPE is not allowed in feeds")


def _text(node: ET.Element | None) -> str | None:
    if node is None:
        return None
    # itertext also handles Atom xhtml content and namespaced RSS extensions.
    value = "".join(node.itertext()).strip()
    return value or None


def _child_text(node: ET.Element, *names: str) -> str | None:
    for name in names:
        value = _text(node.find(name))
        if value:
            return value
    return None


def _date(value: str | None, protocol: str) -> str | None:
    """Return a UTC ISO timestamp only for a value that really has a zone.

    A missing or malformed optional date is unknown, not an error and not a
    fabricated "now". Naive date strings are deliberately left unknown.
    """
    if not value:
        return None
    value = value.strip()
    parsers = [datetime.fromisoformat] + ([parsedate_to_datetime] if protocol == "rss" else [])
    for parser in parsers:
        try:
            instant = parser(value)
        except (TypeError, ValueError, OverflowError):
            continue
        if instant.tzinfo is None:
            continue
        try:
            # astimezone normalises both offsets and the legacy +0000 form.
            return instant.astimezone(timezone.utc).isoformat()
        except (ValueError, OverflowError):
            continue
    return None


def _article_url(value: str | None) -> str | None:
    """Check using the intake policy, retaining the publisher's spelling."""
    if not value:
        return None
    try:
        normalize_url(value)
    except ValueError:
        return None
    return value


def _atom_link(entry: ET.Element, ns: str) -> str | None:
    for link in entry.findall(ns + "link"):
        if link.get("rel", "alternate") == "alternate":
            url = _article_url(link.get("href", "").strip())
            if url:
                return url
    return None


def _atom_author(node: ET.Element, ns: str) -> str | None:
    for author in node.findall(ns + "author"):
        name = _child_text(author, ns + "name")
        if name:
            return name
    return None


def _fallback_identity(fields: dict[str, str]) -> str:
    # A stable, unambiguous fallback for feeds that omit both guid/id and link.
    return json.dumps(
        [
            fields.get("title"),
            fields.get("authorName"),
            fields.get("publishedAt"),
            fields.get("summary"),
        ],
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _atom_fields(
    entry: ET.Element, feed: ET.Element, ns: str
) -> tuple[str | None, dict[str, str | None]]:
    title = _child_text(entry, ns + "title")
    if not title:
        raise InvalidFeed("an Atom entry has no title")
    link = _atom_link(entry, ns)
    return _child_text(entry, ns + "id") or link, {
        "title": title,
        "originalUrl": link,
        "authorName": _atom_author(entry, ns) or _atom_author(feed, ns),
        "publishedAt": _date(_child_text(entry, ns + "published", ns + "updated"), "atom"),
        "summary": _child_text(entry, ns + "summary", ns + "content"),
    }


def _rss_fields(item: ET.Element, ns: str) -> tuple[str | None, dict[str, str | None]]:
    title = _child_text(item, ns + "title")
    if not title:
        raise InvalidFeed("an RSS item has no title")
    link = _article_url(_child_text(item, ns + "link"))
    if ns == RSS1:
        about = item.get(RDF + "about", "").strip()
        link = link or _article_url(about)
        identity = link or about
    else:
        guid = item.find("guid")
        identity = _text(guid)
        # An opaque GUID still identifies the item even when it is not a URL.
        if guid is not None and guid.get("isPermaLink", "true").lower() == "true":
            link = link or _article_url(identity)
    return identity or link, {
        "title": title,
        "originalUrl": link,
        "authorName": _child_text(item, ns + "author", DC + "creator", ns + "managingEditor"),
        "publishedAt": _date(_child_text(
            item, ns + "pubDate", DC + "date", ns + "date", ns + "published", ns + "updated"
        ), "rss"),
        "summary": _child_text(item, ns + "description", CONTENT + "encoded"),
    }


def parse_feed(data: bytes, protocol: str) -> dict[str, dict]:
    """Parse RSS 2.0/RSS 1.0-RDF/Atom 1.0 bytes into a stable key -> metadata map.

    Entry keys are SHA-256 of the feed's id/guid (or the link/field fallback).
    Missing optional fields are omitted from each metadata dict. A missing
    article link is therefore represented by an absent ``originalUrl`` while
    the entry remains in the result for the pending-review path. Document-level
    damage raises :class:`InvalidFeed`; one bad input never affects a later call.
    """
    if not isinstance(data, (bytes, bytearray, memoryview)):
        raise InvalidFeed("feed input must be XML bytes")
    if protocol not in ("rss", "atom"):
        raise InvalidFeed("protocol must be rss or atom")
    try:
        root = ET.fromstring(bytes(data), parser=ET.XMLParser(target=_Tree()))
    except InvalidFeed:
        raise
    except (ET.ParseError, LookupError, ValueError) as exc:
        raise InvalidFeed("malformed XML feed") from exc

    # Match the vocabulary of the envelope. An extension such as media:title
    # must never shadow an article's title, regardless of element order.
    if protocol == "atom":
        if root.tag not in (ATOM + "feed", "feed"):
            raise InvalidFeed("not an Atom feed")
        ns = ATOM if root.tag == ATOM + "feed" else ""
        nodes = root.findall(ns + "entry")
    elif root.tag == "rss":
        ns = ""
        channel = root.find("channel")
        if channel is None:
            raise InvalidFeed("RSS feed has no channel")
        nodes = channel.findall("item")
    elif root.tag == RDF + "RDF":
        ns = RSS1
        if root.find(RSS1 + "channel") is None:
            raise InvalidFeed("RSS feed has no channel")
        nodes = root.findall(RSS1 + "item")
    else:
        raise InvalidFeed("not an RSS feed")

    if len(nodes) > MAX_ENTRIES:
        raise InvalidFeed("feed has too many entries")

    entries: dict[str, dict] = {}
    for node in nodes:
        identity, values = (
            _atom_fields(node, root, ns) if protocol == "atom" else _rss_fields(node, ns)
        )
        fields = {name: value for name, value in values.items() if value}
        identity = identity or _fallback_identity(fields)
        key = sha256(identity.encode("utf-8")).hexdigest()
        prior = entries.get(key)
        if prior is not None and prior != fields:
            raise InvalidFeed("duplicate entry identity with differing fields")
        entries.setdefault(key, fields)
    return entries

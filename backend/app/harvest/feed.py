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

MAX_ENTRIES = 1000


class InvalidFeed(ValueError):
    """The XML document or its subscription envelope cannot be parsed."""


class _Tree(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        # DTDs are not needed for RSS/Atom metadata and are a common entity
        # expansion/XXE vector. Reject them at the XML boundary.
        raise InvalidFeed("DOCTYPE is not allowed in feeds")


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _child(node: ET.Element, *names: str) -> ET.Element | None:
    wanted = set(names)
    return next((child for child in node if _local(child.tag) in wanted), None)


def _children(node: ET.Element, name: str) -> list[ET.Element]:
    return [child for child in node if _local(child.tag) == name]


def _text(node: ET.Element | None) -> str | None:
    if node is None:
        return None
    # itertext also handles Atom xhtml content and namespaced RSS extensions.
    value = "".join(node.itertext()).strip()
    return value or None


def _child_text(node: ET.Element, *names: str) -> str | None:
    for name in names:
        value = _text(_child(node, name))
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
    if protocol == "rss":
        parsers.append(datetime.fromisoformat)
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


def _atom_link(entry: ET.Element) -> str | None:
    links = [child for child in _children(entry, "link") if child.get("href")]
    alternate = next(
        (link for link in links if (link.get("rel") or "alternate") == "alternate"),
        None,
    )
    if alternate is None:
        return None
    return (alternate.get("href") or "").strip() or None


def _atom_author(node: ET.Element) -> str | None:
    for author in _children(node, "author"):
        name = _child_text(author, "name")
        if name:
            return name
    return None


def _rss_link(item: ET.Element, protocol: str) -> str | None:
    link = _child_text(item, "link")
    if link:
        return link
    guid = _child(item, "guid")
    if guid is not None and (guid.get("isPermaLink") or "true").lower() == "true":
        # RSS 2.0 defines a true-permalink guid as the article URL. A false
        # guid is only an opaque identity and must never become a link.
        return _text(guid)
    if protocol == "rss" and _local(item.tag) == "item":
        about = next(
            (value for key, value in item.attrib.items() if _local(key) == "about"),
            None,
        )
        if about and about.strip():
            return about.strip()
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


def _atom_fields(entry: ET.Element, feed: ET.Element) -> dict[str, str | None]:
    title = _child_text(entry, "title")
    if not title:
        raise InvalidFeed("an Atom entry has no title")
    author = _atom_author(entry) or _atom_author(feed)
    published = _child_text(entry, "published") or _child_text(entry, "updated")
    link = _atom_link(entry)
    summary = _child_text(entry, "summary") or _child_text(entry, "content")
    identity = _child_text(entry, "id") or link
    return {
        "fields": {
            "title": title,
            "originalUrl": link,
            "authorName": author,
            "publishedAt": _date(published, "atom"),
            "summary": summary,
        },
        "identity": identity,
    }


def _rss_fields(item: ET.Element) -> dict[str, str | None]:
    title = _child_text(item, "title")
    if not title:
        raise InvalidFeed("an RSS item has no title")
    author = _child_text(item, "author", "creator", "managingEditor")
    published = _child_text(item, "pubDate", "date", "published", "updated")
    link = _rss_link(item, "rss")
    summary = _child_text(item, "description", "encoded")
    identity = _child_text(item, "guid") or link
    if not identity:
        about = next(
            (value for key, value in item.attrib.items() if _local(key) == "about"),
            None,
        )
        identity = about.strip() if about and about.strip() else None
    return {
        "fields": {
            "title": title,
            "originalUrl": link,
            "authorName": author,
            "publishedAt": _date(published, "rss"),
            "summary": summary,
        },
        "identity": identity,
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

    root_name = _local(root.tag)
    if protocol == "atom":
        if root_name != "feed":
            raise InvalidFeed("not an Atom feed")
        feed = root
        nodes = _children(root, "entry")
    elif root_name == "rss":
        feed = _child(root, "channel")
        if feed is None:
            raise InvalidFeed("RSS feed has no channel")
        nodes = _children(feed, "item")
    elif root_name == "RDF":
        # RSS 1.0 feeds normally put items beside the channel under rdf:RDF.
        feed = _child(root, "channel")
        if feed is None:
            raise InvalidFeed("RSS feed has no channel")
        nodes = _children(root, "item")
    else:
        raise InvalidFeed("not an RSS feed")

    if len(nodes) > MAX_ENTRIES:
        raise InvalidFeed("feed has too many entries")

    entries: dict[str, dict] = {}
    for node in nodes:
        parsed = _atom_fields(node, feed) if protocol == "atom" else _rss_fields(node)
        values = parsed["fields"]
        fields = {name: value for name, value in values.items() if value}
        identity = parsed["identity"] or _fallback_identity(fields)
        key = sha256(identity.encode("utf-8")).hexdigest()
        prior = entries.get(key)
        if prior is not None and prior != fields:
            raise InvalidFeed("duplicate entry identity with differing fields")
        entries.setdefault(key, fields)
    return entries

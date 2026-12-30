"""Small offline adapter for the K01 RSS/Atom inputs until L01 is integrated."""

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
from xml.etree import ElementTree as ET


class InvalidFeed(ValueError):
    pass


class _Tree(ET.TreeBuilder):
    def doctype(self, name, pubid, system):
        raise InvalidFeed()


def _date(value: str | None, atom: bool) -> str | None:
    if not value:
        return None
    try:
        time = datetime.fromisoformat(value) if atom else parsedate_to_datetime(value)
        return time.astimezone(timezone.utc).isoformat() if time.tzinfo else None
    except (ValueError, TypeError, OverflowError):
        return None


def parse_feed(data: bytes, protocol: str) -> dict[str, dict]:
    """Map stable opaque input keys to metadata. Never read links or article bodies."""
    try:
        root = ET.fromstring(data, parser=ET.XMLParser(target=_Tree()))
    except (ET.ParseError, LookupError, ValueError) as exc:
        raise InvalidFeed() from exc
    atom = protocol == "atom"
    ns = "{http://www.w3.org/2005/Atom}" if atom else ""
    if atom and root.tag == ns + "feed":
        nodes = root.findall(ns + "entry")
    elif protocol == "rss" and root.tag == "rss" and root.find("channel") is not None:
        nodes = root.findall("channel/item")
    else:
        raise InvalidFeed()
    if len(nodes) > 1000:
        raise InvalidFeed()
    entries = {}
    for item in nodes:
        def value(field):
            return (item.findtext(ns + field) or "").strip() or None

        if atom:
            link = next((
                node.get("href") for node in item.findall(ns + "link")
                if node.get("rel", "alternate") == "alternate"
            ), None)
            author = value("author/" + ns + "name") or root.findtext(ns + "author/" + ns + "name")
            when = value("published") or value("updated")
        else:
            link, author, when = value("link"), value("author"), value("pubDate")
        title = value("title")
        if not title:
            raise InvalidFeed()
        entry = {
            "title": title,
            "originalUrl": link,
            "authorName": author,
            "publishedAt": _date(when, atom),
            "summary": value("summary" if atom else "description"),
        }
        identity = value("id" if atom else "guid") or link or repr((title, author, when))
        key = sha256(identity.encode()).hexdigest()
        fields = {name: v for name, v in entry.items() if v}
        if entries.setdefault(key, fields) != fields:
            raise InvalidFeed()
    return entries

"""I2-L01 #131: offline RSS/Atom parser, unknown fields and damaged documents."""

import json
from hashlib import sha256
from pathlib import Path

import pytest

from backend.app.harvest.feed import InvalidFeed, parse_feed

FIXTURES = Path(__file__).resolve().parents[2] / "samples/fixtures/i2/feed_parser"


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


@pytest.mark.parametrize("name", ["rss", "atom"])
def test_expected_output_and_repeated_parse_are_stable(name):
    data = fixture(name + ".xml")
    expected = json.loads((FIXTURES / ("expected-" + name + ".json")).read_text(encoding="utf-8"))
    first = parse_feed(data, name)
    assert first == expected
    assert first == parse_feed(data, name)
    assert len(first) == (3 if name == "rss" else 2)


def test_missing_fields_are_unknown_and_link_is_not_replaced_by_feed_url():
    rss = parse_feed(fixture("rss.xml"), "rss")
    missing_link = next(v for v in rss.values() if v["title"] == "缺失原文链接的条目")
    assert "originalUrl" not in missing_link
    assert "authorName" not in missing_link and "publishedAt" not in missing_link
    assert "https://feeds.example.invalid" not in json.dumps(rss, ensure_ascii=False)

    extended = next(v for v in rss.values() if v["title"] == "带扩展内容的条目")
    assert extended["originalUrl"].endswith("/extended")
    assert extended["summary"] == "扩展摘要，无署名与发布时间。"
    assert "authorName" not in extended and "publishedAt" not in extended

    atom = parse_feed(fixture("atom.xml"), "atom")
    missing_atom_link = next(v for v in atom.values() if v["title"] == "Atom 缺链接条目")
    assert "originalUrl" not in missing_atom_link
    assert missing_atom_link["authorName"] == "独立作者"
    assert missing_atom_link["summary"] == "等待补全原文链接。"
    normal_atom = next(v for v in atom.values() if v["title"] == "Atom 正常条目")
    assert normal_atom["authorName"] == "Atom 编辑部"
    assert normal_atom["publishedAt"] == "2026-12-29T01:30:00+00:00"


def test_atom_self_link_and_rss_false_guid_never_become_article_links():
    atom = b'''<feed xmlns="http://www.w3.org/2005/Atom">
      <id>urn:feed</id><title>F</title>
      <link rel="self" href="https://feeds.example.invalid/self"/>
      <entry><id>urn:a</id><title>A</title><link rel="self" href="https://feeds.example.invalid/self"/></entry>
    </feed>'''
    entry = next(iter(parse_feed(atom, "atom").values()))
    assert "originalUrl" not in entry

    rss = b'''<rss version="2.0"><channel><title>F</title>
      <item><guid isPermaLink="false">opaque</guid><title>A</title></item>
      <item><guid isPermaLink="true">https://articles.example.invalid/perma</guid><title>B</title></item>
    </channel></rss>'''
    parsed = parse_feed(rss, "rss")
    a = next(v for v in parsed.values() if v["title"] == "A")
    b = next(v for v in parsed.values() if v["title"] == "B")
    assert "originalUrl" not in a
    assert b["originalUrl"] == "https://articles.example.invalid/perma"


def test_naive_or_invalid_dates_are_unknown_not_fabricated():
    data = b'''<rss version="2.0"><channel><title>F</title>
      <item><guid>one</guid><title>A</title><pubDate>not a date</pubDate></item>
      <item><guid>two</guid><title>B</title><pubDate> Tue, 29 Dec 2026 08:00:00 +0800 </pubDate></item>
    </channel></rss>'''
    parsed = parse_feed(data, "rss")
    one = next(v for v in parsed.values() if v["title"] == "A")
    two = next(v for v in parsed.values() if v["title"] == "B")
    assert "publishedAt" not in one
    assert two["publishedAt"] == "2026-12-29T00:00:00+00:00"


@pytest.mark.parametrize(
    "name, protocol",
    [("malformed.xml", "rss"), ("doctype.xml", "rss"), ("duplicate-guid.xml", "rss")],
)
def test_damaged_documents_fail_identifiably_and_do_not_affect_next_input(name, protocol):
    with pytest.raises(InvalidFeed):
        parse_feed(fixture(name), protocol)
    # A damaged preceding call leaves no parser state behind.
    assert parse_feed(fixture("rss.xml"), "rss")["5b12b44425da870a20ac9da25998542bf128f5f2413c300bed01312a8ae6b35d"][
        "title"
    ] == "可复现的缓存实践"


def test_duplicate_identical_entries_merge_but_conflicting_identity_is_invalid():
    same = b'''<rss version="2.0"><channel><title>F</title>
      <item><guid>same</guid><title>A</title></item>
      <item><guid>same</guid><title>A</title></item>
    </channel></rss>'''
    assert len(parse_feed(same, "rss")) == 1
    with pytest.raises(InvalidFeed):
        parse_feed(b"<feed><entry><title>A</title></entry></feed>", "rss")
    with pytest.raises(InvalidFeed):
        parse_feed(b"not xml", "rss")


def test_extensions_cannot_shadow_rss_or_atom_fields():
    rss = b"""<rss xmlns:media="http://search.yahoo.com/mrss/"
      xmlns:atom="http://www.w3.org/2005/Atom"><channel>
      <media:item/><item><media:title>Photo</media:title><title>Article</title>
      <atom:link href="https://example.org/comments" rel="replies"/>
      <link>https://example.org/article</link><media:description>Caption</media:description>
      <description>Abstract</description></item></channel></rss>"""
    assert list(parse_feed(rss, "rss").values()) == [{
        "title": "Article", "originalUrl": "https://example.org/article", "summary": "Abstract",
    }]
    atom = b"""<feed xmlns="http://www.w3.org/2005/Atom" xmlns:x="urn:other">
      <x:entry/><entry><x:title>Photo</x:title><title>Story</title><x:id>foreign</x:id>
      <id>real</id><x:link href="https://example.org/other"/><link href="https://example.org/a"/>
      <author><x:name>Photo</x:name><name>Editor</name></author></entry></feed>"""
    assert parse_feed(atom, "atom") == {sha256(b"real").hexdigest(): {
        "title": "Story", "originalUrl": "https://example.org/a", "authorName": "Editor",
    }}


def test_rss_one_uses_rdf_about_and_recognized_extensions_only():
    xml = b"""<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
      xmlns="http://purl.org/rss/1.0/" xmlns:dc="http://purl.org/dc/elements/1.1/"
      xmlns:content="http://purl.org/rss/1.0/modules/content/" xmlns:x="urn:other">
      <channel/><item x:about="https://example.org/wrong" rdf:about="https://example.org/story">
      <x:title>Photo</x:title><title>Story</title><x:creator>Wrong</x:creator>
      <dc:creator>Author</dc:creator><dc:date>2026-12-31T08:00:00+08:00</dc:date>
      <content:encoded>Summary</content:encoded></item></rdf:RDF>"""
    assert list(parse_feed(xml, "rss").values()) == [{
        "title": "Story", "originalUrl": "https://example.org/story", "authorName": "Author",
        "publishedAt": "2026-12-31T00:00:00+00:00", "summary": "Summary",
    }]


@pytest.mark.parametrize("guid", ["story-1", "urn:example:1", "ftp://example.org", "https://bad:99999"])
def test_opaque_or_unusable_guid_is_only_an_identifier(guid):
    xml = f"<rss><channel><item><guid>{guid}</guid><title>A</title></item></channel></rss>"
    assert parse_feed(xml.encode(), "rss") == {sha256(guid.encode()).hexdigest(): {"title": "A"}}

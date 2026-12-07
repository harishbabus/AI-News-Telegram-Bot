"""Application-relevant contracts for the installed Feedparser parser."""

from pathlib import Path

import feedparser
import pytest

_FEED_FIXTURES = Path(__file__).parent / "fixtures" / "feeds"
_RSS_VALID = (_FEED_FIXTURES / "rss_valid.xml").read_bytes()
_ATOM_VALID = (_FEED_FIXTURES / "atom_valid.xml").read_bytes()

_RSS_EMPTY = b"""<?xml version="1.0"?>
<rss version="2.0"><channel><title>Empty example</title></channel></rss>
"""
_ATOM_EMPTY = b"""<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>Empty example</title></feed>
"""
_ATOM_OPTIONAL_CONTENT = b"""<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Optional content</title>
  <entry><title>Entry without content</title>
    <link rel="alternate" href="https://items.example.test/without-content"/>
  </entry>
</feed>
"""


def test_rss_contract_exposes_ordered_entries_and_application_fields() -> None:
    feed = feedparser.parse(_RSS_VALID)

    assert feed.version == "rss20"
    assert feed.feed.title == "Example News"
    assert feed.bozo is False
    assert [entry.title for entry in feed.entries] == [
        "Older example story",
        "Café launch",
    ]

    entry = feed.entries[1]
    assert entry.link == "https://feeds.example.test/launch"
    assert entry.summary == "<p>A &amp; B <em>launch</em></p>"
    assert entry.source.title == "Fictional Wire"
    assert entry.published == "Fri, 04 Sep 2026 10:00:00 +0000"
    assert entry.published_parsed.tm_year == 2026
    assert entry.published_parsed.tm_hour == 10


def test_atom_contract_exposes_namespaced_content_links_and_dates() -> None:
    feed = feedparser.parse(_ATOM_VALID)

    assert feed.version == "atom10"
    assert feed.feed.title == "Example Atom"
    assert feed.feed.author == "Atom Example Press"
    assert feed.bozo is False
    assert len(feed.entries) == 1

    entry = feed.entries[0]
    assert entry.title == "Unicode 東京"
    assert entry.summary == "<p>Summary &amp; more</p>"
    assert entry.content[0].value == "<div>Body <strong>text</strong></div>"
    assert entry.link == "https://feeds.example.test/base/articles/one"
    assert entry.links[0].rel == "alternate"
    assert entry.published == "2026-09-04T09:30:00-01:00"
    assert entry.published_parsed.tm_hour == 10
    assert entry.updated == "2026-09-04T11:00:00+00:00"
    assert entry.updated_parsed.tm_hour == 11


@pytest.mark.parametrize("document", [_RSS_EMPTY, _ATOM_EMPTY])
def test_valid_empty_feeds_have_no_entries_and_no_parser_warning(
    document: bytes,
) -> None:
    feed = feedparser.parse(document)

    assert feed.bozo is False
    assert feed.entries == []


def test_missing_feed_fields_remain_optional_in_parser_output() -> None:
    document = b"""<?xml version="1.0"?>
<rss version="2.0"><channel><title>Optional fields</title>
  <item><title></title><link>https://items.example.test/blank</link></item>
  <item><title>Missing link</title></item>
  <item><link>https://items.example.test/missing-title</link></item>
</channel></rss>
"""

    feed = feedparser.parse(document)

    assert feed.bozo is False
    assert len(feed.entries) == 3
    assert feed.entries[0].get("title", "") == ""
    assert feed.entries[0].get("summary", "") == ""
    assert feed.entries[1].title == "Missing link"
    assert feed.entries[1].get("link", "") == ""
    assert feed.entries[2].get("title", "") == ""
    assert feed.entries[2].link == "https://items.example.test/missing-title"
    assert feed.entries[2].get("published", "") == ""
    assert feed.entries[2].get("source") is None


def test_atom_summary_and_content_are_optional() -> None:
    feed = feedparser.parse(_ATOM_OPTIONAL_CONTENT)

    assert feed.bozo is False
    assert len(feed.entries) == 1
    assert feed.entries[0].title == "Entry without content"
    assert feed.entries[0].get("summary") is None
    assert feed.entries[0].get("content") is None


def test_malformed_rss_sets_bozo_and_retains_recoverable_entry() -> None:
    document = b"""<rss><channel><title>Broken example</title>
  <item><title>Partial example</title>
  <link>https://items.example.test/partial</link></item>
  <item><title>Unclosed
"""

    feed = feedparser.parse(document)

    assert feed.bozo
    assert feed.bozo_exception is not None
    assert len(feed.entries) == 2
    assert feed.entries[0].title == "Partial example"
    assert feed.entries[0].link == "https://items.example.test/partial"


def test_declared_latin_1_encoding_decodes_actual_non_utf8_bytes() -> None:
    document = (
        b'<?xml version="1.0" encoding="ISO-8859-1"?>'
        b"<rss version='2.0'><channel><title>Example</title><item>"
        b"<title>Caf\xe9</title>"
        b"<link>https://items.example.test/cafe</link>"
        b"</item></channel></rss>"
    )

    feed = feedparser.parse(document)

    assert feed.bozo is False
    assert feed.entries[0].title == "Café"


def test_invalid_rss_date_is_retained_as_text_without_parsed_date() -> None:
    document = b"""<?xml version="1.0"?>
<rss version="2.0"><channel><title>Date example</title><item>
  <title>Invalid date story</title>
  <link>https://items.example.test/date</link>
  <pubDate>not-a-date</pubDate>
</item></channel></rss>
"""

    feed = feedparser.parse(document)

    assert feed.entries[0].published == "not-a-date"
    assert feed.entries[0].get("published_parsed") is None

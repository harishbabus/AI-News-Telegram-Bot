"""Offline integration tests joining the real parser and news fetcher."""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from news.fetcher import _fetch_news

_FEED_FIXTURES = Path(__file__).parent / "fixtures" / "feeds"
_RSS_VALID_PATH = str(_FEED_FIXTURES / "rss_valid.xml")
_ATOM_VALID_PATH = str(_FEED_FIXTURES / "atom_valid.xml")
_NOW = datetime(2026, 9, 4, 12, 0, tzinfo=UTC)


def test_fetcher_parses_rss_and_normalizes_article_fields() -> None:
    articles = _fetch_news({"Synthetic RSS": _RSS_VALID_PATH}, 5, now=_NOW)

    assert len(articles) == 2
    latest = articles[0]
    assert latest.source == "Synthetic RSS"
    assert latest.title == "Café launch"
    assert latest.summary == "A & B launch"
    assert latest.link == "https://feeds.example.test/launch"
    assert latest.publisher == "Fictional Wire"
    assert latest.published == "Fri, 04 Sep 2026 10:00:00 +0000"
    assert latest.published_at == "2026-09-04T10:00:00+00:00"
    assert latest.source_quality == "discovery"
    assert articles[1].title == "Older example story"


def test_fetcher_sorts_real_rss_entries_before_applying_limit() -> None:
    articles = _fetch_news({"Synthetic RSS": _RSS_VALID_PATH}, 1, now=_NOW)

    assert len(articles) == 1
    assert articles[0].title == "Café launch"


def test_fetcher_parses_atom_and_uses_published_date_precedence() -> None:
    articles = _fetch_news({"Synthetic Atom": _ATOM_VALID_PATH}, 5, now=_NOW)

    assert len(articles) == 1
    article = articles[0]
    assert article.title == "Unicode 東京"
    assert article.summary == "Summary & more"
    assert article.link == "https://feeds.example.test/base/articles/one"
    assert article.publisher == "Synthetic Atom"
    assert article.published == "2026-09-04T09:30:00-01:00"
    assert article.published_at == "2026-09-04T10:30:00+00:00"


def test_fetcher_keeps_undated_optional_rss_fields_and_filters_required_fields(
    tmp_path: Path,
) -> None:
    path = tmp_path / "optional.xml"
    path.write_bytes(b"""<?xml version="1.0"?>
<rss version="2.0"><channel><title>Optional example</title>
  <item><title>Undated available story</title>
    <link>https://items.example.test/available</link></item>
  <item><title>Missing link story</title></item>
  <item><link>https://items.example.test/missing-title</link></item>
</channel></rss>
""")

    articles = _fetch_news({"Synthetic Optional": str(path)}, 5, now=_NOW)

    assert len(articles) == 1
    assert articles[0].title == "Undated available story"
    assert articles[0].summary == ""
    assert articles[0].published == ""
    assert articles[0].published_at == ""
    assert articles[0].publisher == "Synthetic Optional"


def test_fetcher_returns_empty_summary_when_atom_content_is_absent(
    tmp_path: Path,
) -> None:
    path = tmp_path / "optional-atom.xml"
    path.write_bytes(b"""<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom"><title>Optional content</title>
  <entry><title>Entry without content</title>
    <link rel="alternate" href="https://items.example.test/without-content"/>
  </entry>
</feed>
""")

    articles = _fetch_news({"Synthetic Atom": str(path)}, 5, now=_NOW)

    assert len(articles) == 1
    assert articles[0].title == "Entry without content"
    assert articles[0].summary == ""
    assert articles[0].published == ""
    assert articles[0].link == "https://items.example.test/without-content"


def test_fetcher_retains_invalid_date_text_and_treats_entry_as_undated(
    tmp_path: Path,
) -> None:
    path = tmp_path / "invalid-date.xml"
    path.write_bytes(b"""<?xml version="1.0"?>
<rss version="2.0"><channel><title>Date example</title><item>
  <title>Invalid date story</title>
  <link>https://items.example.test/date</link>
  <pubDate>not-a-date</pubDate>
</item></channel></rss>
""")

    articles = _fetch_news({"Synthetic Date": str(path)}, 5, now=_NOW)

    assert len(articles) == 1
    assert articles[0].published == "not-a-date"
    assert articles[0].published_at == ""


def test_fetcher_returns_empty_for_a_valid_empty_feed(tmp_path: Path) -> None:
    path = tmp_path / "empty.xml"
    path.write_bytes(
        b'<?xml version="1.0"?><rss version="2.0">'
        b"<channel><title>Empty example</title></channel></rss>"
    )

    assert _fetch_news({"Synthetic Empty": str(path)}, 5, now=_NOW) == []


def test_fetcher_logs_warning_but_keeps_recoverable_malformed_entry(
    caplog: pytest.LogCaptureFixture,
    tmp_path: Path,
) -> None:
    path = tmp_path / "malformed.xml"
    path.write_bytes(b"""<rss><channel><title>Broken example</title>
  <item><title>Partial example</title>
  <link>https://items.example.test/partial</link></item>
  <item><title>Unclosed
""")

    articles = _fetch_news({"Synthetic Broken": str(path)}, 5, now=_NOW)

    assert len(articles) == 1
    assert articles[0].title == "Partial example"
    assert articles[0].link == "https://items.example.test/partial"
    assert any(
        "reported a parser warning but returned 2 entries; continuing"
        in record.getMessage()
        for record in caplog.records
    )

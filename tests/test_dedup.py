from pathlib import Path

from app.ingestion.html_scraper import parse_hacker_news_html
from app.ingestion.rss import parse_rss_content
from app.pipeline.cleaner import clean_html, normalize_url
from app.pipeline.deduplicator import deduplicate_articles

FIXTURES_DIR = Path(__file__).parent / "fixtures"


def test_normalize_url_strips_tracking_params():
    dirty = "https://TechCrunch.com/2026/12/acme/?utm_source=twitter&utm_medium=social&id=42#top"
    assert normalize_url(dirty) == "https://techcrunch.com/2026/12/acme?id=42"


def test_clean_html_removes_nav_and_tags():
    raw = "<nav>Skip Menu</nav><script>alert(1)</script><p>Hello <b>World</b>!</p>"
    assert clean_html(raw) == "Hello World!"


def test_parse_fixtures_and_deduplicate_across_sources():
    rss_xml = (FIXTURES_DIR / "sample_rss.xml").read_text(encoding="utf-8")
    hn_html = (FIXTURES_DIR / "sample_hn.html").read_text(encoding="utf-8")

    rss_articles = parse_rss_content(rss_xml, source_name="Sample RSS")
    hn_articles = parse_hacker_news_html(hn_html)

    assert len(rss_articles) == 2
    assert len(hn_articles) == 2

    # Tracking params stripped during ingestion
    assert rss_articles[0].normalized_url == "https://example.com/news/acme-series-b"

    # Both RSS and HN cover the Acme AI $50M Series B story -> should merge into 1 cluster
    clusters, duplicates_merged = deduplicate_articles(rss_articles + hn_articles)

    assert duplicates_merged == 1
    assert len(clusters) == 3

    acme_cluster = next(c for c in clusters if "Acme AI" in c.canonical_title)
    assert len(acme_cluster.articles) == 2
    assert len(acme_cluster.source_urls) == 2

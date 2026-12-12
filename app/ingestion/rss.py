from datetime import datetime, timezone
from time import mktime
from typing import Optional

import feedparser
import httpx

from app.config import settings
from app.models import RawArticle
from app.pipeline.cleaner import clean_html, normalize_url


def _parse_date(entry) -> Optional[datetime]:
    """Safely convert feedparser's time struct into a UTC datetime."""
    parsed = getattr(entry, "published_parsed", None) or getattr(entry, "updated_parsed", None)
    if parsed:
        return datetime.fromtimestamp(mktime(parsed), tz=timezone.utc)
    return None


def parse_rss_content(xml_text: str, source_name: str, limit: int = 15) -> list[RawArticle]:
    """Parse raw RSS/Atom XML text into RawArticle objects (easy to unit test)."""
    feed = feedparser.parse(xml_text)
    articles: list[RawArticle] = []

    for entry in feed.entries[:limit]:
        title = clean_html(getattr(entry, "title", ""))
        url = getattr(entry, "link", "").strip()
        if not title or not url:
            continue

        raw_body = ""
        if hasattr(entry, "content") and entry.content:
            raw_body = entry.content[0].get("value", "")
        elif hasattr(entry, "summary"):
            raw_body = entry.summary

        clean_text = clean_html(raw_body)

        articles.append(
            RawArticle(
                title=title,
                url=url,
                normalized_url=normalize_url(url),
                published_at=_parse_date(entry),
                source_name=source_name,
                clean_text=clean_text,
            )
        )

    return articles


def fetch_rss_feed(url: str, source_name: str, limit: int = 15) -> list[RawArticle]:
    """Download an RSS feed over HTTP and parse it."""
    headers = {"User-Agent": "NewsDigestBot/1.0"}
    with httpx.Client(timeout=settings.request_timeout_seconds, follow_redirects=True) as client:
        response = client.get(url, headers=headers)
        response.raise_for_status()
        return parse_rss_content(response.text, source_name=source_name, limit=limit)

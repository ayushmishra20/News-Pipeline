from datetime import datetime, timezone
from urllib.parse import urljoin

import httpx
from bs4 import BeautifulSoup

from app.config import settings
from app.models import RawArticle
from app.pipeline.cleaner import clean_html, normalize_url


def parse_hacker_news_html(
    html_text: str,
    base_url: str = "https://news.ycombinator.com/",
    limit: int = 15,
) -> list[RawArticle]:
    """Extract top stories from Hacker News HTML (easy to unit test)."""
    soup = BeautifulSoup(html_text, "html.parser")
    articles: list[RawArticle] = []

    for row in soup.select("tr.athing")[:limit]:
        title_link = row.select_one("span.titleline > a")
        if not title_link:
            continue

        title = clean_html(title_link.get_text())
        href = title_link.get("href", "").strip()
        if not title or not href:
            continue

        full_url = urljoin(base_url, href)

        articles.append(
            RawArticle(
                title=title,
                url=full_url,
                normalized_url=normalize_url(full_url),
                published_at=datetime.now(timezone.utc),
                source_name="Hacker News",
                clean_text=title,
            )
        )

    return articles


def fetch_hacker_news(
    url: str = "https://news.ycombinator.com/",
    limit: int = 15,
) -> list[RawArticle]:
    """Download Hacker News HTML and parse top stories."""
    headers = {"User-Agent": "NewsDigestBot/1.0"}
    with httpx.Client(timeout=settings.request_timeout_seconds, follow_redirects=True) as client:
        response = client.get(url, headers=headers)
        response.raise_for_status()
        return parse_hacker_news_html(response.text, base_url=url, limit=limit)

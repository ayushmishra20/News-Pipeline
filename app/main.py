import logging
from fastapi import FastAPI, HTTPException
from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse

from app.config import settings
from app.ingestion.html_scraper import fetch_hacker_news
from app.ingestion.rss import fetch_rss_feed
from app.models import Edition, RawArticle, RunStats
from app.pipeline.builder import build_edition, compute_rank_score
from app.pipeline.deduplicator import deduplicate_articles
from app.pipeline.extractor import ESTIMATED_COST_PER_1M_TOKENS, extract_story
from app.pipeline.verifier import verify_item
from app.storage import load_latest_edition, save_edition

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="Automated News Gathering & Digest Pipeline",
    version="1.0.0",
)


def run_pipeline(per_source_limit: int = 8, max_clusters_to_process: int = 15) -> Edition:
    """Execute the full ingestion -> dedup -> extract -> verify -> build pipeline."""
    articles: list[RawArticle] = []

    # 1. Fetch RSS feeds
    for source_name, feed_url in settings.rss_feeds.items():
        try:
            fetched = fetch_rss_feed(feed_url, source_name=source_name, limit=per_source_limit)
            articles.extend(fetched)
            logger.info("Fetched %d articles from RSS: %s", len(fetched), source_name)
        except Exception as exc:
            logger.warning("Failed to fetch RSS %s: %s", source_name, exc)

    # 2. Fetch HTML sources
    for source_name, page_url in settings.html_sources.items():
        try:
            fetched = fetch_hacker_news(url=page_url, limit=per_source_limit)
            articles.extend(fetched)
            logger.info("Fetched %d articles from HTML: %s", len(fetched), source_name)
        except Exception as exc:
            logger.warning("Failed to fetch HTML %s: %s", source_name, exc)

    # 3. Deduplicate into story clusters
    clusters, duplicates_merged = deduplicate_articles(articles)
    logger.info(
        "Deduplication complete: %d fetched -> %d clusters (%d duplicates merged)",
        len(articles),
        len(clusters),
        duplicates_merged,
    )

    # 4. Extract structured items & verify facts
    ranked_items = []
    total_tokens = 0

    for cluster in clusters[:max_clusters_to_process]:
        result = extract_story(cluster)
        total_tokens += result.tokens_used
        if result.item is None:
            continue

        verified_item = verify_item(result.item, cluster)
        score = compute_rank_score(cluster, result.signal_score)
        ranked_items.append((score, verified_item))

    # 5. Build and persist the edition
    estimated_cost = round((total_tokens / 1_000_000) * ESTIMATED_COST_PER_1M_TOKENS, 6)
    stats = RunStats(
        items_fetched=len(articles),
        duplicates_merged=duplicates_merged,
        clusters_created=len(clusters),
        items_published=0,
        items_flagged_for_review=0,
        estimated_tokens=total_tokens,
        estimated_cost_usd=estimated_cost,
    )
    edition = build_edition(ranked_items, stats)
    json_path, md_path = save_edition(edition)

    logger.info(
        "Edition %s saved (%s, %s) | published=%d | flagged=%d | tokens=%d",
        edition.edition_id,
        json_path,
        md_path,
        edition.stats.items_published,
        edition.stats.items_flagged_for_review,
        edition.stats.estimated_tokens,
    )
    return edition


@app.get("/health")
def health_check():
    return {"status": "ok"}

@app.get("/", include_in_schema=False)
def root_redirect():
    return RedirectResponse(url="/docs")


@app.post("/editions/generate", response_model=Edition)
def generate_edition(per_source_limit: int = 8, max_clusters: int = 12):
    """Trigger a fresh news gathering run and return the generated edition."""
    try:
        return run_pipeline(
            per_source_limit=per_source_limit,
            max_clusters_to_process=max_clusters,
        )
    except Exception as exc:
        logger.exception("Pipeline failed")
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/editions/latest", response_model=Edition)
def get_latest_edition():
    """Return the most recently generated draft edition."""
    edition = load_latest_edition()
    if not edition:
        raise HTTPException(
            status_code=404,
            detail="No edition found yet. Call POST /editions/generate first.",
        )
    return edition

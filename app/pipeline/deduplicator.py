import re
from difflib import SequenceMatcher
from app.models import RawArticle, StoryCluster

# Common filler words ignored when comparing headlines
STOP_WORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "are", "was", "were", "be", "as",
    "that", "this", "it", "its", "new", "after", "says", "report",
}


def _tokenize(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", text.lower())
    return {w for w in words if len(w) > 2 and w not in STOP_WORDS}


def title_similarity(title_a: str, title_b: str) -> float:
    """Blend token overlap and character similarity for headline matching."""
    tokens_a = _tokenize(title_a)
    tokens_b = _tokenize(title_b)

    if not tokens_a or not tokens_b:
        return 0.0

    jaccard = len(tokens_a & tokens_b) / len(tokens_a | tokens_b)
    seq_ratio = SequenceMatcher(None, title_a.lower(), title_b.lower()).ratio()

    # Weight token overlap slightly higher since word order changes across outlets
    return round(0.6 * jaccard + 0.4 * seq_ratio, 3)


def deduplicate_articles(
    articles: list[RawArticle],
    similarity_threshold: float = 0.52,
) -> tuple[list[StoryCluster], int]:
    """
    Group duplicate articles into story clusters.
    Returns (clusters, duplicates_merged_count).
    """
    clusters: list[StoryCluster] = []
    seen_urls: set[str] = set()
    duplicates_merged = 0

    for article in articles:
        # Case 1: Exact same normalized URL already seen
        if article.normalized_url in seen_urls:
            duplicates_merged += 1
            continue

        matched_cluster = None
        for cluster in clusters:
            score = title_similarity(article.title, cluster.canonical_title)
            if score >= similarity_threshold:
                matched_cluster = cluster
                break

        if matched_cluster:
            matched_cluster.articles.append(article)
            seen_urls.add(article.normalized_url)
            duplicates_merged += 1
        else:
            cluster_id = f"cluster-{len(clusters) + 1:03d}"
            clusters.append(
                StoryCluster(
                    cluster_id=cluster_id,
                    canonical_title=article.title,
                    articles=[article],
                )
            )
            seen_urls.add(article.normalized_url)

    return clusters, duplicates_merged

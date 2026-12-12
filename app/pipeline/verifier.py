import re
from app.models import (
    CompanySpotlightItem,
    DigestItem,
    FundraisingItem,
    StartupHiringItem,
    StoryCluster,
    TalentMoveItem,
)


def _normalize_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def _extract_numbers(text: str) -> list[str]:
    """Pull numeric tokens like '50' or '2.5' from strings like '$50M'."""
    return re.findall(r"\d+(?:\.\d+)?", text)


def verify_item(item: DigestItem, cluster: StoryCluster) -> DigestItem:
    """
    Lightweight fact-grounding check against the source cluster.
    Flags suspicious items with needs_review=True instead of silently trusting the LLM.
    """
    issues: list[str] = []
    source_corpus = _normalize_text(cluster.combined_text)
    valid_urls = set(cluster.source_urls)

    # 1. Verify source URLs strictly match the cluster
    if not item.source_urls or not set(item.source_urls).issubset(valid_urls):
        issues.append("Source URLs do not match cluster sources")

    # 2. Verify key entity name appears in source text
    if isinstance(item, (FundraisingItem, StartupHiringItem, CompanySpotlightItem)):
        if item.company.lower() not in source_corpus:
            issues.append(f"Company '{item.company}' not found in source text")

    if isinstance(item, TalentMoveItem):
        if item.person.lower() not in source_corpus:
            issues.append(f"Person '{item.person}' not found in source text")

    # 3. Verify funding amount numbers appear in source text
    if isinstance(item, FundraisingItem) and item.amount:
        numbers = _extract_numbers(item.amount)
        missing_nums = [n for n in numbers if n not in source_corpus]
        if missing_nums:
            issues.append(f"Funding amount '{item.amount}' not grounded in source text")

    # 4. Verify hiring URL is valid
    if isinstance(item, StartupHiringItem):
        if not item.apply_or_source_url.startswith(("http://", "https://")):
            issues.append("Invalid apply_or_source_url")

    if issues:
        item.needs_review = True
        item.review_reason = "; ".join(issues)
    else:
        item.needs_review = False
        item.review_reason = None

    return item

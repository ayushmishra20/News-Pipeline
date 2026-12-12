import json
import logging
from dataclasses import dataclass
from typing import Callable, Optional

import httpx
from pydantic import ValidationError

from app.config import settings
from app.models import (
    CompanySpotlightItem,
    DigestItem,
    FundraisingItem,
    StartupHiringItem,
    StoryCluster,
    TalentMoveItem,
)

logger = logging.getLogger(__name__)

# Approximate Gemini 2.5 Flash cost per 1M tokens (blended estimate for stats logging)
ESTIMATED_COST_PER_1M_TOKENS = 0.30

EXTRACTION_PROMPT = """You are a tech and startup news editor.
Read the story cluster below and classify it into EXACTLY ONE category:
- "fundraising" (startup funding rounds, acquisitions, valuations)
- "talent_moves" (executive hires, departures, C-suite/founder moves)
- "startups_hiring" (startups actively announcing hiring or open roles)
- "company_spotlight" (notable product launches, major milestones, or rich multi-source tech stories)
- "irrelevant" (off-topic, clickbait, consumer deals, politics, or low-signal posts)

Rules:
1. Only use facts explicitly present in the provided text. Never guess missing numbers, investors, or roles.
2. If a field is not mentioned in the text, set it to null (or [] for lists).
3. Give a "signal_score" from 1 to 10 (10 = major industry news).

Return ONLY valid JSON with this structure:
{
  "category": "fundraising | talent_moves | startups_hiring | company_spotlight | irrelevant",
  "signal_score": 1-10,
  "data": {
    // If fundraising: company, round, amount, investors (list), summary
    // If talent_moves: person, previous_role, new_role, summary
    // If startups_hiring: company, stage, notable_roles (list), apply_or_source_url
    // If company_spotlight: company, what_they_do, why_it_matters
    // If irrelevant: {}
  }
}

STORY CLUSTER:
"""


@dataclass
class ExtractionResult:
    item: Optional[DigestItem]
    signal_score: int
    tokens_used: int


def call_gemini_json(prompt: str) -> tuple[str, int]:
    """Call Gemini REST API with JSON output mode. Returns (json_text, total_tokens)."""
    if not settings.llm_api_key:
        raise ValueError("LLM_API_KEY is missing. Set it in your .env file.")

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{settings.llm_model}:generateContent"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.1,
            "responseMimeType": "application/json",
        },
    }

    with httpx.Client(timeout=30) as client:
        response = client.post(
            url,
            params={"key": settings.llm_api_key},
            json=payload,
        )
        response.raise_for_status()
        body = response.json()

    text = body["candidates"][0]["content"]["parts"][0]["text"]
    usage = body.get("usageMetadata", {})
    total_tokens = usage.get("totalTokenCount") or (len(prompt) + len(text)) // 4
    return text, int(total_tokens)


def parse_llm_payload(raw_json: str, cluster: StoryCluster) -> tuple[Optional[DigestItem], int]:
    """Validate raw LLM JSON against our strict Pydantic schemas."""
    cleaned = raw_json.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`").replace("json", "", 1).strip()

    parsed = json.loads(cleaned)
    category = parsed.get("category", "irrelevant")
    signal_score = int(parsed.get("signal_score", 5))
    data = parsed.get("data") or {}

    if category == "irrelevant":
        return None, signal_score

    # Enforce grounded source URLs directly from the cluster
    data["source_urls"] = cluster.source_urls

    if category == "fundraising":
        return FundraisingItem(**data), signal_score
    if category == "talent_moves":
        return TalentMoveItem(**data), signal_score
    if category == "startups_hiring":
        data.setdefault("apply_or_source_url", cluster.source_urls[0])
        return StartupHiringItem(**data), signal_score
    if category == "company_spotlight":
        return CompanySpotlightItem(**data), signal_score

    return None, signal_score


def extract_story(
    cluster: StoryCluster,
    llm_fn: Callable[[str], tuple[str, int]] = call_gemini_json,
) -> ExtractionResult:
    """Run extraction for a single cluster. Accepts a custom llm_fn for unit testing."""
    # Trim very long articles so we stay fast and cost-efficient
    prompt = EXTRACTION_PROMPT + cluster.combined_text[:5000]

    try:
        raw_json, tokens = llm_fn(prompt)
        item, score = parse_llm_payload(raw_json, cluster)
        return ExtractionResult(item=item, signal_score=score, tokens_used=tokens)
    except (json.JSONDecodeError, ValidationError, KeyError, ValueError) as exc:
        logger.warning("Extraction failed for %s: %s", cluster.cluster_id, exc)
        return ExtractionResult(item=None, signal_score=0, tokens_used=0)
    except httpx.HTTPError as exc:
        logger.error("LLM HTTP error for %s: %s", cluster.cluster_id, exc)
        return ExtractionResult(item=None, signal_score=0, tokens_used=0)

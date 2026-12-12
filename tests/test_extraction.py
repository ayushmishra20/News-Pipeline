import json

from app.models import FundraisingItem, RawArticle, StoryCluster
from app.pipeline.extractor import extract_story


def _sample_cluster() -> StoryCluster:
    article = RawArticle(
        title="Acme AI raises $50M Series B led by Sequoia Capital",
        url="https://example.com/news/acme-series-b",
        normalized_url="https://example.com/news/acme-series-b",
        source_name="Sample RSS",
        clean_text="Acme AI announced a $50M Series B round led by Sequoia Capital.",
    )
    return StoryCluster(
        cluster_id="cluster-001",
        canonical_title=article.title,
        articles=[article],
    )


def test_extract_story_parses_fundraising_schema():
    cluster = _sample_cluster()

    def fake_llm(_prompt: str) -> tuple[str, int]:
        payload = {
            "category": "fundraising",
            "signal_score": 9,
            "data": {
                "company": "Acme AI",
                "round": "Series B",
                "amount": "$50M",
                "investors": ["Sequoia Capital"],
                "summary": "Acme AI raised $50M in Series B funding led by Sequoia Capital.",
            },
        }
        return json.dumps(payload), 250

    result = extract_story(cluster, llm_fn=fake_llm)

    assert isinstance(result.item, FundraisingItem)
    assert result.item.company == "Acme AI"
    assert result.item.amount == "$50M"
    assert result.item.source_urls == ["https://example.com/news/acme-series-b"]
    assert result.signal_score == 9
    assert result.tokens_used == 250


def test_extract_story_drops_irrelevant_items():
    cluster = _sample_cluster()

    def fake_llm(_prompt: str) -> tuple[str, int]:
        return json.dumps({"category": "irrelevant", "signal_score": 2, "data": {}}), 120

    result = extract_story(cluster, llm_fn=fake_llm)
    assert result.item is None


def test_extract_story_handles_invalid_json_gracefully():
    cluster = _sample_cluster()

    def broken_llm(_prompt: str) -> tuple[str, int]:
        return "not valid json {{{", 50

    result = extract_story(cluster, llm_fn=broken_llm)
    assert result.item is None
    assert result.signal_score == 0

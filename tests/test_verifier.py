from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.models import (
    FundraisingItem,
    RawArticle,
    RunStats,
    StoryCluster,
    TalentMoveItem,
)
from app.pipeline.builder import build_edition, render_markdown
from app.pipeline.verifier import verify_item
from app.storage import save_edition


def _make_cluster(text: str, url: str = "https://example.com/story") -> StoryCluster:
    article = RawArticle(
        title="Test Story",
        url=url,
        normalized_url=url,
        source_name="TestSource",
        clean_text=text,
    )
    return StoryCluster(cluster_id="cluster-001", canonical_title=article.title, articles=[article])


def test_verifier_passes_grounded_fundraising_item():
    cluster = _make_cluster("Acme AI raised $50M Series B led by Sequoia Capital.")
    item = FundraisingItem(
        company="Acme AI",
        round="Series B",
        amount="$50M",
        investors=["Sequoia Capital"],
        summary="Acme AI raised $50M.",
        source_urls=cluster.source_urls,
    )

    checked = verify_item(item, cluster)
    assert checked.needs_review is False
    assert checked.review_reason is None


def test_verifier_flags_hallucinated_funding_amount():
    cluster = _make_cluster("Acme AI raised $50M Series B led by Sequoia Capital.")
    item = FundraisingItem(
        company="Acme AI",
        round="Series B",
        amount="$500M",  # Hallucinated figure
        investors=["Sequoia Capital"],
        summary="Acme AI raised $500M.",
        source_urls=cluster.source_urls,
    )

    checked = verify_item(item, cluster)
    assert checked.needs_review is True
    assert "Funding amount" in (checked.review_reason or "")


def test_verifier_flags_ungrounded_person_name():
    cluster = _make_cluster("CloudScale appointed Jane Smith as CTO.")
    item = TalentMoveItem(
        person="John Doe",  # Not in source text
        new_role="CTO",
        summary="John Doe joined CloudScale.",
        source_urls=cluster.source_urls,
    )

    checked = verify_item(item, cluster)
    assert checked.needs_review is True
    assert "Person 'John Doe' not found" in (checked.review_reason or "")


def test_api_latest_edition_lifecycle(tmp_path, monkeypatch):
    # Isolate SQLite storage inside a temporary folder so real data/ is untouched
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    client = TestClient(app)

    assert client.get("/health").status_code == 200
    assert client.get("/editions/latest").status_code == 404

    item = FundraisingItem(
        company="Acme AI",
        round="Series B",
        amount="$50M",
        summary="Acme AI raised $50M.",
        source_urls=["https://example.com/story"],
    )
    stats = RunStats(
        items_fetched=2,
        duplicates_merged=1,
        clusters_created=1,
        items_published=0,
        items_flagged_for_review=0,
    )
    edition = build_edition([(9.0, item)], stats)
    save_edition(edition)

    response = client.get("/editions/latest")
    assert response.status_code == 200
    assert response.json()["fundraising"][0]["company"] == "Acme AI"

    md = render_markdown(edition)
    assert "## Fundraising" in md
    assert "Acme AI" in md

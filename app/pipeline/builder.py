from datetime import datetime, timezone
from app.models import (
    CompanySpotlightItem,
    DigestItem,
    Edition,
    FundraisingItem,
    RunStats,
    StartupHiringItem,
    StoryCluster,
    TalentMoveItem,
)


def compute_rank_score(cluster: StoryCluster, signal_score: int) -> float:
    """Rank stories by signal quality, multi-source coverage, and recency."""
    # Bonus when multiple outlets cover the same story
    multi_source_bonus = (len(cluster.articles) - 1) * 2.0

    # Recency bonus: newer articles score higher (up to +3 points for < 24h old)
    recency_bonus = 0.0
    dates = [a.published_at for a in cluster.articles if a.published_at]
    if dates:
        latest = max(dates)
        age_hours = max(0.0, (datetime.now(timezone.utc) - latest).total_seconds() / 3600)
        recency_bonus = max(0.0, 3.0 - (age_hours / 24.0))

    return round(signal_score + multi_source_bonus + recency_bonus, 2)


def build_edition(
    ranked_items: list[tuple[float, DigestItem]],
    stats: RunStats,
    max_per_section: int = 5,
) -> Edition:
    """Sort items into sections and construct the final Edition payload."""
    # Sort highest score first
    ordered = [item for _, item in sorted(ranked_items, key=lambda x: x[0], reverse=True)]

    fundraising = [i for i in ordered if isinstance(i, FundraisingItem)][:max_per_section]
    talent = [i for i in ordered if isinstance(i, TalentMoveItem)][:max_per_section]
    hiring = [i for i in ordered if isinstance(i, StartupHiringItem)][:max_per_section]
    spotlight = [i for i in ordered if isinstance(i, CompanySpotlightItem)][:max_per_section]

    published_all = fundraising + talent + hiring + spotlight
    stats.items_published = len(published_all)
    stats.items_flagged_for_review = sum(1 for i in published_all if i.needs_review)

    now = datetime.now(timezone.utc)
    return Edition(
        edition_id=now.strftime("edition-%Y%m%d-%H%M%S"),
        generated_at=now,
        fundraising=fundraising,
        talent_moves=talent,
        startups_hiring=hiring,
        company_spotlight=spotlight,
        stats=stats,
    )


def render_markdown(edition: Edition) -> str:
    """Format an Edition into a clean, publish-ready Markdown newsletter."""
    lines = [
        f"# Tech & Startup Digest — {edition.generated_at.strftime('%B %d, %Y')}",
        "",
        f"*Edition ID: `{edition.edition_id}` | Published items: {edition.stats.items_published}*",
        "",
    ]

    def _sources_md(urls: list[str]) -> str:
        links = [f"[Source {idx}]({u})" for idx, u in enumerate(urls, start=1)]
        return " | ".join(links)

    def _review_badge(item: DigestItem) -> str:
        if item.needs_review:
            return f" **[Needs Review: {item.review_reason}]**"
        return ""

    if edition.fundraising:
        lines.append("## Fundraising")
        for item in edition.fundraising:
            details = " · ".join(p for p in [item.round, item.amount] if p)
            header = f"**{item.company}**" + (f" ({details})" if details else "")
            lines.append(f"- {header}{_review_badge(item)}: {item.summary}")
            if item.investors:
                lines.append(f"  - *Investors:* {', '.join(item.investors)}")
            lines.append(f"  - *Sources:* {_sources_md(item.source_urls)}")
        lines.append("")

    if edition.talent_moves:
        lines.append("## Talent & Leadership Moves")
        for item in edition.talent_moves:
            prev = f" (formerly {item.previous_role})" if item.previous_role else ""
            lines.append(
                f"- **{item.person}** → {item.new_role}{prev}{_review_badge(item)}: {item.summary}"
            )
            lines.append(f"  - *Sources:* {_sources_md(item.source_urls)}")
        lines.append("")

    if edition.startups_hiring:
        lines.append("## Startups Hiring")
        for item in edition.startups_hiring:
            stage = f" ({item.stage})" if item.stage else ""
            roles = ", ".join(item.notable_roles) if item.notable_roles else "Multiple roles"
            lines.append(
                f"- **{item.company}**{stage}{_review_badge(item)} — Hiring: {roles} "
                f"([Apply / Info]({item.apply_or_source_url}))"
            )
        lines.append("")

    if edition.company_spotlight:
        lines.append("## Company Spotlight")
        for item in edition.company_spotlight:
            lines.append(f"### {item.company}{_review_badge(item)}")
            lines.append(f"- **What they do:** {item.what_they_do}")
            lines.append(f"- **Why it matters:** {item.why_it_matters}")
            lines.append(f"- **Sources:** {_sources_md(item.source_urls)}")
            lines.append("")

    lines.extend([
        "---",
        f"*Run summary: {edition.stats.items_fetched} fetched, "
        f"{edition.stats.duplicates_merged} duplicates merged, "
        f"{edition.stats.items_published} published, "
        f"~{edition.stats.estimated_tokens} tokens (${edition.stats.estimated_cost_usd:.4f}).*",
    ])
    return "\n".join(lines)

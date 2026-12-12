from datetime import datetime
from typing import Literal, Optional, Union
from pydantic import BaseModel, Field


class RawArticle(BaseModel):
    title: str
    url: str
    normalized_url: str
    published_at: Optional[datetime] = None
    source_name: str
    clean_text: str


class StoryCluster(BaseModel):
    cluster_id: str
    canonical_title: str
    articles: list[RawArticle]

    @property
    def source_urls(self) -> list[str]:
        return [a.normalized_url for a in self.articles]

    @property
    def combined_text(self) -> str:
        return "\n\n---\n\n".join(
            f"Source: {a.source_name} ({a.normalized_url})\nTitle: {a.title}\n{a.clean_text}"
            for a in self.articles
        )


class FundraisingItem(BaseModel):
    category: Literal["fundraising"] = "fundraising"
    company: str
    round: Optional[str] = None
    amount: Optional[str] = None
    investors: list[str] = Field(default_factory=list)
    summary: str
    source_urls: list[str]
    needs_review: bool = False
    review_reason: Optional[str] = None


class TalentMoveItem(BaseModel):
    category: Literal["talent_moves"] = "talent_moves"
    person: str
    previous_role: Optional[str] = None
    new_role: str
    summary: str
    source_urls: list[str]
    needs_review: bool = False
    review_reason: Optional[str] = None


class StartupHiringItem(BaseModel):
    category: Literal["startups_hiring"] = "startups_hiring"
    company: str
    stage: Optional[str] = None
    notable_roles: list[str] = Field(default_factory=list)
    apply_or_source_url: str
    source_urls: list[str]
    needs_review: bool = False
    review_reason: Optional[str] = None


class CompanySpotlightItem(BaseModel):
    category: Literal["company_spotlight"] = "company_spotlight"
    company: str
    what_they_do: str
    why_it_matters: str
    source_urls: list[str]
    needs_review: bool = False
    review_reason: Optional[str] = None


DigestItem = Union[
    FundraisingItem,
    TalentMoveItem,
    StartupHiringItem,
    CompanySpotlightItem,
]


class RunStats(BaseModel):
    items_fetched: int
    duplicates_merged: int
    clusters_created: int
    items_published: int
    items_flagged_for_review: int
    estimated_tokens: int = 0
    estimated_cost_usd: float = 0.0


class Edition(BaseModel):
    edition_id: str
    generated_at: datetime
    fundraising: list[FundraisingItem] = Field(default_factory=list)
    talent_moves: list[TalentMoveItem] = Field(default_factory=list)
    startups_hiring: list[StartupHiringItem] = Field(default_factory=list)
    company_spotlight: list[CompanySpotlightItem] = Field(default_factory=list)
    stats: RunStats

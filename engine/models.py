"""Pydantic data models for the multi-agent blogging pipeline."""

from typing import Literal
from pydantic import BaseModel, Field


class TopicInput(BaseModel):
    """Input payload for generating and publishing an article."""

    site_id: str = Field(default="site-01", description="Target site ID from sites.json.")
    keyword: str = Field(..., description="Primary target keyword or topic.")
    content_type: Literal["evergreen", "trend"] = Field(
        default="evergreen",
        description="Evergreen SEO guide or fast-moving Discover/Trend piece.",
    )
    category: str = Field(default="Guides", description="Target WordPress category name.")
    publish_status: Literal["draft", "publish"] | None = Field(
        default=None,
        description="Override default publish status.",
    )


class SourceItem(BaseModel):
    """A single verified web source from live SERP/API research."""

    title: str
    url: str
    snippet: str


class ResearchBrief(BaseModel):
    """Structured intelligence gathered before any writing begins."""

    keyword: str
    sources: list[SourceItem] = Field(default_factory=list)
    key_facts: list[str] = Field(default_factory=list)
    content_gaps: list[str] = Field(default_factory=list)
    faq_questions: list[str] = Field(default_factory=list)


class InternalLinkSuggestion(BaseModel):
    """Relevant previously published article retrieved from Vector Memory."""

    title: str
    url: str
    anchor_hint: str
    score: float


class ArticleDraft(BaseModel):
    """Complete article draft ready for Quality Gate and WordPress publishing."""

    title: str
    slug: str
    meta_title: str
    meta_description: str
    focus_keyword: str
    answer_first_summary: str
    html_content: str
    tags: list[str] = Field(default_factory=list)
    faq_schema: list[dict[str, str]] = Field(default_factory=list)
    image_query: str
    word_count: int = 0


class QualityReport(BaseModel):
    """Outcome of the automated GEO, SEO, and Discover Quality Gate."""

    passed: bool
    score: int
    issues: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class PipelineResponse(BaseModel):
    """Final API response for an automated article run."""

    site_id: str = "site-01"
    status: Literal[
        "published",
        "drafted",
        "rejected_duplicate",
        "rejected_quality",
        "rejected_daily_limit",
    ]
    keyword: str
    title: str | None = None
    post_url: str | None = None
    post_id: int | None = None
    quality: QualityReport | None = None
    reason: str | None = None

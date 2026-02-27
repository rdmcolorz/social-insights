from datetime import datetime
from typing import Any
from pydantic import BaseModel


class RawPostCreate(BaseModel):
    source: str
    external_id: str
    text: str
    author_id: str | None = None
    author_handle: str | None = None
    likes: int = 0
    shares: int = 0
    replies: int = 0
    url: str | None = None
    posted_at: datetime | None = None


class RawPostOut(RawPostCreate):
    id: int
    fetched_at: datetime
    is_classified: bool

    model_config = {"from_attributes": True}


class SignalOut(BaseModel):
    id: int
    raw_post_id: int
    category: str
    summary: str
    keywords: str
    competitor_name: str | None
    confidence: float
    classified_at: datetime

    model_config = {"from_attributes": True}


class SignalGroupOut(BaseModel):
    id: int
    category: str
    theme: str
    signal_count: int
    signal_strength: float
    sources: str
    top_examples: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class FeatureBriefOut(BaseModel):
    id: int
    title: str
    generated_at: datetime
    ai_provider: str
    ai_model: str
    summary_md: str
    signal_group_ids: str
    status: str

    model_config = {"from_attributes": True}


class CollectionRunOut(BaseModel):
    id: int
    started_at: datetime
    finished_at: datetime | None
    status: str
    sources_run: str
    posts_collected: int
    error_message: str | None

    model_config = {"from_attributes": True}


class InsightsStats(BaseModel):
    total_posts: int
    posts_by_source: dict[str, int]
    signals_by_category: dict[str, int]
    total_signal_groups: int
    total_briefs: int
    last_collection: datetime | None

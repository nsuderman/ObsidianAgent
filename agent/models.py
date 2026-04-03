from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field


class ExtractedIdea(BaseModel):
    idea: str = Field(min_length=8)
    tags: list[str] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"] = "medium"
    related_topics: list[str] = Field(default_factory=list)
    topic_suggestions: list[str] = Field(default_factory=list)


class ExtractionResult(BaseModel):
    source_summary: str = ""
    ideas: list[ExtractedIdea] = Field(default_factory=list)


class ItemRecord(BaseModel):
    id: str
    idea: str
    sources: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"] = "medium"
    related_topics: list[str] = Field(default_factory=list)
    updated_at: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class RunStats(BaseModel):
    raw_files_seen: int = 0
    raw_files_changed: int = 0
    items_created: int = 0
    items_updated: int = 0
    wiki_pages_created: int = 0
    wiki_pages_updated: int = 0
    commit_hash: str | None = None
    errors: list[str] = Field(default_factory=list)

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class CompiledSource(BaseModel):
    title: str = Field(min_length=4)
    item_markdown: str = Field(min_length=80)
    wiki_summary: str = Field(min_length=20)
    wiki_detailed_explanation: str = Field(min_length=80)
    wiki_key_points: list[str] = Field(default_factory=list)
    wiki_tags: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    confidence: Literal["high", "medium", "low"] = "medium"
    related_topics: list[str] = Field(default_factory=list)
    topic_suggestions: list[str] = Field(default_factory=list)
    source_urls: list[str] = Field(default_factory=list)


class RunStats(BaseModel):
    raw_files_seen: int = 0
    raw_files_changed: int = 0
    items_created: int = 0
    items_updated: int = 0
    wiki_pages_created: int = 0
    wiki_pages_updated: int = 0
    commit_hash: str | None = None
    errors: list[str] = Field(default_factory=list)

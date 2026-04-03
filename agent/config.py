from __future__ import annotations

from pathlib import Path

from dotenv import load_dotenv
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore"
    )

    obsidian_repo_path: Path = Field(
        default=Path("/home/nate/obsidian"), alias="OBSIDIAN_REPO_PATH"
    )
    raw_dir: Path = Field(default=Path("/home/nate/obsidian/raw"), alias="RAW_DIR")
    items_dir: Path = Field(
        default=Path("/home/nate/obsidian/items"), alias="ITEMS_DIR"
    )
    wiki_dir: Path = Field(default=Path("/home/nate/obsidian/wiki"), alias="WIKI_DIR")
    outputs_dir: Path = Field(
        default=Path("/home/nate/obsidian/outputs"), alias="OUTPUTS_DIR"
    )

    llm_base_url: str = Field(default="http://127.0.0.1:8011/v1", alias="LLM_BASE_URL")
    llm_model: str = Field(default="qwen3.5-27b-opus-4.6-distilled", alias="LLM_MODEL")
    llm_api_key: str = Field(default="dummy", alias="LLM_API_KEY")

    max_file_chars: int = Field(default=16000, alias="MAX_FILE_CHARS")
    dedupe_similarity: float = Field(default=0.92, alias="DEDUPE_SIMILARITY")
    max_urls_per_source: int = Field(default=3, alias="MAX_URLS_PER_SOURCE")
    max_url_chars: int = Field(default=12000, alias="MAX_URL_CHARS")
    url_fetch_timeout_sec: int = Field(default=12, alias="URL_FETCH_TIMEOUT_SEC")


def load_settings() -> Settings:
    load_dotenv(override=False)
    settings = Settings()
    settings.outputs_dir.mkdir(parents=True, exist_ok=True)
    (settings.outputs_dir / "logs").mkdir(parents=True, exist_ok=True)
    (settings.outputs_dir / "state").mkdir(parents=True, exist_ok=True)
    return settings

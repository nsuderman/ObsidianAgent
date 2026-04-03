from __future__ import annotations

import hashlib
import json
from pathlib import Path


TEXT_EXTENSIONS = {
    ".md",
    ".txt",
    ".markdown",
    ".html",
    ".htm",
    ".rst",
    ".json",
    ".yaml",
    ".yml",
}


def list_raw_files(raw_dir: Path) -> list[Path]:
    return sorted(
        [
            p
            for p in raw_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in TEXT_EXTENSIONS
        ]
    )


def sha256_text(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8", errors="ignore")).hexdigest()


def read_text(path: Path, max_chars: int) -> str:
    data = path.read_text(encoding="utf-8", errors="ignore")
    return data[:max_chars]


def load_state(state_path: Path) -> dict[str, str]:
    if not state_path.exists():
        return {}
    return json.loads(state_path.read_text(encoding="utf-8"))


def save_state(state_path: Path, state: dict[str, str]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=2, sort_keys=True), encoding="utf-8")

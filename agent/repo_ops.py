from __future__ import annotations

import html
import hashlib
import json
import re
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen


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

URL_PATTERN = re.compile(r"https?://[^\s\]\)\"'>]+")


def list_raw_files(raw_dir: Path) -> list[Path]:
    """List queue files from the vault root directory only.

    Queue files are top-level text files dropped in the vault root.
    Ignore README/AGENTS and hidden files.
    """

    def _is_ignored(p: Path) -> bool:
        n = p.name.lower()
        return (
            n.startswith("readme")
            or n == "agents.md"
            or n.startswith(".")
            or n in {"license", "license.md"}
        )

    return sorted(
        [
            p
            for p in raw_dir.iterdir()
            if p.is_file()
            and p.suffix.lower() in TEXT_EXTENSIONS
            and not _is_ignored(p)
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


def extract_urls(text: str) -> list[str]:
    urls = URL_PATTERN.findall(text)
    seen: set[str] = set()
    ordered: list[str] = []
    for u in urls:
        if u not in seen:
            ordered.append(u)
            seen.add(u)
    return ordered


def _html_to_text(content: str) -> str:
    s = re.sub(
        r"<script[^>]*>.*?</script>", " ", content, flags=re.DOTALL | re.IGNORECASE
    )
    s = re.sub(r"<style[^>]*>.*?</style>", " ", s, flags=re.DOTALL | re.IGNORECASE)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def fetch_url_text(url: str, timeout_sec: int, max_chars: int) -> str:
    req = Request(
        url,
        headers={
            "User-Agent": "ObsidianKnowledgeAgent/0.1 (+local)",
            "Accept": "text/html,text/plain,application/xhtml+xml",
        },
    )
    try:
        with urlopen(req, timeout=timeout_sec) as resp:  # nosec B310
            content_type = (resp.headers.get("Content-Type") or "").lower()
            raw = resp.read(max_chars * 2)
    except URLError as exc:
        return f"[fetch error] {url}: {exc}"
    except Exception as exc:
        return f"[fetch error] {url}: {exc}"

    text = raw.decode("utf-8", errors="ignore")
    if "html" in content_type or "<html" in text.lower():
        text = _html_to_text(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_chars]


def build_web_context(
    source_text: str,
    *,
    max_urls: int,
    timeout_sec: int,
    max_chars_per_url: int,
) -> str:
    urls = extract_urls(source_text)[:max_urls]
    if not urls:
        return ""

    sections: list[str] = []
    for url in urls:
        fetched = fetch_url_text(
            url, timeout_sec=timeout_sec, max_chars=max_chars_per_url
        )
        sections.append(f"URL: {url}\nContent:\n{fetched}")

    return "\n\n".join(sections)

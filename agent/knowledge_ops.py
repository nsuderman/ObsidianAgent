from __future__ import annotations

import re
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

import yaml

from .models import CompiledSource


STOPWORDS = {
    "the",
    "a",
    "an",
    "and",
    "or",
    "for",
    "to",
    "of",
    "in",
    "on",
    "using",
    "build",
    "how",
    "guide",
    "local",
}


def slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9\s-]", "", text).strip().lower()
    s = re.sub(r"\s+", "-", s)
    return s[:80] or "untitled"


def _normalize_title(text: str) -> str:
    t = re.sub(r"\s+", " ", text.strip().lower())
    t = re.sub(r"^(how\s+to\s+build\s+|how\s+to\s+|guide\s+to\s+)", "", t)
    return t


def _title_tokens(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", _normalize_title(text))
    return {w for w in words if w not in STOPWORDS and len(w) > 2}


def _title_similarity(a: str, b: str) -> float:
    aa = _normalize_title(a)
    bb = _normalize_title(b)
    seq = SequenceMatcher(a=aa, b=bb).ratio()
    ta = _title_tokens(aa)
    tb = _title_tokens(bb)
    jaccard = (len(ta & tb) / len(ta | tb)) if (ta or tb) else 0.0
    return (0.6 * seq) + (0.4 * jaccard)


def preferred_topic_name(compiled: CompiledSource) -> str:
    candidates = [c for c in compiled.topic_suggestions if c.strip()]
    if not candidates:
        candidates = [compiled.title]
    # Prefer broad topical names over how-to phrasing.
    broad = [c for c in candidates if not c.strip().lower().startswith("how to")]
    chosen = broad[0] if broad else candidates[0]
    chosen = re.sub(r"^(How to\s+build\s+|How to\s+)", "", chosen, flags=re.IGNORECASE)
    chosen = chosen.strip()
    return chosen or compiled.title


def resolve_topic_page(
    wiki_dir: Path,
    compiled: CompiledSource,
    source_relpath: str | None = None,
) -> tuple[Path, bool]:
    desired = preferred_topic_name(compiled)
    existing = [p for p in wiki_dir.glob("*.md") if p.name.lower() != "readme.md"]
    if not existing:
        return ensure_wiki_page(wiki_dir, desired)

    candidate_labels = (
        [desired, compiled.title] + compiled.topic_suggestions + compiled.related_topics
    )
    if source_relpath:
        candidate_labels.append(Path(source_relpath).stem.replace("-", " "))
    best_path: Path | None = None
    best_score = 0.0
    for p in existing:
        page_label = p.stem.replace("-", " ")
        score = max(_title_similarity(page_label, c) for c in candidate_labels if c)
        if score > best_score:
            best_score = score
            best_path = p

    # Threshold tuned to merge near-duplicate topical pages.
    if best_path is not None and best_score >= 0.55:
        return best_path, False
    return ensure_wiki_page(wiki_dir, desired)


def normalize_tag(tag: str) -> str:
    t = tag.strip().lower()
    if not t:
        return ""
    if not t.startswith("#"):
        t = f"#{t}"
    t = re.sub(r"\s+", "-", t)
    t = re.sub(r"[^#a-z0-9/_-]", "", t)
    return t


def normalize_tags(tags: list[str], required: list[str] | None = None) -> list[str]:
    cleaned = [normalize_tag(t) for t in tags]
    cleaned = [t for t in cleaned if t]
    if required:
        cleaned += [normalize_tag(t) for t in required]
    return sorted(set(t for t in cleaned if t))


def wiki_only_tags(tags: list[str]) -> list[str]:
    out: list[str] = []
    for t in normalize_tags(tags):
        if t == "#type/topic" or t.startswith("#domain/") or t.startswith("#topic/"):
            out.append(t)
    if "#type/topic" not in out:
        out.append("#type/topic")
    return sorted(set(out))


def append_to_section(page_text: str, section: str, line: str) -> str:
    if line in page_text:
        return page_text
    anchor = f"## {section}\n"
    if anchor not in page_text:
        return page_text + f"\n{anchor}{line}\n"
    parts = page_text.split(anchor, 1)
    head, tail = parts[0], parts[1]
    return head + anchor + f"{line}\n" + tail


def split_frontmatter(text: str) -> tuple[dict, str]:
    if not text.startswith("---\n"):
        return {}, text
    parts = text.split("---\n", 2)
    if len(parts) < 3:
        return {}, text
    data = yaml.safe_load(parts[1]) or {}
    body = parts[2]
    if not isinstance(data, dict):
        data = {}
    return data, body


def compose_frontmatter(data: dict, body: str) -> str:
    front = yaml.safe_dump(data, sort_keys=False, allow_unicode=True).strip()
    return f"---\n{front}\n---\n{body.lstrip()}"


def write_compiled_item(
    *,
    items_dir: Path,
    source_relpath: str,
    source_text: str,
    web_context: str,
    compiled: CompiledSource,
) -> tuple[Path, bool]:
    source_stem = Path(source_relpath).stem
    filename = f"{slugify(source_stem)}.md"
    target = items_dir / filename
    created = not target.exists()

    frontmatter = {
        "type": "source-item",
        "title": compiled.title,
        "source_file": source_relpath,
        "source_urls": sorted(set(compiled.source_urls)),
        "tags": normalize_tags(
            compiled.tags,
            required=[
                "#type/item",
                "#state/processed",
                f"#confidence/{compiled.confidence}",
            ],
        ),
        "confidence": compiled.confidence,
        "related_topics": sorted(
            set(compiled.related_topics + compiled.topic_suggestions)
        ),
        "processed_at": datetime.now(timezone.utc).isoformat(),
    }
    front = yaml.safe_dump(frontmatter, sort_keys=False, allow_unicode=True).strip()

    body = [
        "---",
        front,
        "---",
        "",
        compiled.item_markdown.strip(),
        "",
        "## Source Snapshot",
        source_text.strip()[:12000],
    ]
    if web_context.strip():
        body += ["", "## Fetched Web Context", web_context.strip()[:12000]]

    target.write_text("\n".join(body).strip() + "\n", encoding="utf-8")
    return target, created


def ensure_wiki_page(wiki_dir: Path, topic_name: str) -> tuple[Path, bool]:
    slug = slugify(topic_name)
    path = wiki_dir / f"{slug}.md"
    if path.exists():
        return path, False

    frontmatter = {
        "type": "topic",
        "tags": ["#type/topic"],
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    body = (
        f"# {topic_name}\n\n"
        "## Summary\nTBD\n\n"
        "## Detailed Explanation\nTBD\n\n"
        "## Key Points\n\n"
        "## Sources\n\n"
        "## Related\n"
    )
    path.write_text(compose_frontmatter(frontmatter, body), encoding="utf-8")
    return path, True


def update_wiki_with_compiled_item(
    *,
    wiki_path: Path,
    item_rel: str,
    compiled: CompiledSource,
) -> bool:
    original = wiki_path.read_text(encoding="utf-8", errors="ignore")
    meta, body = split_frontmatter(original)

    meta["type"] = "topic"
    meta["tags"] = wiki_only_tags(compiled.wiki_tags + compiled.tags)
    meta["updated_at"] = datetime.now(timezone.utc).isoformat()

    after = body
    if "## Summary\nTBD" in after:
        after = after.replace("## Summary\nTBD", f"## Summary\n{compiled.wiki_summary}")
    elif compiled.wiki_summary not in after:
        after = append_to_section(after, "Summary", compiled.wiki_summary)

    if "## Detailed Explanation\nTBD" in after:
        after = after.replace(
            "## Detailed Explanation\nTBD",
            f"## Detailed Explanation\n{compiled.wiki_detailed_explanation}",
        )
    elif compiled.wiki_detailed_explanation not in after:
        after = append_to_section(
            after,
            "Detailed Explanation",
            compiled.wiki_detailed_explanation,
        )

    for p in compiled.wiki_key_points[:10]:
        point = p.strip()
        if point:
            after = append_to_section(
                after,
                "Key Points",
                f"- {point} ([[{item_rel[:-3]}]])",
            )

    after = append_to_section(after, "Sources", f"- [[{item_rel[:-3]}]]")

    wiki_dir = wiki_path.parent
    for t in compiled.related_topics[:10]:
        rel_slug = slugify(t)
        if (wiki_dir / f"{rel_slug}.md").exists():
            after = append_to_section(after, "Related", f"- [[{rel_slug}]]")

    rendered = compose_frontmatter(meta, after)
    if rendered != original:
        wiki_path.write_text(rendered, encoding="utf-8")
        return True
    return False

from __future__ import annotations

import re
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

import yaml

from .models import ExtractedIdea, ItemRecord


def slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9\s-]", "", text).strip().lower()
    s = re.sub(r"\s+", "-", s)
    return s[:80] or "untitled"


def normalize_idea(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def markdown_with_frontmatter(record: ItemRecord) -> str:
    frontmatter = yaml.safe_dump(
        record.model_dump(), sort_keys=False, allow_unicode=True
    ).strip()
    body = f"\n\n## Summary\n{record.idea}\n"
    return f"---\n{frontmatter}\n---{body}"


def parse_item_file(path: Path) -> ItemRecord | None:
    text = path.read_text(encoding="utf-8", errors="ignore")
    if not text.startswith("---\n"):
        return None
    parts = text.split("---", 2)
    if len(parts) < 3:
        return None
    data = yaml.safe_load(parts[1]) or {}
    try:
        return ItemRecord.model_validate(data)
    except Exception:
        return None


def load_items(items_dir: Path) -> list[tuple[Path, ItemRecord]]:
    results: list[tuple[Path, ItemRecord]] = []
    for p in sorted(items_dir.glob("*.md")):
        parsed = parse_item_file(p)
        if parsed:
            results.append((p, parsed))
    return results


def find_duplicate_item(
    candidate: ExtractedIdea,
    existing: list[tuple[Path, ItemRecord]],
    threshold: float,
) -> tuple[Path, ItemRecord] | None:
    cand = normalize_idea(candidate.idea)
    for path, record in existing:
        ratio = SequenceMatcher(a=cand, b=normalize_idea(record.idea)).ratio()
        if ratio >= threshold:
            return path, record
    return None


def ensure_item(
    *,
    items_dir: Path,
    idea: ExtractedIdea,
    source_relpath: str,
    existing: list[tuple[Path, ItemRecord]],
    dedupe_threshold: float,
) -> tuple[Path, bool]:
    dup = find_duplicate_item(idea, existing, dedupe_threshold)
    now = datetime.now(timezone.utc).isoformat()

    if dup:
        path, rec = dup
        rec.sources = sorted(set(rec.sources + [source_relpath]))
        rec.tags = sorted(set(rec.tags + idea.tags + ["#type/item"]))
        rec.related_topics = sorted(
            set(rec.related_topics + idea.related_topics + idea.topic_suggestions)
        )
        rec.updated_at = now
        path.write_text(markdown_with_frontmatter(rec), encoding="utf-8")
        return path, False

    item_id = f"item-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S%f')}"
    record = ItemRecord(
        id=item_id,
        idea=idea.idea,
        sources=[source_relpath],
        tags=sorted(set(idea.tags + ["#type/item"])),
        confidence=idea.confidence,
        related_topics=sorted(set(idea.related_topics + idea.topic_suggestions)),
        updated_at=now,
    )
    filename = f"{slugify(idea.idea)}.md"
    target = items_dir / filename
    idx = 2
    while target.exists():
        target = items_dir / f"{slugify(idea.idea)}-{idx}.md"
        idx += 1
    target.write_text(markdown_with_frontmatter(record), encoding="utf-8")
    return target, True


def ensure_wiki_page(wiki_dir: Path, topic_name: str) -> tuple[Path, bool]:
    slug = slugify(topic_name)
    path = wiki_dir / f"{slug}.md"
    if path.exists():
        return path, False
    content = (
        f"# {topic_name}\n\n"
        "## Summary\nTBD\n\n"
        "## Key Points\n\n"
        "## Sources\n\n"
        "## Related\n"
    )
    path.write_text(content, encoding="utf-8")
    return path, True


def append_to_section(page_text: str, section: str, line: str) -> str:
    if line in page_text:
        return page_text
    anchor = f"## {section}\n"
    if anchor not in page_text:
        return page_text + f"\n{anchor}{line}\n"
    parts = page_text.split(anchor, 1)
    head, tail = parts[0], parts[1]
    return head + anchor + f"{line}\n" + tail


def update_wiki_with_item(
    *,
    wiki_path: Path,
    item_rel: str,
    source_rel: str,
    idea_text: str,
    related_topics: list[str],
) -> bool:
    before = wiki_path.read_text(encoding="utf-8", errors="ignore")
    after = before
    after = append_to_section(
        after, "Key Points", f"- {idea_text} ([[{item_rel[:-3]}]])"
    )
    after = append_to_section(after, "Sources", f"- [[{source_rel[:-3]}]]")
    wiki_dir = wiki_path.parent
    for t in related_topics[:5]:
        rel_slug = slugify(t)
        # Only link topics that already exist to avoid broken links.
        if (wiki_dir / f"{rel_slug}.md").exists():
            after = append_to_section(after, "Related", f"- [[{rel_slug}]]")

    if after != before:
        wiki_path.write_text(after, encoding="utf-8")
        return True
    return False

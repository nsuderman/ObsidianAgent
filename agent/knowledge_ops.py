from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .models import CompiledSource


def slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9\s-]", "", text).strip().lower()
    s = re.sub(r"\s+", "-", s)
    return s[:80] or "untitled"


def append_to_section(page_text: str, section: str, line: str) -> str:
    if line in page_text:
        return page_text
    anchor = f"## {section}\n"
    if anchor not in page_text:
        return page_text + f"\n{anchor}{line}\n"
    parts = page_text.split(anchor, 1)
    head, tail = parts[0], parts[1]
    return head + anchor + f"{line}\n" + tail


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
        "source_urls": compiled.source_urls,
        "tags": sorted(set(compiled.tags + ["#type/item", "#state/processed"])),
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
    content = (
        f"# {topic_name}\n\n"
        "## Summary\nTBD\n\n"
        "## Detailed Explanation\n\n"
        "## Key Points\n\n"
        "## Sources\n\n"
        "## Related\n"
    )
    path.write_text(content, encoding="utf-8")
    return path, True


def update_wiki_with_compiled_item(
    *,
    wiki_path: Path,
    item_rel: str,
    compiled: CompiledSource,
) -> bool:
    before = wiki_path.read_text(encoding="utf-8", errors="ignore")
    after = before

    if "## Summary\nTBD" in after:
        after = after.replace("## Summary\nTBD", f"## Summary\n{compiled.wiki_summary}")
    elif compiled.wiki_summary not in after:
        after = append_to_section(after, "Summary", compiled.wiki_summary)

    for p in compiled.wiki_key_points[:8]:
        point = p.strip()
        if point:
            after = append_to_section(
                after,
                "Key Points",
                f"- {point} ([[{item_rel[:-3]}]])",
            )

    after = append_to_section(after, "Sources", f"- [[{item_rel[:-3]}]]")

    wiki_dir = wiki_path.parent
    for t in compiled.related_topics[:8]:
        rel_slug = slugify(t)
        if (wiki_dir / f"{rel_slug}.md").exists():
            after = append_to_section(after, "Related", f"- [[{rel_slug}]]")

    if after != before:
        wiki_path.write_text(after, encoding="utf-8")
        return True
    return False

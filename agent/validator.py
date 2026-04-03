from __future__ import annotations

from pathlib import Path


def ensure_flat_directory(path: Path) -> list[str]:
    errors: list[str] = []
    for child in path.iterdir():
        if child.is_dir():
            errors.append(f"Nested folder not allowed: {child}")
    return errors


def basic_internal_link_check(
    wiki_dir: Path, items_dir: Path, raw_dir: Path
) -> list[str]:
    errors: list[str] = []
    all_targets = {p.stem for p in wiki_dir.glob("*.md")}
    all_targets |= {f"items/{p.stem}" for p in items_dir.glob("*.md")}

    for file in list(wiki_dir.glob("*.md")) + list(items_dir.glob("*.md")):
        text = file.read_text(encoding="utf-8", errors="ignore")
        parts = text.split("[[")
        for seg in parts[1:]:
            target = seg.split("]]", 1)[0].strip()
            if not target:
                continue
            # allow raw links and aliases
            clean = target.split("|")[0]
            if clean.startswith("raw/"):
                raw_target = raw_dir / f"{clean[4:]}.md"
                if not raw_target.exists():
                    errors.append(f"Broken raw link in {file.name}: [[{target}]]")
                continue
            if clean not in all_targets:
                # allow unresolved placeholder links
                if clean.endswith("?"):
                    continue
                errors.append(f"Possibly broken link in {file.name}: [[{target}]]")
    return errors

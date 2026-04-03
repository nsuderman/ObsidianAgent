from __future__ import annotations

import json
import logging
import os
import shutil
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

import typer

from .config import load_settings
from .git_ops import commit_and_push, has_changes, sync_repo
from .knowledge_ops import (
    ensure_item,
    ensure_wiki_page,
    load_items,
    update_wiki_with_item,
)
from .llm_tasks import extract_ideas
from .models import RunStats
from .repo_ops import (
    build_web_context,
    list_raw_files,
    load_state,
    read_text,
    save_state,
    sha256_text,
)
from .validator import basic_internal_link_check, ensure_flat_directory

app = typer.Typer(help="Obsidian knowledge agent")


def setup_logger(log_file: Path) -> logging.Logger:
    logger = logging.getLogger("obsidian-agent")
    logger.setLevel(logging.INFO)
    logger.handlers.clear()
    fh = logging.FileHandler(log_file)
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(fh)
    sh = logging.StreamHandler()
    sh.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    logger.addHandler(sh)
    return logger


@contextmanager
def file_lock(lock_path: Path):
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(lock_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        os.write(fd, str(os.getpid()).encode())
        yield
    finally:
        os.close(fd)
        if lock_path.exists():
            lock_path.unlink()


def _run_once(dry_run: bool = False) -> RunStats:
    settings = load_settings()
    agent_repo_root = Path(__file__).resolve().parents[1]
    runtime_outputs_dir = (
        agent_repo_root / ".sandbox" / "dry-run" if dry_run else settings.outputs_dir
    )
    sandbox_vault_dir = agent_repo_root / ".sandbox" / "dry-run" / "vault"
    runtime_items_dir = settings.items_dir
    runtime_wiki_dir = settings.wiki_dir

    if dry_run:
        if runtime_outputs_dir.exists():
            shutil.rmtree(runtime_outputs_dir)

        runtime_items_dir = sandbox_vault_dir / "items"
        runtime_wiki_dir = sandbox_vault_dir / "wiki"
        runtime_items_dir.mkdir(parents=True, exist_ok=True)
        runtime_wiki_dir.mkdir(parents=True, exist_ok=True)

        # Seed sandbox with current vault items/wiki so dry-run updates are realistic
        # and never modify vault files directly.
        for src in settings.items_dir.glob("*.md"):
            shutil.copy2(src, runtime_items_dir / src.name)
        for src in settings.wiki_dir.glob("*.md"):
            shutil.copy2(src, runtime_wiki_dir / src.name)

    (runtime_outputs_dir / "logs").mkdir(parents=True, exist_ok=True)
    (runtime_outputs_dir / "state").mkdir(parents=True, exist_ok=True)

    ts = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    log_file = runtime_outputs_dir / "logs" / f"run-{ts}.log"
    logger = setup_logger(log_file)
    stats = RunStats()

    lock_path = runtime_outputs_dir / "state" / ".agent.lock"
    try:
        with file_lock(lock_path):
            logger.info("Starting run (dry_run=%s)", dry_run)

            sync_repo(settings.obsidian_repo_path)
            logger.info("Git sync complete")

            raw_files = list_raw_files(settings.raw_dir)
            stats.raw_files_seen = len(raw_files)
            logger.info("Raw files found: %s", len(raw_files))

            state_path = runtime_outputs_dir / "state" / "processed_raw.json"
            state = load_state(state_path)
            new_state: dict[str, str] = dict(state)

            changed: list[Path] = []
            for p in raw_files:
                rel = p.relative_to(settings.obsidian_repo_path).as_posix()
                digest = sha256_text(read_text(p, settings.max_file_chars))
                if state.get(rel) != digest:
                    changed.append(p)
                    new_state[rel] = digest

            stats.raw_files_changed = len(changed)
            if not changed:
                logger.info("No changed raw files. Exiting.")
                return stats

            logger.info("Changed raw files: %s", len(changed))
            existing_items = load_items(runtime_items_dir)

            for src in changed:
                rel_source = src.relative_to(settings.obsidian_repo_path).as_posix()
                src_text = read_text(src, settings.max_file_chars)
                web_context = build_web_context(
                    src_text,
                    max_urls=settings.max_urls_per_source,
                    timeout_sec=settings.url_fetch_timeout_sec,
                    max_chars_per_url=settings.max_url_chars,
                )
                if web_context:
                    logger.info("Fetched URL context for %s", rel_source)
                extraction = extract_ideas(
                    base_url=settings.llm_base_url,
                    api_key=settings.llm_api_key,
                    model=settings.llm_model,
                    source_path=rel_source,
                    source_text=src_text,
                    web_context=web_context,
                )

                for idea in extraction.ideas:
                    item_path, created = ensure_item(
                        items_dir=runtime_items_dir,
                        idea=idea,
                        source_relpath=rel_source,
                        existing=existing_items,
                        dedupe_threshold=settings.dedupe_similarity,
                    )
                    # refresh in-memory index after write
                    existing_items = load_items(runtime_items_dir)

                    if created:
                        stats.items_created += 1
                    else:
                        stats.items_updated += 1

                    topic_name = (
                        idea.topic_suggestions[0]
                        if idea.topic_suggestions
                        else "inbox-topic"
                    ).strip()
                    wiki_path, wiki_created = ensure_wiki_page(
                        runtime_wiki_dir, topic_name
                    )
                    if wiki_created:
                        stats.wiki_pages_created += 1
                    changed_wiki = update_wiki_with_item(
                        wiki_path=wiki_path,
                        item_rel=(f"items/{item_path.name}"),
                        source_rel=rel_source,
                        idea_text=idea.idea,
                        related_topics=idea.related_topics,
                    )
                    if changed_wiki:
                        stats.wiki_pages_updated += 1

            # validations
            errors: list[str] = []
            errors += ensure_flat_directory(runtime_items_dir)
            errors += ensure_flat_directory(runtime_wiki_dir)
            errors += basic_internal_link_check(
                runtime_wiki_dir, runtime_items_dir, settings.raw_dir
            )
            if errors:
                stats.errors.extend(errors)
                for e in errors:
                    logger.error(e)
                raise RuntimeError("Validation failed; aborting commit.")

            save_state(state_path, new_state)
            logger.info("State file updated")

            if dry_run:
                logger.info("Dry run complete; wrote preview outputs to sandbox")
                return stats

            if has_changes(settings.obsidian_repo_path):
                message = (
                    "chore(agent): hourly raw/items→wiki refresh "
                    f"[{datetime.now().strftime('%Y-%m-%d %H:%M')}]"
                )
                stats.commit_hash = commit_and_push(
                    settings.obsidian_repo_path, message
                )
                logger.info("Committed and pushed: %s", stats.commit_hash)
            else:
                logger.info("No git changes to commit.")

            return stats

    except FileExistsError:
        stats.errors.append("Another run is already in progress (lock file exists).")
        return stats
    except Exception as exc:
        stats.errors.append(str(exc))
        return stats
    finally:
        report_path = runtime_outputs_dir / "logs" / f"run-{ts}.json"
        report_path.write_text(stats.model_dump_json(indent=2), encoding="utf-8")


@app.command("run-once")
def run_once(
    dry_run: bool = typer.Option(False, help="Run pipeline without commit/push"),
):
    """Run the agent once."""
    stats = _run_once(dry_run=dry_run)
    typer.echo(json.dumps(stats.model_dump(), indent=2))
    if stats.errors:
        raise typer.Exit(code=1)


if __name__ == "__main__":
    app()

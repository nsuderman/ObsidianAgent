# Obsidian Knowledge Agent (v1)

This repository contains an hourly automation agent that:

1. Pulls latest changes from GitHub
2. Treats the vault root as the processing queue (top-level dropped files are processed)
3. Detects URLs in raw notes and fetches web content for context
4. Compiles each source into a persistent, detailed item file in flat `items/`
5. Creates/updates broader flat `wiki/` topic pages from compiled items
6. Deletes processed queue files from the vault root on successful real runs
7. Validates links/layout and commits + pushes changes

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
cp .env.example .env
obsidian-agent run-once
```

## Environment

See `.env.example`.

Defaults target your local llama.cpp OpenAI-compatible endpoint:
- Base URL: `http://127.0.0.1:8011/v1`
- Model: `qwen3.5-27b-opus-4.6-distilled`

## Systemd timer

Copy files in `ops/systemd/` into `~/.config/systemd/user/` (or `/etc/systemd/system/`), then:

```bash
systemctl --user daemon-reload
systemctl --user enable --now obsidian-agent.timer
systemctl --user status obsidian-agent.timer
```

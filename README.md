# Obsidian Knowledge Agent

[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB.svg)](pyproject.toml)
[![LLM](https://img.shields.io/badge/LLM-Local%20llama.cpp-10b981.svg)](.env.example)
[![Automation](https://img.shields.io/badge/Runner-Systemd%20Timer-f59e0b.svg)](ops/systemd/obsidian-agent.timer)

![ObsidianAgent Banner](assets/banner.jpg)

## Pipeline Architecture

```mermaid
flowchart LR
  G["Git Pull Vault"] --> Q["Scan Queue (agent/run.py)"]
  Q --> W["Fetch URLs & Context"]
  W --> LLM["Local LLM Synthesis (agent/llm_tasks.py)"]
  LLM --> I["Compile items/ & wiki/ (agent/knowledge_ops.py)"]
  I --> V["Validate Links & Layout (agent/validator.py)"]
  V --> P["Commit & Push (agent/git_ops.py)"]
```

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
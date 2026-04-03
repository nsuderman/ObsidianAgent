from __future__ import annotations

import json
import re
from typing import Any

from openai import OpenAI

from .models import ExtractionResult


SYSTEM_PROMPT = """
You are a knowledge extraction assistant for an Obsidian vault.
Return STRICT JSON only.

Rules:
- Extract distinct, reusable ideas.
- Prefer durable insights over tiny details.
- Provide controlled tags using lowercase and namespaces where possible.
- Output must match schema:
  {
    "source_summary": "...",
    "ideas": [{
      "idea": "...",
      "tags": ["#domain/...", "#type/item"],
      "confidence": "high|medium|low",
      "related_topics": ["..."],
      "topic_suggestions": ["..."]
    }]
  }
""".strip()


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if not match:
        raise ValueError("No JSON object found in LLM response")
    return json.loads(match.group(0))


def extract_ideas(
    *,
    base_url: str,
    api_key: str,
    model: str,
    source_path: str,
    source_text: str,
    web_context: str = "",
) -> ExtractionResult:
    client = OpenAI(base_url=base_url, api_key=api_key)
    prompt = (
        f"Source path: {source_path}\n"
        f"Source text (possibly truncated):\n\n{source_text}\n\n"
        f"Fetched URL context (if any):\n\n{web_context or '[none]'}\n\n"
        "Return only JSON."
    )

    resp = client.chat.completions.create(
        model=model,
        temperature=0.1,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
    )
    content = resp.choices[0].message.content or "{}"
    payload = _extract_json(content)
    return ExtractionResult.model_validate(payload)

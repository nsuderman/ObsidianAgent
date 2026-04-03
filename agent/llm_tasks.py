from __future__ import annotations

import json
import re
from typing import Any

from openai import OpenAI

from .models import CompiledSource


SYSTEM_PROMPT = """
You are a senior research compiler for an Obsidian knowledge vault.
Return STRICT JSON only.

Rules:
- Build a robust persistent item from the source.
- The item should preserve core details, mechanisms, examples, and caveats.
- Use clear markdown sections and concrete language.
- Provide controlled tags using lowercase namespaces where possible.
- Output must match schema:
  {
    "title": "...",
    "item_markdown": "# ...\\n## Summary...",
    "wiki_summary": "...",
    "wiki_key_points": ["..."],
    "tags": ["#domain/...", "#type/item"],
    "confidence": "high|medium|low",
    "related_topics": ["..."],
    "topic_suggestions": ["..."],
    "source_urls": ["https://..."]
  }

item_markdown requirements:
- Include sections: Summary, Detailed Explanation, Mechanism, Evidence, Caveats, Related.
- Minimum ~300 words unless source is extremely short.
""".strip()


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if not match:
        raise ValueError("No JSON object found in LLM response")
    return json.loads(match.group(0))


def compile_source(
    *,
    base_url: str,
    api_key: str,
    model: str,
    source_path: str,
    source_text: str,
    web_context: str = "",
) -> CompiledSource:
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
    return CompiledSource.model_validate(payload)

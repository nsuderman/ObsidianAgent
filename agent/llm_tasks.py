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
- Provide controlled tags using lowercase namespaces.
- Output must match schema:
  {
    "title": "...",
    "item_markdown": "# ...\\n## Summary...",
    "wiki_summary": "...",
    "wiki_detailed_explanation": "...",
    "wiki_key_points": ["..."],
    "wiki_tags": ["#type/topic", "#domain/..."],
    "tags": ["#domain/...", "#type/item"],
    "confidence": "high|medium|low",
    "related_topics": ["..."],
    "topic_suggestions": ["..."],
    "source_urls": ["https://..."]
  }

item_markdown requirements:
- Include sections: Summary, Detailed Explanation, Mechanism, Evidence, Caveats, Related.
- Minimum ~600 words unless source is extremely short.

wiki requirements:
- wiki_summary should be concise (2-4 sentences).
- wiki_detailed_explanation should be substantive (150-300 words) and explanatory.
- Provide 4-8 concrete wiki_key_points.
- wiki_tags must include '#type/topic' and at least one '#domain/...'.
- topic_suggestions should be broad canonical topic names, not task/how-to titles.

tag requirements:
- tags and wiki_tags must be lowercase.
- Prefer namespaces: #type/*, #domain/*, #state/*, #confidence/*.
""".strip()

MIN_ITEM_WORDS = 600


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if not match:
        raise ValueError("No JSON object found in LLM response")
    return json.loads(match.group(0))


def _word_count(text: str) -> int:
    return len(re.findall(r"\b\w+\b", text or ""))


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
    base_prompt = (
        f"Source path: {source_path}\n"
        f"Source text (possibly truncated):\n\n{source_text}\n\n"
        f"Fetched URL context (if any):\n\n{web_context or '[none]'}\n\n"
        "Return only JSON."
    )

    last_result: CompiledSource | None = None
    for attempt in range(2):
        length_hint = (
            "Ensure item_markdown is at least 600 words with substantive detail."
            if attempt == 1
            else ""
        )
        prompt = f"{base_prompt}\n{length_hint}".strip()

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
        payload.setdefault("wiki_detailed_explanation", payload.get("wiki_summary", ""))
        payload.setdefault("wiki_tags", payload.get("tags", []))
        payload.setdefault("wiki_key_points", [])
        result = CompiledSource.model_validate(payload)
        last_result = result
        if _word_count(result.item_markdown) >= MIN_ITEM_WORDS:
            return result

    return (
        last_result
        if last_result is not None
        else CompiledSource(
            title="Untitled",
            item_markdown="## Summary\nInsufficient output from model.",
            wiki_summary="Insufficient output from model.",
            wiki_detailed_explanation="Insufficient output from model.",
            wiki_key_points=[],
            wiki_tags=["#type/topic", "#domain/ai"],
            tags=["#type/item", "#domain/ai"],
            confidence="low",
            related_topics=[],
            topic_suggestions=[],
            source_urls=[],
        )
    )

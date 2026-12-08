"""OpenAI-compatible LLM call for tone generation."""
from __future__ import annotations

import json
import os
import re
import uuid
from pathlib import Path

import httpx

import renderer

PROMPT_DIR_CANDIDATES = [
    Path(__file__).resolve().parent / "prompt",
    Path(__file__).resolve().parent.parent / "prompt",
]


def prompt_dir() -> Path:
    for candidate in PROMPT_DIR_CANDIDATES:
        if candidate.is_dir():
            return candidate
    return PROMPT_DIR_CANDIDATES[-1]


def _read_prompt(name: str) -> str:
    path = prompt_dir() / name
    if path.exists():
        return path.read_text(encoding="utf-8")
    return ""


def build_system_prompt() -> str:
    parts = [_read_prompt("system_prompt.txt"), _read_prompt("TONES.md")]
    catalog_json = json.dumps(renderer.catalog_payload(), separators=(",", ":"))
    parts.append("CATALOG:\n" + catalog_json)
    return "\n\n".join(p for p in parts if p)


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\n?", "", text)
        text = re.sub(r"\n?```$", "", text)
    return text.strip()


def _base_url() -> str:
    return os.getenv("LLM_BASE_URL", "").rstrip("/")


def _api_key() -> str:
    return os.getenv("LLM_API_KEY", "")


async def generate(prompt: str, base_tone=None, model: str | None = None, youtube=None) -> dict:
    """Return a validated tone dict. Raises on any failure."""
    api_key = _api_key()
    if not api_key:
        raise RuntimeError("LLM_API_KEY empty")

    if model is None:
        model = os.getenv("LLM_MODEL", "beam-contributor")

    system = build_system_prompt()
    user = prompt or ""
    if youtube:
        user += (
            "\n\nYouTube referansi: "
            + str(youtube.get("title", ""))
            + " — "
            + str(youtube.get("author", ""))
            + "\nBu videodaki sarkiye/tona yakin bir MG-101 spec'i uret. "
            + "Emin degilsen tarzina en yakin amfiyi sec."
        )
    if base_tone is not None:
        user += "\n\nBase tone JSON:\n" + json.dumps(base_tone)
    user += "\n\nReturn JSON only."

    url = _base_url() + "/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "User-Agent": "mg101-tone-lab/1.0",
        "x-opencode-session": str(uuid.uuid4()),
        "Content-Type": "application/json",
    }

    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]

    async with httpx.AsyncClient(timeout=90) as client:
        resp = await client.post(url, json={"model": model, "messages": messages}, headers=headers)
        resp.raise_for_status()
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        content = _strip_fences(content)
        try:
            tone = json.loads(content)
            renderer.validate_tone(tone)
            return tone
        except Exception as first_err:
            # retry once with validation error
            retry_messages = messages + [
                {"role": "assistant", "content": content},
                {"role": "user", "content": f"Validation error: {first_err}. Return corrected JSON only."},
            ]
            resp2 = await client.post(url, json={"model": model, "messages": retry_messages}, headers=headers)
            resp2.raise_for_status()
            data2 = resp2.json()
            content2 = _strip_fences(data2["choices"][0]["message"]["content"])
            tone2 = json.loads(content2)
            renderer.validate_tone(tone2)
            return tone2


# Aliases for compatibility with different callers/tests
generate_tone = generate
call_llm = generate
complete = generate


async def analyze_and_generate(prompt, analyses, dsp=None, youtube=None, base_tone=None, model=None):
    """Dinleme analizi + DSP bağlamıyla spec üretir; (tone, analysis) döner."""
    analysis = analyses[0] if analyses else {}
    extra = "\n\nDinleme analizi (JSON):\n" + json.dumps(
        {"analysis": analysis, "dsp": dsp or {}}, ensure_ascii=False, default=str
    )
    tone = await generate((prompt or "") + extra, base_tone=base_tone, model=model, youtube=youtube)
    return tone, analysis

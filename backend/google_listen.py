"""Google Gemini ile ses dinleme analizi (doğrudan API).

Anahtar yalnız GOOGLE_API_KEY ortam değişkeninden okunur; yoksa net hata.
"""
from __future__ import annotations

import base64
import json
import os
import time
from pathlib import Path

import httpx

_sleep = time.sleep

ANALYSIS_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "instruments": {"type": "ARRAY", "items": {"type": "STRING"}},
        "playing": {"type": "STRING", "enum": ["clean", "crunch", "lead", "mixed"]},
        "gain_character": {"type": "STRING", "enum": ["low", "medium", "high"]},
        "effects": {
            "type": "OBJECT",
            "properties": {
                "delay": {"type": "BOOLEAN"},
                "reverb": {"type": "STRING", "enum": ["none", "room", "hall", "plate", "spring", "unknown"]},
                "mod": {"type": "BOOLEAN"},
            },
            "required": ["delay", "reverb", "mod"],
        },
        "tempo_feel": {"type": "STRING"},
        "bpm_estimate": {"type": "INTEGER"},
        "confidence": {"type": "NUMBER"},
        "summary": {"type": "STRING"},
    },
    "required": ["instruments", "playing", "gain_character", "summary", "confidence"],
}

_PROMPT = (
    "Bu ses kaydini dinle ve yalnizca DUYDUKLARINI, gitar tonu acisindan tarif et: "
    "hangi enstrumanlar var, calis temiz mi kirli mi, gain ne kadar, delay/reverb/mod "
    "duyuluyor mu, tempo hissi nasil. Emin olmadigin yerde confidence alanini dusuk tut; "
    "tahmin uydurma. Sarki adini veya sanatciyi bilmeye calisma, sadece sesi tarif et."
)


class GoogleListenError(RuntimeError):
    pass


def _api_key() -> str:
    key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not key:
        raise GoogleListenError("GOOGLE_API_KEY tanimli degil")
    return key


def _model() -> str:
    return os.getenv("GOOGLE_LISTEN_MODEL", "gemini-3.5-flash").strip() or "gemini-3.5-flash"


def analyze(wav_path, context: dict | None = None) -> dict:
    key = _api_key()
    data_b64 = base64.b64encode(Path(wav_path).read_bytes()).decode()
    ctx = context or {}
    hint = ""
    if ctx.get("title"):
        hint = f"\nKaynak: {ctx['title']}"
    body = {
        "contents": [{"parts": [
            {"text": _PROMPT + hint},
            {"inline_data": {"mime_type": "audio/wav", "data": data_b64}},
        ]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseSchema": ANALYSIS_SCHEMA,
            "temperature": 0.2,
        },
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{_model()}:generateContent"
    headers = {"Content-Type": "application/json", "x-goog-api-key": key}

    resp = None
    for attempt in (1, 2, 3):
        try:
            resp = httpx.post(url, json=body, headers=headers, timeout=240)
        except httpx.HTTPError as exc:
            if attempt == 3:
                raise GoogleListenError(f"Google API'ye ulasilamadi: {exc}") from exc
            _sleep(20 * attempt)
            continue
        if resp.status_code in (429, 503) and attempt < 3:
            _sleep(20 * attempt)
            continue
        break
    if resp is None or resp.status_code != 200:
        msg = (resp.text[:300] if resp is not None else "yanit yok")
        raise GoogleListenError(f"Google API hata ({getattr(resp, 'status_code', '?')}): {msg}")

    try:
        payload = resp.json()
        parts = (((payload.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
        text = "".join(str(p.get("text", "")) for p in parts if isinstance(p, dict))
        result = json.loads(text)
    except Exception as exc:
        raise GoogleListenError(f"analiz yaniti cozulemedi: {exc}") from exc
    if not isinstance(result, dict) or result.get("playing") not in ("clean", "crunch", "lead", "mixed"):
        raise GoogleListenError("analiz yaniti semaya uymuyor")
    if not result.get("bpm_estimate"):
        result["bpm_estimate"] = None
    usage = payload.get("usageMetadata")
    if isinstance(usage, dict):
        result["usage"] = usage
    return result

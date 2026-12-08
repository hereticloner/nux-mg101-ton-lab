"""Google Gemini ile ses dinleme analizi (doğrudan API).

Anahtar yalnız GOOGLE_API_KEY ortam değişkeninden okunur; yoksa net hata.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import time
from pathlib import Path

import httpx

import db as dbmod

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

_ROLE_FOCUS = {
    "lead": "\nOdak: bu araliktaki LEAD (solo/melodi) gitarini tarif et; ritim gitarini ve diger enstrumanlari yok say.",
    "rhythm": "\nOdak: bu araliktaki RITIM gitarini tarif et; lead/solo gitari yok say.",
}


class GoogleListenError(RuntimeError):
    pass


def _api_key() -> str:
    key = os.getenv("GOOGLE_API_KEY", "").strip()
    if not key:
        raise GoogleListenError("GOOGLE_API_KEY tanimli degil")
    return key


def _model() -> str:
    return os.getenv("GOOGLE_LISTEN_MODEL", "gemini-3.5-flash").strip() or "gemini-3.5-flash"


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, "") or default)
    except ValueError:
        return default


def _cache_path(model: str, role: str, wav_bytes: bytes) -> Path:
    h = hashlib.sha256(model.encode() + b"|" + role.encode() + b"|" + wav_bytes).hexdigest()
    return dbmod.data_dir() / "listen-cache" / f"{h}.json"


def _guard() -> None:
    """Gunluk tavan + cagrilar arasi aralik (kota korumasi)."""
    try:
        today = time.strftime("%Y-%m-%d", time.gmtime())
        date_s = dbmod.get_setting("listen_date", "")
        count = int(dbmod.get_setting("listen_count", "0") or 0) if date_s == today else 0
        last = float(dbmod.get_setting("listen_last_ts", "0") or 0)
    except Exception:  # noqa: BLE001 - db yoksa koruma atlanir, uretimde her zaman var
        return
    cap = _env_int("GOOGLE_LISTEN_DAILY_CAP", 60)
    if cap > 0 and count >= cap:
        raise GoogleListenError("gunluk dinleme kotasi doldu")
    interval = _env_int("GOOGLE_LISTEN_MIN_INTERVAL_SEC", 15)
    wait = interval - (time.time() - last)
    if wait > 0:
        _sleep(wait)


def _record_call() -> None:
    try:
        today = time.strftime("%Y-%m-%d", time.gmtime())
        date_s = dbmod.get_setting("listen_date", "")
        count = int(dbmod.get_setting("listen_count", "0") or 0) if date_s == today else 0
        dbmod.set_setting("listen_date", today)
        dbmod.set_setting("listen_count", str(count + 1))
        dbmod.set_setting("listen_last_ts", str(time.time()))
    except Exception:  # noqa: BLE001
        pass


def analyze(wav_path, context: dict | None = None) -> dict:
    key = _api_key()
    wav_bytes = Path(wav_path).read_bytes()
    data_b64 = base64.b64encode(wav_bytes).decode()
    ctx = context or {}
    role = str(ctx.get("role") or "auto")
    cache_file = _cache_path(_model(), role, wav_bytes)
    try:
        if cache_file.exists():
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            cached["cached"] = True
            return cached
    except Exception:  # noqa: BLE001 - bozuk cache yok sayilir
        pass
    _guard()
    hint = ""
    if ctx.get("title"):
        hint = f"\nKaynak: {ctx['title']}"
    body = {
        "contents": [{"parts": [
            {"text": _PROMPT + hint + _ROLE_FOCUS.get(role, "")},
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
    _record_call()
    try:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps(result), encoding="utf-8")
    except Exception:  # noqa: BLE001 - cache best-effort
        pass
    return result

"""google_listen testleri: istek biçimi, anahtar kapısı, 503 retry."""
import base64
import json
import wave
from pathlib import Path

import pytest

import google_listen


class FakeResp:
    def __init__(self, status_code, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload or {}
        self.text = text or json.dumps(self._payload)

    def json(self):
        return self._payload


def _ok_payload():
    analysis = {
        "instruments": ["elektro gitar"],
        "playing": "crunch",
        "gain_character": "medium",
        "effects": {"delay": False, "reverb": "room", "mod": False},
        "tempo_feel": "orta tempo",
        "bpm_estimate": 120,
        "confidence": 0.8,
        "summary": "kirli ritim gitari",
    }
    return {
        "candidates": [{"content": {"parts": [{"text": json.dumps(analysis)}]}}],
        "usageMetadata": {"promptTokenCount": 100, "totalTokenCount": 200},
    }


def _wav(tmp_path):
    p = tmp_path / "seg.wav"
    with wave.open(str(p), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"\x00\x00" * 1600)
    return p


def test_analyze_builds_inline_audio_request(tmp_path, monkeypatch):
    captured = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        return FakeResp(200, _ok_payload())

    monkeypatch.setattr(google_listen.httpx, "post", fake_post)
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    out = google_listen.analyze(_wav(tmp_path), {"title": "X"})
    part = captured["json"]["contents"][0]["parts"][1]
    assert part["inline_data"]["mime_type"] == "audio/wav"
    # base64 gercekten wav verisi tasir
    raw = base64.b64decode(part["inline_data"]["data"])
    assert raw[:4] == b"RIFF"
    assert captured["json"]["generationConfig"]["responseMimeType"] == "application/json"
    assert "responseSchema" in captured["json"]["generationConfig"]
    assert captured["headers"]["x-goog-api-key"] == "test-key"
    assert out["playing"] == "crunch"
    assert out["usage"]["totalTokenCount"] == 200


def test_missing_key_fails_loud(tmp_path, monkeypatch):
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    with pytest.raises(google_listen.GoogleListenError):
        google_listen.analyze(_wav(tmp_path), {})


def test_429_retried_once(tmp_path, monkeypatch):
    calls = {"n": 0}

    def flaky_post(url, json=None, headers=None, timeout=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return FakeResp(429, {"error": {"message": "quota"}})
        return FakeResp(200, _ok_payload())

    monkeypatch.setattr(google_listen.httpx, "post", flaky_post)
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    monkeypatch.setattr(google_listen, "_sleep", lambda s: None)
    out = google_listen.analyze(_wav(tmp_path), {})
    assert calls["n"] == 2
    assert out["playing"] == "crunch"


def test_503_retried_once(tmp_path, monkeypatch):
    calls = {"n": 0}

    def flaky_post(url, json=None, headers=None, timeout=None):
        calls["n"] += 1
        if calls["n"] == 1:
            return FakeResp(503, {"error": {"message": "high demand"}})
        return FakeResp(200, _ok_payload())

    monkeypatch.setattr(google_listen.httpx, "post", flaky_post)
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    monkeypatch.setattr(google_listen, "_sleep", lambda s: None)
    out = google_listen.analyze(_wav(tmp_path), {})
    assert calls["n"] == 2
    assert out["playing"] == "crunch"

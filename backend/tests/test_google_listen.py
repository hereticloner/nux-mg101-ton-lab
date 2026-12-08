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
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    import db as _dbmod; _dbmod.init_db()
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
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    import db as _dbmod; _dbmod.init_db()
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
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    import db as _dbmod; _dbmod.init_db()
    monkeypatch.setattr(google_listen, "_sleep", lambda s: None)
    out = google_listen.analyze(_wav(tmp_path), {})
    assert calls["n"] == 2
    assert out["playing"] == "crunch"


def _init_db(tmp_path, monkeypatch, **env):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    import db as dbmod
    dbmod.init_db()


def test_role_focus_in_prompt(tmp_path, monkeypatch):
    _init_db(tmp_path, monkeypatch, GOOGLE_LISTEN_MIN_INTERVAL_SEC="0")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    captured = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        captured["json"] = json
        return FakeResp(200, _ok_payload())

    monkeypatch.setattr(google_listen.httpx, "post", fake_post)
    monkeypatch.setattr(google_listen, "_sleep", lambda s: None)
    google_listen.analyze(_wav(tmp_path), {"role": "lead"})
    text = captured["json"]["contents"][0]["parts"][0]["text"]
    assert "LEAD" in text


def test_daily_cap_blocks_further_calls(tmp_path, monkeypatch):
    _init_db(tmp_path, monkeypatch, GOOGLE_LISTEN_DAILY_CAP="1", GOOGLE_LISTEN_MIN_INTERVAL_SEC="0")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    import db as _dbmod; _dbmod.init_db()
    monkeypatch.setattr(google_listen.httpx, "post", lambda *a, **k: FakeResp(200, _ok_payload()))
    monkeypatch.setattr(google_listen, "_sleep", lambda s: None)
    first = _wav(tmp_path)
    google_listen.analyze(first, {})
    second = tmp_path / "seg2.wav"
    second.write_bytes(first.read_bytes()[:-4] + b"\x01\x00\x00\x00")
    with pytest.raises(google_listen.GoogleListenError) as ei:
        google_listen.analyze(second, {})
    assert "kota" in str(ei.value)


def test_cache_hit_skips_api(tmp_path, monkeypatch):
    _init_db(tmp_path, monkeypatch, GOOGLE_LISTEN_MIN_INTERVAL_SEC="0")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    import db as _dbmod; _dbmod.init_db()
    calls = {"n": 0}

    def counting_post(url, json=None, headers=None, timeout=None):
        calls["n"] += 1
        return FakeResp(200, _ok_payload())

    monkeypatch.setattr(google_listen.httpx, "post", counting_post)
    monkeypatch.setattr(google_listen, "_sleep", lambda s: None)
    wav = _wav(tmp_path)
    google_listen.analyze(wav, {"role": "lead"})
    out2 = google_listen.analyze(wav, {"role": "lead"})
    assert calls["n"] == 1
    assert out2.get("cached") is True


def test_min_interval_waits(tmp_path, monkeypatch):
    _init_db(tmp_path, monkeypatch, GOOGLE_LISTEN_MIN_INTERVAL_SEC="5", GOOGLE_LISTEN_DAILY_CAP="1000")
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    import db as _dbmod; _dbmod.init_db()
    import time as _time
    import db as dbmod
    dbmod.set_setting("listen_last_ts", str(_time.time()))
    sleeps = []
    monkeypatch.setattr(google_listen, "_sleep", lambda s: sleeps.append(s))
    monkeypatch.setattr(google_listen.httpx, "post", lambda *a, **k: FakeResp(200, _ok_payload()))
    google_listen.analyze(_wav(tmp_path), {})
    assert sleeps and sleeps[0] >= 3

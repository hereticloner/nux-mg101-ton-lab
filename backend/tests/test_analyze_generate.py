"""İki turlu üretim testleri: dinleme analizi spec'e girer, hata fallback'e düşer."""
import io
import math
import struct
import wave

import pytest
from fastapi.testclient import TestClient

import app as appmod
import google_listen
import recipes


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("APP_USERNAME", "testuser")
    monkeypatch.setenv("APP_PASSWORD", "testpass")
    monkeypatch.setenv("LLM_API_KEY", "")
    with TestClient(appmod.app) as c:
        yield c


AUTH = ("testuser", "testpass")


def _wav_bytes(seconds=2, freq=440):
    buf = io.BytesIO()
    sr = 16000
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b"".join(
            struct.pack("<h", int(0.2 * 32767 * math.sin(2 * math.pi * freq * i / sr)))
            for i in range(sr * seconds)
        ))
    return buf.getvalue()


def _patch_generate(monkeypatch, captured):
    async def fake_generate(prompt, base_tone=None, model=None, youtube=None):
        captured["prompt"] = prompt
        return recipes.fallback_tone("metal")
    monkeypatch.setattr(appmod.llm, "generate", fake_generate)


def test_two_stage_uses_listen_analysis(client, monkeypatch):
    captured = {}
    _patch_generate(monkeypatch, captured)

    def fake_analyze(wav_path, context=None):
        return {
            "instruments": ["elektro gitar"],
            "playing": "crunch",
            "gain_character": "high",
            "effects": {"delay": True, "reverb": "plate", "mod": False},
            "tempo_feel": "hizli",
            "bpm_estimate": 140,
            "confidence": 0.9,
            "summary": "ISARET_SOZCUk kirli rif",
        }
    monkeypatch.setattr(appmod.google_listen, "analyze", fake_analyze)

    r = client.post(
        "/api/analyze",
        files={"file": ("tone.wav", _wav_bytes(), "audio/wav")},
        data={"prompt": "metal rif"},
        auth=AUTH,
    )
    assert r.status_code == 202
    body = client.get(f"/api/jobs/{r.json()['job_id']}", auth=AUTH).json()
    assert body["status"] == "done"
    assert body["result"]["analysis"]["playing"] == "crunch"
    assert "ISARET_SOZCUk" in captured["prompt"]
    assert body["result"]["tone"]["blocks"]["amp"]["model"]


def test_role_reaches_spec_prompt(monkeypatch):
    import asyncio
    captured = {}

    async def fake_generate(prompt, base_tone=None, model=None, youtube=None):
        captured["prompt"] = prompt
        return recipes.fallback_tone("metal")

    monkeypatch.setattr(appmod.llm, "generate", fake_generate)
    tone, analysis = asyncio.run(appmod.llm.analyze_and_generate(
        "", [{"playing": "lead", "role": "lead", "summary": "x"}], [], None, None, None))
    assert '"role": "lead"' in captured["prompt"]


def test_llm_failure_falls_back_to_recipe(client, monkeypatch):
    async def boom_generate(prompt, base_tone=None, model=None, youtube=None):
        raise RuntimeError("LLM_API_KEY empty")
    monkeypatch.setattr(appmod.llm, "generate", boom_generate)
    monkeypatch.setattr(appmod.google_listen, "analyze", lambda wav, ctx=None: {
        "instruments": ["gitar"], "playing": "crunch", "gain_character": "high",
        "effects": {"delay": False, "reverb": "room", "mod": False},
        "tempo_feel": "hizli", "bpm_estimate": 140, "confidence": 0.9,
        "summary": "kirli rif",
    })

    r = client.post(
        "/api/analyze",
        files={"file": ("tone.wav", _wav_bytes(), "audio/wav")},
        data={"prompt": "metal rif"},
        auth=AUTH,
    )
    assert r.status_code == 202
    body = client.get(f"/api/jobs/{r.json()['job_id']}", auth=AUTH).json()
    assert body["status"] == "done"
    assert "hazir tarif" in (body["result"].get("warning") or "")
    assert body["result"]["tone"]["blocks"]["amp"]["model"]


def test_listen_failure_falls_back_with_warning(client, monkeypatch):
    captured = {}
    _patch_generate(monkeypatch, captured)

    def boom(*a, **k):
        raise google_listen.GoogleListenError("503 kapasite")
    monkeypatch.setattr(appmod.google_listen, "analyze", boom)

    r = client.post(
        "/api/analyze",
        files={"file": ("tone.wav", _wav_bytes(), "audio/wav")},
        data={"prompt": "metal rif"},
        auth=AUTH,
    )
    assert r.status_code == 202
    body = client.get(f"/api/jobs/{r.json()['job_id']}", auth=AUTH).json()
    assert body["status"] == "done"
    assert "dinleme" in (body["result"].get("warning") or "")
    assert body["result"]["tone"]["blocks"]["amp"]["model"]
    assert body["result"]["analysis"] is None

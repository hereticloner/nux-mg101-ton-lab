"""Job API testleri: /api/analyze + /api/jobs/{id}."""
import io
import math
import wave

import pytest
from fastapi.testclient import TestClient

import app as appmod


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
        import struct
        frames = b"".join(
            struct.pack("<h", int(0.2 * 32767 * math.sin(2 * math.pi * freq * i / sr)))
            for i in range(sr * seconds)
        )
        w.writeframes(frames)
    return buf.getvalue()


def test_analyze_file_creates_job_and_completes(client, monkeypatch):
    async def fake_generate(prompt, base_tone=None, model=None, youtube=None):
        import recipes
        return recipes.fallback_tone("metal")
    monkeypatch.setattr(appmod.llm, "generate", fake_generate)
    monkeypatch.setattr(appmod.google_listen, "analyze", lambda wav, ctx=None: {
        "instruments": ["gitar"], "playing": "clean", "gain_character": "low",
        "effects": {"delay": False, "reverb": "room", "mod": False},
        "tempo_feel": "yavas", "bpm_estimate": 100, "confidence": 0.9,
        "summary": "test analizi",
    })
    data = _wav_bytes()
    r = client.post(
        "/api/analyze",
        files={"file": ("tone.wav", data, "audio/wav")},
        auth=AUTH,
    )
    assert r.status_code == 202
    job_id = r.json()["job_id"]
    job = client.get(f"/api/jobs/{job_id}", auth=AUTH)
    assert job.status_code == 200
    body = job.json()
    assert body["status"] == "done"
    assert body["result"]["features"], "DSP ozellikleri dolu olmali"
    assert body["result"]["segments"]


def test_analyze_garbage_file_reports_error(client):
    r = client.post(
        "/api/analyze",
        files={"file": ("broken.wav", b"not a wav at all", "audio/wav")},
        auth=AUTH,
    )
    assert r.status_code == 202
    job_id = r.json()["job_id"]
    body = client.get(f"/api/jobs/{job_id}", auth=AUTH).json()
    assert body["status"] == "error"
    assert body["error"]


def test_analyze_requires_source(client):
    r = client.post("/api/analyze", json={}, auth=AUTH)
    assert r.status_code == 400


def test_job_not_found(client):
    r = client.get("/api/jobs/yok-boyle-bir-is", auth=AUTH)
    assert r.status_code == 404

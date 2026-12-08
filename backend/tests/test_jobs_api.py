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


def _stub_pipeline(monkeypatch):
    async def fake_generate(prompt, base_tone=None, model=None, youtube=None):
        import recipes
        return recipes.fallback_tone("metal")
    monkeypatch.setattr(appmod.llm, "generate", fake_generate)
    captured = {}

    def fake_analyze(wav, ctx=None):
        captured["ctx"] = ctx or {}
        return {
            "instruments": ["gitar"], "playing": "crunch", "gain_character": "high",
            "effects": {"delay": True, "reverb": "plate", "mod": False},
            "tempo_feel": "hizli", "bpm_estimate": 140, "confidence": 0.9,
            "summary": "test analizi",
        }
    monkeypatch.setattr(appmod.google_listen, "analyze", fake_analyze)
    return captured


def test_peaks_and_audio_endpoints(client, monkeypatch):
    _stub_pipeline(monkeypatch)
    r = client.post("/api/analyze", files={"file": ("tone.wav", _wav_bytes(), "audio/wav")}, auth=AUTH)
    job_id = r.json()["job_id"]
    peaks = client.get(f"/api/jobs/{job_id}/peaks", auth=AUTH)
    assert peaks.status_code == 200
    assert peaks.json()["peaks"]
    audio = client.get(f"/api/jobs/{job_id}/audio", auth=AUTH)
    assert audio.status_code == 200
    assert len(audio.content) > 1000


def test_section_job_uses_role_and_range(client, monkeypatch):
    captured = _stub_pipeline(monkeypatch)
    r1 = client.post("/api/analyze", files={"file": ("tone.wav", _wav_bytes(seconds=10), "audio/wav")}, auth=AUTH)
    src_job = r1.json()["job_id"]
    assert client.get(f"/api/jobs/{src_job}", auth=AUTH).json()["status"] == "done"
    r2 = client.post(
        "/api/analyze",
        json={"source_job_id": src_job, "start_sec": 1, "duration_sec": 3, "role": "lead"},
        auth=AUTH,
    )
    assert r2.status_code == 202
    body = client.get(f"/api/jobs/{r2.json()['job_id']}", auth=AUTH).json()
    assert body["status"] == "done", body.get("error")
    assert body["result"]["role"] == "lead"
    assert body["result"]["section"]["start_sec"] == 1
    assert captured["ctx"].get("role") == "lead"

"""Render job API testleri."""
import wave

import pytest
from fastapi.testclient import TestClient

import app as appmod
import jobs as jobs_mod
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


@pytest.fixture
def stub_render(monkeypatch):
    calls = {"n": 0}

    def fake_render(spec, di_path, out_path, workdir):
        calls["n"] += 1
        with wave.open(str(out_path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(48000)
            w.writeframes(b"\x00\x10" * 4800)
        return {"duration_sec": 0.1, "peak_db": -6.0, "rms_db": -12.0}

    monkeypatch.setattr(appmod.render_engine, "render_wav", fake_render)
    return calls


def _tone():
    return recipes.fallback_tone("metal")


def test_render_job_completes_and_audio_serves(client, stub_render):
    r = client.post("/api/render-audio", json={"tone": _tone(), "di_key": "clean"}, auth=AUTH)
    assert r.status_code == 202
    job_id = r.json()["job_id"]
    body = client.get(f"/api/jobs/{job_id}", auth=AUTH).json()
    assert body["status"] == "done", body.get("error")
    assert body["result"]["metrics"]["peak_db"] == -6.0
    audio = client.get(f"/api/renders/{job_id}/audio", auth=AUTH)
    assert audio.status_code == 200
    assert len(audio.content) > 100


def test_render_cache_hit_skips_second_render(client, stub_render):
    r1 = client.post("/api/render-audio", json={"tone": _tone(), "di_key": "crunch"}, auth=AUTH)
    client.get(f"/api/jobs/{r1.json()['job_id']}", auth=AUTH)
    r2 = client.post("/api/render-audio", json={"tone": _tone(), "di_key": "crunch"}, auth=AUTH)
    body2 = client.get(f"/api/jobs/{r2.json()['job_id']}", auth=AUTH).json()
    assert body2["status"] == "done"
    assert body2["result"].get("cached") is True
    assert stub_render["n"] == 1


def test_render_invalid_tone_400(client, stub_render):
    r = client.post("/api/render-audio", json={"tone": {}, "di_key": "clean"}, auth=AUTH)
    assert r.status_code == 400


def test_render_section_mode(client, stub_render, tmp_path):
    src = tmp_path / "src.wav"
    with wave.open(str(src), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes(b"\x00\x10" * 48000)
    src_job = jobs_mod.create("analyze", {"source_path": str(src)})
    jobs_mod.patch(src_job, status="done")
    r = client.post(
        "/api/render-audio",
        json={"tone": _tone(), "source_job_id": src_job, "start_sec": 0, "duration_sec": 1},
        auth=AUTH,
    )
    assert r.status_code == 202
    body = client.get(f"/api/jobs/{r.json()['job_id']}", auth=AUTH).json()
    assert body["status"] == "done", body.get("error")

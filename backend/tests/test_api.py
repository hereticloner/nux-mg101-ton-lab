import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app as appmod


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("APP_USERNAME", "testuser")
    monkeypatch.setenv("APP_PASSWORD", "testpass")
    monkeypatch.setenv("LLM_API_KEY", "")
    # reset module-level? app reads env dynamically
    with TestClient(appmod.app) as c:
        yield c


AUTH = ("testuser", "testpass")


def test_health_no_auth(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["llm"] is False


def test_catalog_requires_auth(client):
    r = client.get("/api/catalog")
    assert r.status_code == 401
    r2 = client.get("/api/catalog", auth=AUTH)
    assert r2.status_code == 200
    assert "blocks" in r2.json()
    assert "chain" in r2.json()


def test_worklet_asset_no_auth(client):
    # AudioWorklet module fetches do not send Basic auth credentials.
    r = client.get("/assets/nam-worklet-test.js")
    assert r.status_code != 401


def test_recipes(client):
    r = client.get("/api/recipes", auth=AUTH)
    assert r.status_code == 200
    recipes = r.json()["recipes"]
    assert len(recipes) >= 5


def test_render_8402(client):
    # get a recipe tone
    r = client.get("/api/recipes", auth=AUTH)
    tone = r.json()["recipes"][0]["tone"]
    resp = client.post("/api/render", json={"tone": tone}, auth=AUTH)
    assert resp.status_code == 200
    assert len(resp.content) == 8402
    assert resp.headers["content-type"].startswith("application/octet-stream")


def test_tones_crud(client):
    r = client.get("/api/recipes", auth=AUTH)
    tone = r.json()["recipes"][0]["tone"]
    # create
    created = client.post("/api/tones", json={"tone": tone}, auth=AUTH)
    assert created.status_code == 200
    tid = created.json()["id"]
    # list
    listed = client.get("/api/tones", auth=AUTH).json()["tones"]
    assert any(t["id"] == tid for t in listed)
    # get
    got = client.get(f"/api/tones/{tid}", auth=AUTH)
    assert got.status_code == 200
    assert got.json()["tone"]["name"] == tone["name"]
    # update
    tone2 = dict(tone)
    tone2["name"] = "UPDATED TONE"
    upd = client.put(f"/api/tones/{tid}", json={"tone": tone2}, auth=AUTH)
    assert upd.status_code == 200
    assert upd.json()["name"] == "UPDATED TONE"
    # delete
    dele = client.delete(f"/api/tones/{tid}", auth=AUTH)
    assert dele.status_code == 200
    assert dele.json()["ok"] is True
    assert client.get(f"/api/tones/{tid}", auth=AUTH).status_code == 404


def test_template_upload(client):
    data = b"\x00" * 8402
    files = {"file": ("t.mg101patch", data, "application/octet-stream")}
    r = client.post("/api/template", files=files, auth=AUTH)
    assert r.status_code == 200
    # settings reflect
    s = client.get("/api/settings", auth=AUTH).json()
    assert s["template"]["present"] is True
    assert s["template"]["size"] == 8402
    # render in template mode works
    rr = client.get("/api/recipes", auth=AUTH)
    tone = rr.json()["recipes"][0]["tone"]
    resp = client.post("/api/render", json={"tone": tone, "mode": "template"}, auth=AUTH)
    assert resp.status_code == 200
    assert len(resp.content) == 8402
    # delete template
    d = client.delete("/api/template", auth=AUTH)
    assert d.status_code == 200
    s2 = client.get("/api/settings", auth=AUTH).json()
    assert s2["template"]["present"] is False


def test_template_bad_size(client):
    data = b"\x00" * 100
    files = {"file": ("t.mg101patch", data, "application/octet-stream")}
    r = client.post("/api/template", files=files, auth=AUTH)
    assert r.status_code == 400


def test_template_mode_missing(client):
    rr = client.get("/api/recipes", auth=AUTH)
    tone = rr.json()["recipes"][0]["tone"]
    resp = client.post("/api/render", json={"tone": tone, "mode": "template"}, auth=AUTH)
    assert resp.status_code == 400


def test_llm_fallback(client, monkeypatch):
    import llm as llmmod

    async def boom(*a, **k):
        raise RuntimeError("no network")

    monkeypatch.setattr(llmmod, "generate", boom)
    # also patch the reference used in app
    monkeypatch.setattr(appmod.llm, "generate", boom)
    r = client.post("/api/generate", json={"prompt": "modern metal"}, auth=AUTH)
    assert r.status_code == 200
    data = r.json()
    assert data["source"] == "recipe"
    assert "warning" in data
    assert isinstance(data["tone"], dict)


def test_llm_success(client, monkeypatch):
    import llm as llmmod

    async def fake(prompt, base_tone=None, model=None, youtube=None):
        # return a valid recipe tone
        import recipes

        return recipes.fallback_tone("clean")

    monkeypatch.setattr(appmod.llm, "generate", fake)
    r = client.post("/api/generate", json={"prompt": "clean tone", "model": "beam-contributor"}, auth=AUTH)
    assert r.status_code == 200
    data = r.json()
    assert data["source"] == "llm"
    assert data["model"] == "beam-contributor"


def test_youtube_video_id():
    from youtube import video_id

    assert video_id("https://www.youtube.com/watch?v=dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert video_id("https://youtu.be/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    assert video_id("https://www.youtube.com/shorts/dQw4w9WgXcQ") == "dQw4w9WgXcQ"
    with pytest.raises(Exception):
        video_id("https://example.com/watch?v=dQw4w9WgXcQ")


def test_generate_with_youtube(client, monkeypatch):
    calls = {}

    async def fake_fetch(url):
        return {
            "id": "dQw4w9WgXcQ",
            "url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            "title": "Metallica - Blackened",
            "author": "Metallica",
        }

    async def fake_llm(prompt, base_tone=None, model=None, youtube=None):
        calls["prompt"] = prompt
        calls["youtube"] = youtube
        import recipes

        return recipes.fallback_tone("metal")

    monkeypatch.setattr(appmod.youtube_meta, "fetch_metadata", fake_fetch)
    monkeypatch.setattr(appmod.llm, "generate", fake_llm)
    r = client.post(
        "/api/generate",
        json={"prompt": "", "youtube_url": "https://youtu.be/dQw4w9WgXcQ"},
        auth=AUTH,
    )
    assert r.status_code == 200
    data = r.json()
    assert data["source"] == "llm"
    assert data["youtube"]["title"] == "Metallica - Blackened"
    assert calls["youtube"]["author"] == "Metallica"
    assert calls["prompt"]


def test_generate_invalid_youtube_without_prompt(client):
    r = client.post(
        "/api/generate",
        json={"prompt": "", "youtube_url": "https://example.com/watch?v=x"},
        auth=AUTH,
    )
    assert r.status_code == 400


def test_generate_youtube_fetch_failure_with_prompt(client, monkeypatch):
    async def boom(url):
        raise appmod.youtube_meta.YouTubeError("YouTube bilgisi alinamadi")

    async def fake_llm(prompt, base_tone=None, model=None, youtube=None):
        import recipes

        return recipes.fallback_tone("metal")

    monkeypatch.setattr(appmod.youtube_meta, "fetch_metadata", boom)
    monkeypatch.setattr(appmod.llm, "generate", fake_llm)
    r = client.post(
        "/api/generate",
        json={"prompt": "metal", "youtube_url": "https://youtu.be/dQw4w9WgXcQ"},
        auth=AUTH,
    )
    assert r.status_code == 200
    data = r.json()
    assert data["youtube"] is None
    assert data["youtube_error"]


def test_settings(client):
    r = client.get("/api/settings", auth=AUTH)
    assert r.status_code == 200
    data = r.json()
    assert data["render_mode"] == "factory"
    assert data["default_bpm"] == 120
    # update
    u = client.put("/api/settings", json={"default_bpm": 140, "render_mode": "factory"}, auth=AUTH)
    assert u.status_code == 200
    assert u.json()["default_bpm"] == 140
    # persist
    r2 = client.get("/api/settings", auth=AUTH).json()
    assert r2["default_bpm"] == 140


def test_tones_list_includes_spotify_meta(client):
    r = client.get("/api/tones", auth=AUTH)
    assert r.status_code == 200
    tones = r.json()["tones"]
    spot = [t for t in tones if "spotify" in ((t.get("_meta") or {}).get("tags") or [])]
    assert len(spot) == 10
    assert all(t["_meta"].get("source") for t in spot)


def test_tone_match_library_generic(client):
    songs = client.get("/api/song-library", auth=AUTH)
    assert songs.status_code == 200
    assert len(songs.json()["songs"]) == 12
    r = client.post(
        "/api/tone-match",
        auth=AUTH,
        json={
            "song": "Master of Puppets",
            "artist": "Metallica",
            "part": "rhythm",
            "tone_type": "auto",
            "gear": {
                "guitar": {"model": "", "type": "generic", "pickups": "", "position": "bridge"},
                "processor": "NUX MG-101",
            },
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert data["source"] == "library"
    assert data["tone"]["blocks"]["amp"]["model"] == "UBER HIGAIN"
    assert data["original"]["sources"]
def test_tone_flags_toggle(client):
    tone = client.get("/api/recipes", auth=AUTH).json()["recipes"][0]["tone"]
    tid = client.post("/api/tones", json={"tone": tone}, auth=AUTH).json()["id"]
    r = client.put(f"/api/tones/{tid}", json={"favorite": True, "auditioned": True}, auth=AUTH)
    assert r.status_code == 200
    assert r.json()["favorite"] is True
    assert r.json()["auditioned"] is True
    listed = {t["id"]: t for t in client.get("/api/tones", auth=AUTH).json()["tones"]}
    assert listed[tid]["favorite"] is True
    assert listed[tid]["auditioned"] is True
    # flag survives a tone update
    tone2 = dict(tone, name="FLAG KEEP")
    client.put(f"/api/tones/{tid}", json={"tone": tone2}, auth=AUTH)
    got = client.get(f"/api/tones/{tid}", auth=AUTH).json()
    assert got["favorite"] is True and got["auditioned"] is True
    # unknown id -> 404
    assert client.put("/api/tones/nope", json={"favorite": True}, auth=AUTH).status_code == 404


def test_import_patch_roundtrip(client):
    tone = client.get("/api/recipes", auth=AUTH).json()["recipes"][0]["tone"]
    rendered = client.post("/api/render", json={"tone": tone}, auth=AUTH)
    assert len(rendered.content) == 8402
    r = client.post(
        "/api/import-patch",
        files={"file": ("x.mg101patch", rendered.content, "application/octet-stream")},
        auth=AUTH,
    )
    assert r.status_code == 200
    parsed = r.json()["tone"]
    assert parsed["name"] == tone["name"]
    assert parsed["blocks"]["amp"]["model"] == tone["blocks"]["amp"]["model"]
    # bad size -> 400
    bad = client.post(
        "/api/import-patch",
        files={"file": ("x.mg101patch", b"tiny", "application/octet-stream")},
        auth=AUTH,
    )
    assert bad.status_code == 400

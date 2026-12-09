"""Preview capture/IR registry sözleşmesi."""
import json
import wave

import pytest

import asset_registry
import render_engine
from test_render_engine import _spec


def _tone(amp="BRIT 800", cab="GREEN 412"):
    return {"blocks": {"amp": {"model": amp}, "cab": {"model": cab}}}


def test_known_assets_have_shared_path_url_hash_and_metadata():
    assets = asset_registry.resolve_assets(_tone())

    amp = assets["amp"]
    cab = assets["cab"]
    assert amp["id"] == "jcm"
    assert amp["url"] == "/preview/models/jcm.nam"
    assert amp["path"].exists()
    assert len(amp["sha256"]) == 64
    assert amp["status"] == "approximate"
    assert amp["fallback"] is False
    assert "gear_type" in amp
    assert cab["id"] == "celestion"
    assert cab["path"].exists()
    assert len(cab["sha256"]) == 64


def test_bass_override_and_unknown_fallbacks_are_explicit():
    bass = asset_registry.resolve_assets(_tone("BASS MATE", "JAZZ 212"))
    assert bass["amp"]["id"] == "ampeg"
    assert bass["cab"]["id"] == "ampeg"

    unknown = asset_registry.resolve_assets(_tone("YOK", "YOK"))
    assert unknown["amp"]["id"] == "jcm"
    assert unknown["cab"]["id"] == "mesa"
    assert unknown["amp"]["status"] == "fallback"
    assert unknown["cab"]["status"] == "fallback"
    assert unknown["amp"]["fallback"] is True
    assert unknown["cab"]["fallback"] is True


def test_missing_demo_asset_fails_closed(tmp_path, monkeypatch):
    monkeypatch.setattr(asset_registry, "demo_preview_dir", lambda: tmp_path)
    with pytest.raises(asset_registry.AssetError, match="varlık bulunamadı"):
        asset_registry.resolve_assets(_tone())


def test_file_hash_changes_with_content(tmp_path):
    path = tmp_path / "asset.bin"
    path.write_bytes(b"one")
    first = asset_registry.file_sha256(path)
    path.write_bytes(b"two")
    assert asset_registry.file_sha256(path) != first


def test_capture_gear_type_reads_metadata(tmp_path):
    path = tmp_path / "model.nam"
    path.write_text(json.dumps({"metadata": {"gear_type": "amp_cab"}}))
    assert asset_registry.capture_gear_type(path) == "amp_cab"


def test_render_uses_same_demo_capture_as_browser(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    server_dir = tmp_path / "data" / "nam-models"
    server_dir.mkdir(parents=True)
    (server_dir / "jcm800-t3.nam").write_text("{}")
    di = tmp_path / "di.wav"
    with wave.open(str(di), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
        w.writeframes(b"\x00\x00" * 4800)
    seen = {}
    monkeypatch.setattr(render_engine, "_run_board", lambda _plugins, x: x)
    def fake_nam(x, model_path, _workdir):
        seen["model"] = model_path
        return x
    monkeypatch.setattr(render_engine, "_run_nam", fake_nam)

    render_engine.render_wav(
        _spec(cab={"on": False, "model": "GREEN 412", "knobs": {}}),
        str(di), str(tmp_path / "out.wav"), tmp_path,
    )
    assert seen["model"].name == "jcm.nam"

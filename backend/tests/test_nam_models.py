"""nam_models eşleme testleri."""
import nam_models


def test_resolve_prefers_server_capture(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    d = tmp_path / "data" / "nam-models"
    d.mkdir(parents=True)
    (d / "jcm800-t3.nam").write_text("{}")
    p = nam_models.resolve_capture("BRIT 800")
    assert p == d / "jcm800-t3.nam"


def test_resolve_falls_back_to_demo(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    p = nam_models.resolve_capture("BRIT 800")
    assert p.name == "jcm.nam"
    assert p.exists()


def test_resolve_unknown_amp_uses_default_demo(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    p = nam_models.resolve_capture("BILINMEYEN AMP")
    assert p.name == "jcm.nam"

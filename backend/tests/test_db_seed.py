"""Sürümlü tohumlama (seed_version) + Batch B tarif doğrulaması."""
import sqlite3

import db
import recipes
import renderer


def _count():
    return len(db.list_tones())


def test_all_recipes_render_8402_and_spot_has_meta():
    loaded = recipes.load_recipes()
    assert len(loaded) == 15  # 5 eski + 10 spotify
    for r in loaded:
        assert len(renderer.validate_tone(r["tone"])) == 8402, r["id"]
    spot = [r for r in loaded if "/spot-" in r["id"] or r["id"].startswith("recipe-spot-")]
    assert len(spot) == 10
    for r in spot:
        meta = r["tone"].get("_meta") or {}
        assert "spotify" in meta.get("tags", []), r["id"]
        assert meta.get("source"), r["id"]


def test_seed_v2_idempotent_and_upgrades_v1(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    db.init_db()
    first = _count()
    assert first == len(recipes.load_recipes())
    db.init_db()
    assert _count() == first  # çift ekleme yok

    # v1 simülasyonu: seed_version'ı kaldır, spot tonları sil, seeded=1 bırak
    conn = sqlite3.connect(str(db.db_path()))
    conn.execute("DELETE FROM settings WHERE key = 'seed_version'")
    conn.execute("DELETE FROM tones WHERE id LIKE 'recipe-spot-%'")
    conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES ('seeded', '1')")
    conn.commit()
    conn.close()
    assert _count() == first - 10

    db.init_db()  # v2'ye yükseltmeli, spot'ları geri eklemeli
    assert _count() == first
    assert db.get_setting("seed_version") == "2"
    db.init_db()
    assert _count() == first

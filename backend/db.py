"""SQLite storage for tones and settings."""
from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path

import recipes


def data_dir() -> Path:
    return Path(os.getenv("DATA_DIR", "./data"))


def db_path() -> Path:
    d = data_dir()
    d.mkdir(parents=True, exist_ok=True)
    return d / "tones.db"


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path()))
    conn.row_factory = sqlite3.Row
    return conn


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def init_db() -> None:
    conn = _conn()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS tones (
                id TEXT PRIMARY KEY,
                name TEXT,
                spec_json TEXT,
                created_at TEXT,
                updated_at TEXT,
                favorite INTEGER DEFAULT 0,
                auditioned INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            """
        )
        # migration: columns added after first release (existing DBs)
        cols = {row[1] for row in conn.execute("PRAGMA table_info(tones)")}
        if "auditioned" not in cols:
            conn.execute("ALTER TABLE tones ADD COLUMN auditioned INTEGER DEFAULT 0")
            conn.commit()
        # defaults
        defaults = {
            "render_mode": "factory",
            "llm_model": os.getenv("LLM_MODEL", "beam-contributor"),
            "default_bpm": "120",
        }
        for key, value in defaults.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings(key, value) VALUES (?, ?)",
                (key, value),
            )
        conn.commit()
        # Sürümlü tarif tohumlama: seeded bayrağı v1 sayılır; seed_version
        # yoksa ve seeded varsa v1 kabul edilir. v<2'de eksik tarifler
        # INSERT OR IGNORE ile eklenir (mevcut/kullanıcı tonları korunur).
        version_row = conn.execute("SELECT value FROM settings WHERE key = 'seed_version'").fetchone()
        seeded_row = conn.execute("SELECT value FROM settings WHERE key = 'seeded'").fetchone()
        if version_row is not None:
            try:
                seed_version = int(version_row["value"])
            except (TypeError, ValueError):
                seed_version = 0
        elif seeded_row is not None:
            seed_version = 1
        else:
            seed_version = 0
        if seed_version < 2:
            for recipe in recipes.load_recipes():
                if "test" in recipe["id"]:
                    continue
                conn.execute(
                    "INSERT OR IGNORE INTO tones(id, name, spec_json, created_at, updated_at, favorite) VALUES (?,?,?,?,?,0)",
                    (recipe["id"], recipe["name"], json.dumps(recipe["tone"]), _now(), _now()),
                )
            conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES ('seeded', '1')")
            conn.execute("INSERT OR REPLACE INTO settings(key, value) VALUES ('seed_version', '2')")
            conn.commit()
    finally:
        conn.close()


def _ensure() -> None:
    # cheap: create tables if missing
    try:
        conn = _conn()
        conn.execute("SELECT 1 FROM tones LIMIT 1")
        conn.close()
    except sqlite3.OperationalError:
        init_db()


def list_tones() -> list[dict]:
    _ensure()
    conn = _conn()
    try:
        rows = conn.execute(
            "SELECT id, name, spec_json, created_at, updated_at, favorite, auditioned FROM tones ORDER BY created_at DESC"
        ).fetchall()
        out = []
        for r in rows:
            out.append(
                {
                    "id": r["id"],
                    "name": r["name"],
                    "tone": json.loads(r["spec_json"]),
                    "created_at": r["created_at"],
                    "updated_at": r["updated_at"],
                    "favorite": bool(r["favorite"]),
                    "auditioned": bool(r["auditioned"]),
                }
            )
        return out
    finally:
        conn.close()


def get_tone(tone_id: str) -> dict | None:
    _ensure()
    conn = _conn()
    try:
        r = conn.execute(
            "SELECT id, name, spec_json, created_at, updated_at, favorite, auditioned FROM tones WHERE id = ?",
            (tone_id,),
        ).fetchone()
        if r is None:
            return None
        return {
            "id": r["id"],
            "name": r["name"],
            "tone": json.loads(r["spec_json"]),
            "created_at": r["created_at"],
            "updated_at": r["updated_at"],
            "favorite": bool(r["favorite"]),
            "auditioned": bool(r["auditioned"]),
        }
    finally:
        conn.close()


def create_tone(tone: dict) -> dict:
    _ensure()
    tid = "tone-" + uuid.uuid4().hex[:12]
    now = _now()
    name = tone.get("name", "TONE")
    conn = _conn()
    try:
        conn.execute(
            "INSERT INTO tones(id, name, spec_json, created_at, updated_at, favorite, auditioned) VALUES (?,?,?,?,?,0,0)",
            (tid, name, json.dumps(tone), now, now),
        )
        conn.commit()
    finally:
        conn.close()
    return get_tone(tid)


def update_tone(tone_id: str, tone: dict) -> dict | None:
    _ensure()
    existing = get_tone(tone_id)
    if existing is None:
        return None
    now = _now()
    name = tone.get("name", existing["name"])
    conn = _conn()
    try:
        conn.execute(
            "UPDATE tones SET name=?, spec_json=?, updated_at=? WHERE id=?",
            (name, json.dumps(tone), now, tone_id),
        )
        conn.commit()
    finally:
        conn.close()
    return get_tone(tone_id)


def set_tone_flags(tone_id: str, favorite=None, auditioned=None) -> dict | None:
    existing = get_tone(tone_id)
    if existing is None:
        return None
    sets, params = [], []
    if favorite is not None:
        sets.append("favorite=?")
        params.append(1 if favorite else 0)
    if auditioned is not None:
        sets.append("auditioned=?")
        params.append(1 if auditioned else 0)
    if not sets:
        return existing
    conn = _conn()
    try:
        conn.execute(
            f"UPDATE tones SET {', '.join(sets)}, updated_at=? WHERE id=?",
            (*params, _now(), tone_id),
        )
        conn.commit()
    finally:
        conn.close()
    return get_tone(tone_id)


def delete_tone(tone_id: str) -> bool:
    _ensure()
    conn = _conn()
    try:
        cur = conn.execute("DELETE FROM tones WHERE id = ?", (tone_id,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()


def get_setting(key: str, default=None):
    _ensure()
    conn = _conn()
    try:
        r = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        if r is None:
            return default
        return r["value"]
    finally:
        conn.close()


def set_setting(key: str, value) -> None:
    _ensure()
    conn = _conn()
    try:
        conn.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)),
        )
        conn.commit()
    finally:
        conn.close()


def all_settings() -> dict:
    _ensure()
    conn = _conn()
    try:
        rows = conn.execute("SELECT key, value FROM settings").fetchall()
        return {r["key"]: r["value"] for r in rows}
    finally:
        conn.close()

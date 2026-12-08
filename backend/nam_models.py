"""Amfi adı → NAM capture dosyası eşlemesi (sunucu render motoru için).

Öncelik: /data/nam-models altındaki sunucuya çekilmiş capture'lar
(Tone3000 vb., lisans gereği repoya girmez), yoksa repodaki demo seti.
"""
from __future__ import annotations

from pathlib import Path

import db as dbmod

# Tone3000'den çekilecek hedef dosyalar (yoksa demo setine düşülür).
CAPTURE_MAP = {
    "BRIT 800": "jcm800-t3.nam",
    "DUAL RECT": "dual-rect-t3.nam",
    "DELUXE RVB": "deluxe-reverb-t3.nam",
    "JAZZ CLEAN": "jc120-t3.nam",
    "SLO 100": "slo100-t3.nam",
    "DIE VH4": "diezel-vh4-t3.nam",
    "PLEXI 100": "plexi100-t3.nam",
    "FIREMAN HBE": "friedman-be-t3.nam",
    "CLASS A30": "ac30-t3.nam",
    "TWIN RVB": "twin-reverb-t3.nam",
}

_DEMO_FILES = {
    "jc": "jc.nam",
    "deluxe": "deluxe-a2.nam",
    "ac10": "ac10.nam",
    "jcm": "jcm.nam",
    "dumble": "dumble.nam",
    "ampeg": "ampeg.nam",
    "5153": "5153.nam",
}

AMP_DEMO_KEYS = {
    "JAZZ CLEAN": "jc",
    "DELUXE RVB": "deluxe",
    "BASS MATE": "ampeg",
    "TWEEDY": "deluxe",
    "TWIN RVB": "deluxe",
    "HIWIRE": "jcm",
    "CALI CRUNCH": "jcm",
    "CLASS A15": "ac10",
    "CLASS A30": "ac10",
    "PLEXI 100": "jcm",
    "PLEXI 45": "jcm",
    "BRIT 800": "jcm",
    "1987X 50W": "jcm",
    "SLO 100": "5153",
    "FIREMAN HBE": "5153",
    "DUAL RECT": "5153",
    "DIE VH4": "5153",
    "VIBRO KING": "deluxe",
    "BUDDA": "dumble",
    "MR.Z 38": "dumble",
    "SUPER RVB": "deluxe",
    "BRIT BLUES": "jcm",
    "MATCH D30": "ac10",
    "BRIT 2000": "5153",
    "UBER HIGAIN": "5153",
}


def models_dir() -> Path:
    return dbmod.data_dir() / "nam-models"


def demo_models_dir() -> Path:
    here = Path(__file__).resolve().parent
    candidates = [
        here / "static" / "preview" / "models",
        here.parent / "frontend" / "public" / "preview" / "models",
    ]
    for c in candidates:
        if c.exists():
            return c
    return candidates[0]


def resolve_capture(amp_name: str) -> Path:
    name = str(amp_name or "").strip().upper()
    target = CAPTURE_MAP.get(name)
    if target:
        p = models_dir() / target
        if p.exists():
            return p
    demo_file = _DEMO_FILES.get(AMP_DEMO_KEYS.get(name, "jcm"), "jcm.nam")
    server_demo = models_dir() / demo_file
    if server_demo.exists():
        return server_demo
    return demo_models_dir() / demo_file


def capture_gear_type(path) -> str:
    """Capture metadata'sindan gear_type okur (orn. 'amp_cab', 'amp_head'); yoksa ''."""
    try:
        import json

        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return str((data.get("metadata") or {}).get("gear_type") or "")
    except Exception:  # noqa: BLE001
        return ""

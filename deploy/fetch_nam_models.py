#!/usr/bin/env python3
"""Tone3000 API'den amp başına A2 capture'ları sunucuya çeker.

Kullanim: TONE3000_API_KEY=... python3 deploy/fetch_nam_models.py
Hedef dizin: $NAM_MODELS_DIR veya /DATA/AppData/nux-tone/nam-models (sunucu varsayilani).
Dosyalar lisans geregi repoya girmez; yalniz bu makinede durur.
"""
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

API = "https://www.tone3000.com/api/v1"

# MG-101 amfisi -> (arama sorgusu, hedef dosya adi)
TARGETS = [
    ("BRIT 800", "Marshall JCM800", "jcm800-t3.nam"),
    ("DUAL RECT", "Mesa Boogie Dual Rectifier", "dual-rect-t3.nam"),
    ("DELUXE RVB", "Fender Deluxe Reverb", "deluxe-reverb-t3.nam"),
    ("JAZZ CLEAN", "Roland JC-120", "jc120-t3.nam"),
    ("SLO 100", "Soldano SLO 100", "slo100-t3.nam"),
    ("DIE VH4", "Diezel VH4", "diezel-vh4-t3.nam"),
    ("PLEXI 100", "Marshall Plexi 100", "plexi100-t3.nam"),
    ("FIREMAN HBE", "Friedman BE-100", "friedman-be-t3.nam"),
    ("CLASS A30", "Vox AC30", "ac30-t3.nam"),
    ("TWIN RVB", "Fender Twin Reverb", "twin-reverb-t3.nam"),
]


def main() -> int:
    key = os.getenv("TONE3000_API_KEY", "").strip()
    if not key:
        print("TONE3000_API_KEY tanimli degil", file=sys.stderr)
        return 1
    dest = Path(os.getenv("NAM_MODELS_DIR", "/DATA/AppData/nux-tone/nam-models"))
    dest.mkdir(parents=True, exist_ok=True)
    headers = {"Authorization": f"Bearer {key}", "User-Agent": "mg101-tone-lab/1.0"}

    def get_json(path):
        req = urllib.request.Request(API + path, headers=headers)
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8", "replace"))

    failures = []
    for amp, query, fname in TARGETS:
        out = dest / fname
        if out.exists() and out.stat().st_size > 10000:
            print(f"{amp}: zaten var ({fname})")
            continue
        try:
            res = get_json("/tones/search?query=" + urllib.request.quote(query) + "&page=1&page_size=5&sort=trending")
            tones = res.get("data") or []
            tone = next((t for t in tones if (t.get("a2_models_count") or 0) > 0 and t.get("gear") == "amp"), None)
            if not tone:
                tone = next((t for t in tones if (t.get("a2_models_count") or 0) > 0), tones[0] if tones else None)
            if not tone:
                print(f"{amp}: sonuc yok ({query})")
                failures.append(amp)
                continue
            models = get_json(f"/models?tone_id={tone['id']}&architecture=2&page=1&page_size=5")
            entries = models.get("data") or []
            if not entries:
                print(f"{amp}: A2 model yok ({tone.get('title')})")
                failures.append(amp)
                continue
            model = entries[0]
            url = model.get("model_url") or ""
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=120) as r:
                data = r.read()
            if len(data) < 10000 or not data.lstrip().startswith(b"{"):
                print(f"{amp}: gecersiz dosya ({len(data)} bayt)")
                failures.append(amp)
                continue
            out.write_bytes(data)
            print(f"{amp}: {tone.get('title')} -> {fname} ({len(data)} bayt)")
        except Exception as exc:  # noqa: BLE001
            print(f"{amp}: hata {exc}")
            failures.append(amp)
        time.sleep(1.0)
    if failures:
        print("basarisiz:", ", ".join(failures))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Tone3000 API'den kabin IR'lari ceker (sunucu render motoru icin).

Hedef: $NAM_MODELS_DIR/irs/<key>.ir  (mesa, celestion, eminence, ampeg)
Kullanim: TONE3000_API_KEY=... python3 deploy/fetch_cab_irs.py
Dosyalar lisans geregi repoya girmez; yalniz sunucuda durur.
"""
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

API = "https://www.tone3000.com/api/v1"

# render_engine.CAB_IR_FILES anahtarlari -> arama sorgulari
TARGETS = [
    ("mesa", "Mesa Boogie 4x12 IR"),
    ("celestion", "Marshall G12M 4x12 IR"),
    ("eminence", "Eminence Governor IR"),
    ("ampeg", "Ampeg 8x10 IR"),
]


def main() -> int:
    key = os.getenv("TONE3000_API_KEY", "").strip()
    if not key:
        print("TONE3000_API_KEY tanimli degil", file=sys.stderr)
        return 1
    dest = Path(os.getenv("NAM_MODELS_DIR", "/data/nam-models")) / "irs"
    dest.mkdir(parents=True, exist_ok=True)
    headers = {"Authorization": f"Bearer {key}", "User-Agent": "mg101-tone-lab/1.0"}

    def get_json(path):
        req = urllib.request.Request(API + path, headers=headers)
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8", "replace"))

    failures = []
    for ir_key, query in TARGETS:
        out = dest / f"{ir_key}.ir"
        if out.exists() and out.stat().st_size > 10000:
            print(f"{ir_key}: zaten var")
            continue
        try:
            q = urllib.request.quote(query)
            res = get_json(f"/tones/search?query={q}&page=1&page_size=8&sort=trending&gears=cab")
            tones = res.get("data") or []
            tone = next((t for t in tones if t.get("gear") == "cab" and (t.get("irs_count") or 0) > 0), None)
            if not tone:
                print(f"{ir_key}: kabin IR sonucu yok ({query})")
                failures.append(ir_key)
                continue
            models = get_json(f"/models?tone_id={tone['id']}&page=1&page_size=5")
            entries = models.get("data") or []
            data = None
            for model in entries:
                url = model.get("model_url") or ""
                req = urllib.request.Request(url, headers=headers)
                with urllib.request.urlopen(req, timeout=120) as r:
                    chunk = r.read()
                if len(chunk) >= 1000 and chunk[:4] == b"RIFF":
                    data = chunk
                    break
            if data is None:
                print(f"{ir_key}: gecerli IR bulunamadi ({tone.get('title')})")
                failures.append(ir_key)
                continue
            out.write_bytes(data)
            print(f"{ir_key}: {tone.get('title')} -> {out.name} ({len(data)} bayt)")
        except Exception as exc:  # noqa: BLE001
            print(f"{ir_key}: hata {exc}")
            failures.append(ir_key)
        time.sleep(1.0)
    if failures:
        print("basarisiz:", ", ".join(failures))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Tarayıcı ve sunucu için tek preview capture/IR registry'si."""
from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path

import db as dbmod


class AssetError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def load_registry() -> dict:
    path = Path(__file__).resolve().parent / "catalog" / "preview_assets.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("version") != 1:
        raise AssetError("desteklenmeyen preview asset registry sürümü")
    return data


def demo_preview_dir() -> Path:
    here = Path(__file__).resolve().parent
    candidates = [here / "static" / "preview", here.parent / "frontend" / "public" / "preview"]
    return next((p for p in candidates if p.exists()), candidates[0])


def demo_models_dir() -> Path:
    return demo_preview_dir() / "models"


def models_dir() -> Path:
    return dbmod.data_dir() / "nam-models"


def file_sha256(path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def capture_gear_type(path) -> str:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return str((data.get("metadata") or {}).get("gear_type") or "")
    except Exception:  # noqa: BLE001 - metadata yoksa amp+cab bilinemez
        return ""


AMP_DEMO_KEYS = {name: item["capture"] for name, item in load_registry()["amps"].items()}
CAPTURE_MAP = {
    name: item["serverFile"] for name, item in load_registry()["amps"].items() if item.get("serverFile")
}
CAB_KEYS = dict(load_registry()["cabs"])


def _asset(kind: str, key: str, *, fallback: bool) -> dict:
    registry_key = "captures" if kind == "models" else "irs"
    try:
        item = load_registry()[registry_key][key]
    except KeyError as exc:
        raise AssetError(f"registry varlığı bilinmiyor: {key}") from exc
    path = demo_preview_dir() / kind / item["file"]
    if not path.exists():
        raise AssetError(f"önizleme varlık bulunamadı: {path}")
    result = {
        "id": key,
        "name": item["name"],
        "url": f"/preview/{kind}/{item['file']}",
        "path": path,
        "sha256": file_sha256(path),
        "status": "fallback" if fallback else "approximate",
        "fallback": fallback,
    }
    if kind == "models":
        result["gear_type"] = capture_gear_type(path)
    return result


def resolve_assets(tone: dict) -> dict:
    blocks = tone.get("blocks") or {}
    amp_name = str((blocks.get("amp") or {}).get("model") or "").strip().upper()
    cab_name = str((blocks.get("cab") or {}).get("model") or "").strip().upper()
    amp_fallback = amp_name not in AMP_DEMO_KEYS
    cab_fallback = amp_name != "BASS MATE" and cab_name not in CAB_KEYS
    amp_key = AMP_DEMO_KEYS.get(amp_name, "jcm")
    cab_key = "ampeg" if amp_name == "BASS MATE" else CAB_KEYS.get(cab_name, "mesa")
    return {
        "amp": _asset("models", amp_key, fallback=amp_fallback),
        "cab": _asset("irs", cab_key, fallback=cab_fallback),
    }


def resolve_capture(amp_name: str) -> Path:
    """Legacy sunucu override'ı; canonical v2 bunun yerine resolve_assets kullanır."""
    name = str(amp_name or "").strip().upper()
    server_file = CAPTURE_MAP.get(name)
    if server_file:
        path = models_dir() / server_file
        if path.exists():
            return path
    key = AMP_DEMO_KEYS.get(name, "jcm")
    item = load_registry()["captures"][key]
    server_demo = models_dir() / item["file"]
    if server_demo.exists():
        return server_demo
    path = demo_models_dir() / item["file"]
    if not path.exists():
        raise AssetError(f"önizleme varlık bulunamadı: {path}")
    return path

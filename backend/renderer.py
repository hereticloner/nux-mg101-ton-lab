"""NUX MG-101 catalog + `.mg101patch` renderer.

Pure stdlib. The catalog is copied from the validated `tools/catalog` of
NUX-MG101-Preset-Uretici; the binary layout was verified against a real
QuickTone export (8402 B, name 109, BPM 95/96, selectors 4-14, chain 97-108).
"""
from __future__ import annotations

import json
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent
CATALOG = json.loads((BASE / "catalog" / "effects-catalog.json").read_text(encoding="utf-8"))
PROFILE = json.loads((BASE / "catalog" / "device-profile.json").read_text(encoding="utf-8"))
BLOCKS = CATALOG["modules"]
ORDER = sorted(BLOCKS, key=lambda k: BLOCKS[k].get("enum_id", 999))
DEFAULT_CHAIN = bytes([10, 5, 1, 2, 3, 9, 4, 6, 7, 8, 8, 11])
UI_CHAIN = ["sr", "gate", "cmp", "efx", "amp", "cab", "eq", "mod", "dly", "rvb"]
ASCII_FOLD = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")

ALIASES = {
    "ng": "gate", "noisegate": "gate", "noise_gate": "gate", "nr": "gate",
    "comp": "cmp", "compressor": "cmp",
    "drive": "efx", "dist": "efx", "effect": "efx", "boost": "efx",
    "cabinet": "cab", "ir": "cab",
    "delay": "dly", "reverb": "rvb", "rev": "rvb",
    "patch": "sr", "plevel": "sr", "sendreturn": "sr", "send_return": "sr", "volume": "sr",
}


class ToneError(ValueError):
    """Invalid tone spec; the API returns 400 or retries the LLM once."""


def norm(value: str) -> str:
    return re.sub(r"[\s\-_.]+", "", str(value).lower())


def resolve_block(name: str) -> str:
    key = ALIASES.get(norm(name), norm(name))
    if key not in BLOCKS:
        raise ToneError(f"bilinmeyen blok '{name}'. Bloklar: {', '.join(ORDER)}")
    return key


def resolve_model(block: str, ref) -> int:
    models = BLOCKS[block]["models"]
    if isinstance(ref, int) or str(ref).strip().isdigit():
        mid = int(ref)
        if str(mid) in models:
            return mid
    lut = {norm(v["display_name"]): int(k) for k, v in models.items()}
    lut.update({norm(v.get("slug", "")): int(k) for k, v in models.items() if v.get("slug")})
    if norm(ref) in lut:
        return lut[norm(ref)]
    names = ", ".join(v["display_name"] for _, v in sorted(models.items(), key=lambda kv: int(kv[0])))
    raise ToneError(f"{block}: model '{ref}' yok. Geçerliler: {names}")


def model_params(block: str, mid: int) -> list[dict]:
    return BLOCKS[block]["models"][str(mid)]["parameters"]


def resolve_param(block: str, mid: int, ref) -> dict:
    params = model_params(block, mid)
    if isinstance(ref, int) or str(ref).strip().isdigit():
        index = int(ref)
        if 1 <= index <= len(params):
            return params[index - 1]
    needle = norm(ref)
    for param in params:
        if norm(param["name"]) == needle or norm(param.get("display_name", "")) == needle:
            return param
    raise ToneError(f"{block}: '{ref}' parametresi yok. Geçerliler: {', '.join(p['name'] for p in params)}")


def param_value(block: str, param: dict, value) -> int:
    for item in param.get("values", []):
        if norm(item["label"]) == norm(value):
            return int(item["value"])
    if block == "cab" and param["name"] == "microphone" and not str(value).strip().isdigit():
        for mid, mic in CATALOG.get("microphones", {}).items():
            if norm(mic["display_name"]) == norm(value):
                return int(mid)
        raise ToneError(f"mikrofon '{value}' yok")
    try:
        number = int(round(float(value)))
    except (TypeError, ValueError):
        raise ToneError(f"{param['name']}: sayı bekleniyor, '{value}' geldi") from None
    if param.get("values"):
        allowed = [int(item["value"]) for item in param["values"]]
        if number not in allowed:
            raise ToneError(f"{param['name']}: {number} geçersiz. Geçerliler: {allowed}")
        return number
    if block == "cab" and param["name"] == "microphone" and not 0 <= number <= len(CATALOG["microphones"]):
        raise ToneError(f"mikrofon 0..{len(CATALOG['microphones'])} olmalı")
    lo, hi = param.get("raw_range", [0, 100])
    if not lo <= number <= hi:
        raise ToneError(f"{param['name']}: {number} aralık dışı ({lo}..{hi})")
    return number


def ascii_name(name: str, length: int) -> str:
    return str(name).translate(ASCII_FOLD).encode("ascii", "replace").decode("ascii")[:length]


def build_plan(tone: dict) -> list[tuple[str, bool, int, dict, list[tuple[dict, int]]]]:
    if not isinstance(tone, dict):
        raise ToneError("ton bir JSON nesnesi olmalı")
    blocks = tone.get("blocks") or {}
    if not isinstance(blocks, dict):
        raise ToneError("blocks bir nesne olmalı")
    normalized = {resolve_block(key): (value or {}) for key, value in blocks.items()}
    plan = []
    for block in ORDER:
        if block not in normalized:
            continue
        spec = normalized[block]
        on = bool(spec.get("on", True))
        mid = resolve_model(block, spec.get("model", 1))
        model = BLOCKS[block]["models"][str(mid)]
        knobs = []
        for key, value in (spec.get("knobs") or {}).items():
            param = resolve_param(block, mid, key)
            knobs.append((param, param_value(block, param, value)))
        plan.append((block, on, mid, model, knobs))
    if not plan:
        raise ToneError("ton en az bir blok içermeli")
    return plan


def render_tone(tone: dict, template: bytes | None = None, clear_ir: bool = True) -> bytes:
    """Render a tone spec to an 8402-byte `.mg101patch` record."""
    plan = build_plan(tone)
    size = PROFILE["recordSize"]
    if template is not None:
        data = bytearray(template)
        if len(data) != size:
            raise ToneError(f"template {len(data)} B; {size} B bekleniyordu")
    else:
        data = bytearray(size)
        data[97:109] = DEFAULT_CHAIN

    field = PROFILE["patchName"]
    name = ascii_name(tone.get("name", "TONE"), field["length"]).ljust(field["length"], "\0")
    data[field["offset"]:field["offset"] + field["length"]] = name.encode("ascii")

    bpm = tone.get("bpm")
    if bpm is not None:
        bpm = int(bpm)
        if not PROFILE["bpm"]["minimum"] <= bpm <= PROFILE["bpm"]["maximum"]:
            raise ToneError(f"bpm {bpm} aralık dışı")
        data[PROFILE["bpm"]["msbOffset"]] = (bpm >> 7) & 0x7F
        data[PROFILE["bpm"]["lsbOffset"]] = bpm & 0x7F
    elif template is None:
        data[PROFILE["bpm"]["msbOffset"]] = 0
        data[PROFILE["bpm"]["lsbOffset"]] = 120

    if "slot" in tone:
        data[0:4] = int(tone["slot"]).to_bytes(4, "little")

    blocks_by_id = {block["id"]: block for block in PROFILE["blocks"]}
    for block, on, mid, _model, knobs in plan:
        data[blocks_by_id[block]["selectorOffset"]] = mid | (0 if on else 0x40)
        if on:
            for param, value in knobs:
                data[param["file_offset"]] = value

    if clear_ir:
        data[0x82:] = b"\0" * (size - 0x82)
    return bytes(data)


def validate_tone(tone: dict) -> bytes:
    """Render with factory cabs; raises ToneError on invalid specs."""
    return render_tone(tone, template=None, clear_ir=True)


def tone_label(tone: dict) -> str:
    try:
        amp = tone["blocks"]["amp"]
        mid = resolve_model("amp", amp.get("model", 1))
        return BLOCKS["amp"]["models"][str(mid)]["display_name"]
    except (KeyError, ToneError):
        return ""


def catalog_payload() -> dict:
    blocks = []
    for block in ORDER:
        models = []
        for key, model in sorted(BLOCKS[block]["models"].items(), key=lambda kv: int(kv[0])):
            params = []
            for param in model["parameters"]:
                if block == "cab" and param["name"] == "parameter_5":
                    continue
                item = {
                    "name": param["name"],
                    "label": param.get("display_name") or param["name"].replace("_", " ").title(),
                    "min": param.get("raw_range", [0, 100])[0],
                    "max": param.get("raw_range", [0, 100])[1],
                }
                if param.get("values"):
                    item["values"] = param["values"]
                if param["name"] == "microphone":
                    item["values"] = [{"value": 0, "label": "Varsayılan"}] + [
                        {"value": int(mid), "label": mic["display_name"]}
                        for mid, mic in sorted(CATALOG.get("microphones", {}).items(), key=lambda kv: int(kv[0]))
                    ]
                params.append(item)
            models.append({"id": int(key), "name": model["display_name"], "params": params})
        blocks.append({
            "id": block,
            "label": BLOCKS[block].get("display_name", block.upper()),
            "switch_cc": BLOCKS[block].get("enum_id"),
            "models": models,
        })
    return {
        "blocks": blocks,
        "chain": UI_CHAIN,
        "microphones": [
            {"id": int(mid), "name": mic["display_name"]}
            for mid, mic in sorted(CATALOG.get("microphones", {}).items(), key=lambda kv: int(kv[0]))
        ],
        "record_size": PROFILE["recordSize"],
    }

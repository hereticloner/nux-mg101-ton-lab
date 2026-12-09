"""Tek tone -> canonical PreviewSpec üreticisi (tarayıcı ve sunucu sözleşmesi)."""
from __future__ import annotations

import math

import asset_registry

PREVIEW_SPEC_VERSION = "preview-v1"
CAB_KEYS = asset_registry.CAB_KEYS
CAB_IR_FILES = {
    key: item["file"] for key, item in asset_registry.load_registry()["irs"].items()
}


def _clamp(v, lo, hi):
    return min(hi, max(lo, v))


def _norm(raw, defn):
    try:
        n = float(raw)
    except (TypeError, ValueError):
        return 0.0
    lo = (defn or {}).get("min")
    hi = (defn or {}).get("max")
    lo = float(lo) if isinstance(lo, (int, float)) else 0.0
    hi = float(hi) if isinstance(hi, (int, float)) else 100.0
    if not hi > lo:
        return 0.0
    return _clamp((n - lo) / (hi - lo), 0.0, 1.0)


def _k(knobs, names, fallback=50, defs=None):
    for name in names:
        if knobs.get(name) is not None:
            return _norm(knobs[name], (defs or {}).get(name))
    return _norm(fallback, (defs or {}).get(names[0]))


def _eq_db(knobs, names, defs, span, invert=False):
    for name in names:
        if knobs.get(name) is not None:
            v = _norm(knobs[name], (defs or {}).get(name))
            return (0.5 - v if invert else v - 0.5) * span
    return 0.0


def _freq_hz(label):
    text = str(label or "")
    try:
        n = float("".join(ch for ch in text if ch.isdigit() or ch in "."))
    except ValueError:
        return float("nan")
    return n * 1000 if "khz" in text.lower() or "k" in text.lower() else n


def _block_def(catalog, bid):
    return next((b for b in catalog.get("blocks", []) if b.get("id") == bid), None)


def _model_def(catalog, bid, model_name):
    block = _block_def(catalog, bid)
    models = (block or {}).get("models") or []
    return next((m for m in models if str(m.get("name")) == str(model_name)), models[0] if models else None)


def _param_defs(catalog, bid, model_name):
    model = _model_def(catalog, bid, model_name)
    return {p["name"]: p for p in (model or {}).get("params") or []}


EFX_PROFILES = {
    "T SCREAMER": ("tubescreamer", "soft", 6),
    "BLUES DRIVE": ("blues", "soft", 0),
    "MORNING DRIVE": ("blues", "soft", 0),
    "DIST+": ("dist", "hard", 3),
    "CRUNCH": ("dist", "hard", 3),
    "DIST UNO": ("dist", "hard", 3),
    "RED DIST": ("dist", "hard", 3),
    "MODERN DIST": ("dist", "hard", 3),
    "MUF DIST": ("fuzz", "fuzz", 0),
    "RED FUZZ": ("fuzz", "fuzz", 0),
    "RC BST": ("boost", "soft", 0),
    "AC BST": ("boost", "soft", 0),
    "KATANA": ("boost", "soft", 0),
    "TOUCH WAH": ("unsupported", None, 0),
}

MOD_TYPES = {
    "CE-1": "chorus", "CLASSIC CHORUS": "chorus", "ST.CHORUS": "chorus",
    "CHORUS+": "chorus", "SCH-1": "chorus", "VIBRATO": "vibrato",
    "DETUNE": "detune", "FLANGE": "flanger", "PH 90": "phaser",
    "PHASE 100": "phaser", "TREM": "tremolo", "U-VIBE": "rotary",
    "RTY SPK": "rotary", "HARMONY": "unsupported",
}

RVB_TYPES = {
    "ROOM": ("room", 0.4, 1.4),
    "HALL": ("hall", 1.0, 4.0),
    "PLATE": ("plate", 0.8, 2.8),
    "SPRING": ("spring", 0.3, 1.2),
    "SHIMMER": ("hall", 1.0, 3.5),
}


def _derive_gate(tone, catalog):
    gate = (tone.get("blocks") or {}).get("gate")
    if not gate or gate.get("on") is False:
        return None
    defs = _param_defs(catalog, "gate", gate.get("model"))
    knobs = gate.get("knobs") or {}
    return {
        "on": True,
        "sens01": _norm(knobs.get("sens", 50), defs.get("sens")),
        "decay01": _norm(knobs.get("decay", 30), defs.get("decay")),
    }


def map_chain(tone, catalog):
    blocks = tone.get("blocks") or {}

    def knobs(bid):
        return ((blocks.get(bid) or {}).get("knobs") or {})

    amp = blocks.get("amp") or {}
    cab = blocks.get("cab") or {}
    sr = blocks.get("sr") or {}
    amp_defs = _param_defs(catalog, "amp", amp.get("model"))
    cab_defs = _param_defs(catalog, "cab", cab.get("model"))

    level_db = lambda v: v * 24 - 12  # noqa: E731
    amp_knobs = knobs("amp")
    cab_knobs = knobs("cab")
    amp_gain01 = _k(amp_knobs, ["gain"], 50, amp_defs)
    amp_level01 = _k(amp_knobs, ["level"], 50, amp_defs)

    cmp = None
    if (blocks.get("cmp") or {}).get("on"):
        kk = knobs("cmp")
        defs = _param_defs(catalog, "cmp", (blocks.get("cmp") or {}).get("model"))
        s = _k(kk, ["sensitivity", "sustain"], 50, defs)
        cmp = {
            "on": True,
            "threshold": -50 + 40 * s,
            "ratio": 2 + 6 * s,
            "makeupDb": -6 + 12 * _k(kk, ["output", "level"], 50, defs),
            "attack": 0.003,
            "release": 0.25,
        }

    efx = None
    if (blocks.get("efx") or {}).get("on"):
        kk = knobs("efx")
        defs = _param_defs(catalog, "efx", (blocks.get("efx") or {}).get("model"))
        profile, curve, mid = EFX_PROFILES.get(
            str((blocks.get("efx") or {}).get("model") or "").strip().upper(),
            ("unsupported", None, 0),
        )
        efx = {
            "on": True,
            "profile": profile,
            "curve": curve,
            "midBoostDb": mid,
            "drive": 1 + 30 * _k(kk, ["distortion", "gain", "drive"], 50, defs),
            "tone": 600 + 7400 * _k(kk, ["tone"], 50, defs),
            "level": 0.2 + 0.8 * _k(kk, ["output", "level", "vol"], 50, defs),
        }

    eq = None
    if (blocks.get("eq") or {}).get("on"):
        eq_model = _model_def(catalog, "eq", (blocks.get("eq") or {}).get("model"))
        eq_defs = {p["name"]: p for p in (eq_model or {}).get("params") or []}
        bands = []
        for p in (eq_model or {}).get("params") or []:
            freq = _freq_hz(p.get("label"))
            if math.isfinite(freq):
                bands.append({"freq": freq,
                              "gain": (_k(knobs("eq"), [p["name"]], 50, eq_defs) - 0.5) * 24})
        eq = {"on": True, "bands": bands}

    mod = None
    if (blocks.get("mod") or {}).get("on"):
        kk = knobs("mod")
        defs = _param_defs(catalog, "mod", (blocks.get("mod") or {}).get("model"))
        mtype = MOD_TYPES.get(str((blocks.get("mod") or {}).get("model") or "").strip().upper(), "chorus")
        mod = {
            "on": True,
            "type": mtype,
            "supported": mtype != "unsupported",
            "rate": 0.1 + 8 * _k(kk, ["rate", "speed"], 50, defs),
            "depth": _k(kk, ["depth"], 50, defs),
            "mix": _k(kk, ["inten", "mix", "balance"], 50, defs),
        }

    dly = None
    if (blocks.get("dly") or {}).get("on"):
        kk = knobs("dly")
        defs = _param_defs(catalog, "dly", (blocks.get("dly") or {}).get("model"))
        bpm = _clamp(float(tone.get("bpm") or 120), 40, 300)
        t01 = _k(kk, ["time", "rate", "d_time"], 50, defs)
        dly = {
            "on": True,
            "time": _clamp((60 / bpm) * (0.125 + 1.375 * t01), 0.03, 1.2),
            "feedback": 0.85 * _k(kk, ["repeat", "f_back", "repeats"], 50, defs),
            "mix": 0.5 * _k(kk, ["level", "mix", "echo", "inten", "d_level"], 50, defs),
            "tone": 2000 + 6000 * _k(kk, ["tone"], 50, defs),
        }

    rvb = None
    if (blocks.get("rvb") or {}).get("on"):
        kk = knobs("rvb")
        defs = _param_defs(catalog, "rvb", (blocks.get("rvb") or {}).get("model"))
        rtype, base, span = RVB_TYPES.get(
            str((blocks.get("rvb") or {}).get("model") or "").strip().upper(),
            RVB_TYPES["ROOM"],
        )
        rvb = {
            "on": True,
            "type": rtype,
            "decay": base + span * _k(kk, ["decay"], 50, defs),
            "tone": 1000 + 9000 * _k(kk, ["tone"], 50, defs),
            "mix": 0.8 * _k(kk, ["level", "mix"], 50, defs),
        }

    return {
        "amp": {
            "model": amp.get("model"),
            "on": amp.get("on") is not False,
            "inputGainDb": -10 + 20 * amp_gain01,
            "levelDb": level_db(amp_level01),
            "eq": {
                "bassDb": _eq_db(amp_knobs, ["bass"], amp_defs, 12),
                "middleDb": _eq_db(amp_knobs, ["middle", "mid"], amp_defs, 12),
                "trebleDb": _eq_db(amp_knobs, ["treb", "treble"], amp_defs, 12),
                "presenceDb": _eq_db(amp_knobs, ["pres", "presence"], amp_defs, 10),
                "brightDb": _eq_db(amp_knobs, ["bright"], amp_defs, 6),
                "cutDb": _eq_db(amp_knobs, ["cut"], amp_defs, 8, invert=True),
                "toneDb": _eq_db(amp_knobs, ["tone"], amp_defs, 12),
            },
        },
        "cab": {
            "model": cab.get("model"),
            "on": cab.get("on") is not False,
            "levelDb": level_db(_k(cab_knobs, ["level"], 50, cab_defs)),
            "lowCutHz": 20 * 50 ** _k(cab_knobs, ["low_cut"], 50, cab_defs),
            "highCutHz": 5000 * 4 ** _k(cab_knobs, ["high_cut"], 50, cab_defs),
        },
        "master": 0.8 * _k(knobs("sr"), ["patch_level"], 75),
        "cmp": cmp,
        "efx": efx,
        "eq": eq,
        "mod": mod,
        "dly": dly,
        "rvb": rvb,
        "gate": _derive_gate(tone, catalog),
    }


def build_preview_spec(tone: dict, catalog: dict) -> dict:
    chain = map_chain(tone, catalog)
    blocks = tone.get("blocks") or {}
    assets = asset_registry.resolve_assets(tone)
    warnings = []
    if assets["amp"]["fallback"]:
        warnings.append({"code": "unknown-amp-fallback", "block": "amp", "model": chain["amp"].get("model")})
    if assets["cab"]["fallback"]:
        warnings.append({"code": "unknown-cab-fallback", "block": "cab", "model": chain["cab"].get("model")})
    if chain.get("mod") and not chain["mod"].get("supported"):
        warnings.append({"code": "unsupported-mod", "block": "mod", "model": (blocks.get("mod") or {}).get("model")})
    if chain.get("efx") and chain["efx"].get("profile") == "unsupported":
        warnings.append({"code": "unsupported-efx", "block": "efx", "model": (blocks.get("efx") or {}).get("model")})
    public_assets = {
        kind: {key: value for key, value in asset.items() if key != "path"}
        for kind, asset in assets.items()
    }
    return {
        "version": PREVIEW_SPEC_VERSION,
        "chain": chain,
        "assets": public_assets,
        "warnings": warnings,
    }

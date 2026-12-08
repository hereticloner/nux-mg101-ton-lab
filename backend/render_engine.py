"""Sunucu render motoru: spec -> WAV (Pedalboard + NAM Node çıkarımı).

chainMap.js mantığının Python portu; zincir: gate -> cmp -> drive (numpy)
-> NAM (Node WASM) -> kabin IR -> EQ -> mod -> delay -> reverb -> limiter.
"""
from __future__ import annotations

import hashlib
import math
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

import nam_models
import renderer

SR = 48000


class RenderError(RuntimeError):
    pass


# --- Spec -> parametre eşlemesi (chainMap.js portu) ---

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


# --- Ses yardımcıları ---

def _decode48(path) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ar", str(SR),
           "-ac", "1", "-f", "f32le", "-"]
    r = subprocess.run(cmd, capture_output=True, timeout=600)
    if r.returncode != 0:
        raise RenderError(f"ses cozulemeodi: {r.stderr.decode('utf-8', 'replace')[-300:]}")
    x = np.frombuffer(r.stdout, dtype=np.float32).astype(np.float64)
    if x.size == 0:
        raise RenderError("ses bos")
    return x


def _drive_shaper(x: np.ndarray, efx: dict) -> np.ndarray:
    k = max(1.0, float(efx.get("drive", 1)))
    curve = efx.get("curve") or "soft"
    xc = np.clip(x, -1.0, 1.0)
    if curve == "hard":
        y = np.tanh(xc * k * 2) / math.tanh(k * 2)
    elif curve == "fuzz":
        a = np.abs(xc * k * 1.5)
        y = np.sign(xc) * ((1 - np.exp(-a)) / (1 - math.exp(-k * 1.5)))
    else:
        y = np.tanh(xc * k) / math.tanh(k)
    return np.clip(y, -1.0, 1.0)


def _soft_gate(x: np.ndarray, gate: dict) -> np.ndarray:
    """Tarayici gate worklet'inin kare tabanli karsiligi (yumusak genisletici)."""
    sens01 = _clamp(float(gate.get("sens01", 0.5)), 0.0, 1.0)
    decay01 = _clamp(float(gate.get("decay01", 0.5)), 0.0, 1.0)
    thr_db = -55 + 40 * sens01
    release_s = 0.05 + 0.45 * decay01
    hop = 240  # 5 ms @48k
    n_frames = int(np.ceil(len(x) / hop)) or 1
    gains = np.ones(n_frames)
    env = 1.0
    atk = 1 - math.exp(-1.0 / (0.005 * SR / hop))
    rel = 1 - math.exp(-1.0 / (release_s * SR / hop))
    for i in range(n_frames):
        chunk = x[i * hop:(i + 1) * hop]
        rms = float(np.sqrt(np.mean(chunk.astype(np.float64) ** 2))) if chunk.size else 0.0
        db = 20 * math.log10(max(rms, 1e-9))
        if db >= thr_db:
            target = 1.0
        else:
            target = min(10 ** (-min(60.0, thr_db - db) / 20), env)
        coef = atk if target > env else rel
        env += (target - env) * coef
        gains[i] = env
    centers = (np.arange(n_frames) * hop + hop / 2)
    sample_gains = np.interp(np.arange(len(x)), centers, gains)
    return x * sample_gains


def _lfo(n: int, rate: float, sr: int = SR) -> np.ndarray:
    return np.sin(2 * math.pi * rate * np.arange(n) / sr)


def _var_delay(x: np.ndarray, delay_samples: np.ndarray) -> np.ndarray:
    idx = np.arange(len(x), dtype=np.float64) - delay_samples
    return np.interp(idx, np.arange(len(x), dtype=np.float64), x, left=0.0, right=0.0)


def _apply_mod_numpy(x: np.ndarray, mod: dict) -> np.ndarray:
    mtype = mod.get("type")
    depth = float(mod.get("depth", 0.5))
    mix = float(mod.get("mix", 0.5))
    rate = float(mod.get("rate", 1.0))
    n = len(x)
    t = np.arange(n) / SR
    if mtype == "tremolo":
        return x * (1 - depth / 2 + (depth / 2) * _lfo(n, rate))
    if mtype == "vibrato":
        d = (0.006 + 0.003 * depth * np.sin(2 * math.pi * rate * t)) * SR
        return _var_delay(x, d)
    if mtype == "detune":
        fixed = _var_delay(x, np.full(n, 0.012 * SR))
        swept = _var_delay(x, 0.012 * SR + 0.004 * depth * SR * np.sin(2 * math.pi * rate * t))
        wet = (fixed + swept) / 2
        return x * (1 - mix * 0.5) + mix * wet
    if mtype == "rotary":
        d = 0.005 * SR + 0.002 * depth * SR * np.sin(2 * math.pi * rate * t)
        wet = _var_delay(x, d) * (1 - 0.25 * depth + 0.25 * depth * np.sin(math.pi * rate * t))
        return x * (1 - mix * 0.5) + mix * wet
    if mtype == "chorus":
        d = (0.02 + 0.005 * depth * np.sin(2 * math.pi * rate * t)) * SR
        wet = _var_delay(x, d)
        return x * (1 - mix * 0.5) + mix * wet
    if mtype == "flanger":
        d = (0.005 + 0.002 * depth * np.sin(2 * math.pi * rate * t)) * SR
        wet = _var_delay(x, d)
        return x * (1 - mix * 0.5) + mix * wet
    return x


def _ir_gain_comp_db(ir_path: Path) -> float:
    x = _decode48(ir_path)
    if x.size == 0:
        return 0.0
    mag = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    freqs = np.fft.rfftfreq(len(x), 1.0 / SR)
    targets = np.exp(np.linspace(math.log(100), math.log(5000), 64))
    vals = []
    for f in targets:
        i = int(np.argmin(np.abs(freqs - f)))
        vals.append(mag[i])
    mean_mag = float(np.mean(vals)) if vals else 0.0
    if mean_mag <= 0:
        return 0.0
    db = 20 * math.log10(mean_mag / len(x) * 2)
    return _clamp(-db, -12.0, 12.0)


def _mono_wav48(src: Path, workdir: Path) -> Path:
    h = hashlib.sha256(str(src).encode()).hexdigest()[:12]
    out = Path(workdir) / f"ir-{h}.wav"
    if out.exists():
        return out
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-ar", str(SR), "-ac", "1", str(out)]
    r = subprocess.run(cmd, capture_output=True, timeout=300)
    if r.returncode != 0:
        raise RenderError(f"IR donusturulemedi: {r.stderr.decode('utf-8', 'replace')[-200:]}")
    return out


def _run_nam(x: np.ndarray, model_path: Path, workdir: Path) -> np.ndarray:
    node = shutil.which("node") or os.getenv("NAM_NODE_BIN", "")
    if not node:
        raise RenderError("node bulunamadi (NAM_NODE_BIN ayarlayin)")
    script = Path(__file__).resolve().parent / "nam_render.mjs"
    in_raw = Path(workdir) / "nam-in.raw"
    out_raw = Path(workdir) / "nam-out.raw"
    x.astype(np.float32).tofile(in_raw)
    cmd = [node, str(script), str(model_path), str(in_raw), str(out_raw)]
    r = subprocess.run(cmd, capture_output=True, timeout=900)
    if r.returncode != 0:
        tail = r.stderr.decode("utf-8", "replace")[-400:]
        raise RenderError(f"NAM render hatasi: {tail}")
    y = np.fromfile(out_raw, dtype=np.float32).astype(np.float64)
    if y.size == 0:
        raise RenderError("NAM ciktisi bos")
    return y


def _plugin(pb, name: str, **kw):
    cls = getattr(pb, name)
    try:
        return cls(**kw)
    except TypeError:
        obj = cls()
        for k, v in kw.items():
            try:
                setattr(obj, k, v)
            except Exception:  # noqa: BLE001
                pass
        return obj


def _run_board(plugins, x: np.ndarray):
    if not plugins:
        return x
    from pedalboard import Pedalboard

    board = Pedalboard(plugins)
    y = board(x[None, :].astype(np.float32), SR)
    return np.asarray(y[0], dtype=np.float64)


def _demo_dir() -> Path:
    here = Path(__file__).resolve().parent
    for c in (here / "static" / "preview", here.parent / "frontend" / "public" / "preview"):
        if c.exists():
            return c
    return here / "static" / "preview"


CAB_IR_FILES = {"mesa": "mesa.ir", "celestion": "celestion.ir", "eminence": "eminence.ir", "ampeg": "ampeg.ir"}
CAB_KEYS = {
    "JAZZ 212": "celestion", "BLACK 112": "eminence", "TWEED 410": "eminence",
    "TWEED 112": "eminence", "TWIN 212": "eminence", "CUSTOM 412": "celestion",
    "CALI 112": "mesa", "BLUE 112": "celestion", "BLUE 212": "celestion",
    "GREEN 412": "celestion", "G12L 412": "celestion", "T75 412": "celestion",
    "V30 412": "mesa", "SLO 412": "mesa", "HBE 412": "mesa", "RECT 412": "mesa",
    "BOTM 412": "mesa", "VIBRO 212": "eminence", "EVL 112": "eminence",
    "BUTQ 212": "eminence", "SUPER 212": "eminence", "BRIT 212": "celestion",
    "DC 212": "celestion", "G12M 412": "celestion", "UBER 412": "mesa",
    "YK 412": "mesa", "COLLECTION": "mesa",
}


def _resolve_ir(cab_name: str, workdir: Path) -> Path:
    key = CAB_KEYS.get(str(cab_name or "").strip().upper(), "mesa")
    fname = CAB_IR_FILES[key]
    override = nam_models.models_dir() / "irs" / fname
    if override.exists():
        return override
    return _mono_wav48(_demo_dir() / "irs" / fname, workdir)


def _resolve_reverb_ir(rtype: str, workdir: Path) -> Path:
    fname = {"room": "room.ir", "hall": "hall.ir", "plate": "plate.ir",
             "spring": "spring.ir"}.get(rtype, "room.ir")
    override = nam_models.models_dir() / "reverb" / fname
    src = override if override.exists() else _demo_dir() / "reverbs" / fname
    return _mono_wav48(src, workdir)


def render_wav(spec: dict, di_path, out_path, workdir) -> dict:
    import pedalboard as pb
    from pedalboard.io import AudioFile

    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    params = map_chain(spec, renderer.catalog_payload())
    x = _decode48(di_path)
    if params.get("gate"):
        x = _soft_gate(x, params["gate"])

    # Pedalboard seg1: kompresor
    seg1 = []
    cmp_ = params.get("cmp")
    if cmp_:
        seg1.append(_plugin(pb, "Compressor", threshold_db=cmp_["threshold"], ratio=cmp_["ratio"],
                            attack_ms=cmp_["attack"] * 1000, release_ms=cmp_["release"] * 1000))
        seg1.append(_plugin(pb, "Gain", gain_db=cmp_["makeupDb"]))
    x = _run_board(seg1, x)

    # Drive (numpy waveshaper, tarayici profilleriyle ayni)
    efx = params.get("efx")
    if efx and efx.get("profile") != "unsupported":
        x = _drive_shaper(x, efx)

    # Pedalboard seg2: ton + seviye + amfi giris trim
    seg2 = []
    if efx and efx.get("profile") != "unsupported":
        seg2.append(_plugin(pb, "LowpassFilter", cutoff_frequency_hz=float(efx["tone"])))
        if efx.get("profile") == "tubescreamer":
            seg2.append(_plugin(pb, "PeakFilter", cutoff_frequency_hz=800, gain_db=float(efx["midBoostDb"]), q=1.0))
        seg2.append(_plugin(pb, "Gain", gain_db=20 * math.log10(max(1e-4, float(efx.get("level", 1))))))
    if params["amp"]["on"]:
        seg2.append(_plugin(pb, "Gain", gain_db=float(params["amp"]["inputGainDb"])))
    x = _run_board(seg2, x)

    # Amfi (NAM, Node WASM)
    cab_baked = False
    if params["amp"]["on"]:
        model_path = nam_models.resolve_capture(params["amp"].get("model") or "")
        cab_baked = "cab" in nam_models.capture_gear_type(model_path)
        x = _run_nam(x, model_path, workdir)

    # Pedalboard seg3: amfi seviyesi + kabin + EQ'lar + pedalboard modlari
    seg3 = []
    if params["amp"]["on"]:
        seg3.append(_plugin(pb, "Gain", gain_db=float(params["amp"]["levelDb"])))
    cab = params["cab"]
    if cab.get("on") and not cab_baked:
        ir_path = _resolve_ir(cab.get("model") or "", workdir)
        comp_db = _ir_gain_comp_db(ir_path)
        seg3.append(_plugin(pb, "HighpassFilter", cutoff_frequency_hz=float(cab["lowCutHz"])))
        seg3.append(pb.Convolution(str(ir_path), 1.0))
        seg3.append(_plugin(pb, "Gain", gain_db=float(comp_db + cab["levelDb"])))
        seg3.append(_plugin(pb, "LowpassFilter", cutoff_frequency_hz=float(cab["highCutHz"])))
    if params["amp"]["on"]:
        eq = params["amp"]["eq"]
        seg3.append(_plugin(pb, "LowShelfFilter", cutoff_frequency_hz=100, gain_db=float(eq["bassDb"])))
        seg3.append(_plugin(pb, "PeakFilter", cutoff_frequency_hz=800, gain_db=float(eq["middleDb"]), q=0.7))
        seg3.append(_plugin(pb, "HighShelfFilter", cutoff_frequency_hz=3000, gain_db=float(eq["trebleDb"])))
        seg3.append(_plugin(pb, "PeakFilter", cutoff_frequency_hz=4500, gain_db=float(eq["presenceDb"]), q=0.7))
        seg3.append(_plugin(pb, "HighShelfFilter", cutoff_frequency_hz=6000, gain_db=float(eq["brightDb"])))
        seg3.append(_plugin(pb, "PeakFilter", cutoff_frequency_hz=700, gain_db=float(eq["cutDb"]), q=0.7))
        seg3.append(_plugin(pb, "HighShelfFilter", cutoff_frequency_hz=2000, gain_db=float(eq["toneDb"])))
    if params.get("eq"):
        for band in params["eq"]["bands"]:
            seg3.append(_plugin(pb, "PeakFilter", cutoff_frequency_hz=float(band["freq"]),
                                gain_db=float(band["gain"]), q=1.0))
    mod = params.get("mod")
    if mod and mod.get("supported"):
        if mod["type"] == "phaser":
            seg3.append(_plugin(pb, "Phaser", rate_hz=float(mod["rate"]), depth=float(mod["depth"]),
                                feedback=0.3, mix=float(mod["mix"])))
    x = _run_board(seg3, x)

    # Numpy modlari (tremolo/vibrato/detune/rotary/flanger)
    if mod and mod.get("supported") and mod["type"] in ("tremolo", "vibrato", "detune", "rotary", "flanger", "chorus"):
        x = _apply_mod_numpy(x, mod)

    # Delay (paralel wet/dry) + Reverb + limiter/master
    seg4 = []
    dly = params.get("dly")
    if dly:
        wet_db = 20 * math.log10(max(1e-4, float(dly["mix"])))
        wet_chain = pb.Pedalboard([
            _plugin(pb, "Delay", delay_seconds=float(dly["time"]), feedback=float(dly["feedback"]), mix=1.0),
            _plugin(pb, "LowpassFilter", cutoff_frequency_hz=float(dly["tone"])),
            _plugin(pb, "Gain", gain_db=float(wet_db)),
        ])
        seg4.append(pb.Mix([_plugin(pb, "Gain", gain_db=0.0), wet_chain]))
    rvb = params.get("rvb")
    reverb_mode = None
    if rvb:
        # Gercek IR konvolusyonu (tarayici ile ayni IR'lar): algoritmik reverb metalik halkasi yerine dogal kuyruk.
        ir_path = _resolve_reverb_ir(rvb["type"], workdir)
        wet = float(rvb["mix"])
        dry_db = 20 * math.log10(max(1e-4, 1.0 - wet * 0.5))
        wet_db = 20 * math.log10(max(1e-4, wet))
        wet_chain = pb.Pedalboard([
            pb.Convolution(str(ir_path), 1.0),
            _plugin(pb, "Gain", gain_db=float(wet_db)),
        ])
        seg4.append(pb.Mix([_plugin(pb, "Gain", gain_db=float(dry_db)), wet_chain]))
        reverb_mode = "convolution"
    seg4.append(_plugin(pb, "Limiter", threshold_db=-3.0))
    seg4.append(_plugin(pb, "Gain", gain_db=20 * math.log10(max(1e-4, float(params.get("master", 0.8))))))
    y = _run_board(seg4, x)

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with AudioFile(str(out_path), "w", SR, 1) as f:
        f.write(y[None, :].astype(np.float32))
    peak = float(np.max(np.abs(y))) if y.size else 0.0
    rms = float(np.sqrt(np.mean(y.astype(np.float64) ** 2))) if y.size else 0.0
    return {
        "duration_sec": round(len(y) / SR, 3),
        "peak_db": round(20 * math.log10(max(peak, 1e-12)), 1),
        "rms_db": round(20 * math.log10(max(rms, 1e-12)), 1),
        "cab_baked": cab_baked,
        "reverb_mode": reverb_mode,
    }

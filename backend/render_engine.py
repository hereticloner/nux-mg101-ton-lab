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

import asset_registry
import audio_metrics
import audio_metrics
import nam_models
import preview_spec
import renderer

SR = 48000


class RenderError(RuntimeError):
    pass


def _clamp(v, lo, hi):
    return min(hi, max(lo, v))


# --- Geriye dönük uyumluluk; tek üretici preview_spec.py ---

def map_chain(tone, catalog):
    return preview_spec.map_chain(tone, catalog)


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


def _convolution_raw_makeup_db(ir_path: Path) -> float:
    x = _decode48(ir_path)
    sum_squared = float(np.sum(x * x))
    if sum_squared < 1e-8:
        return 0.0
    # JUCE dosya IR'ını 0.125/sqrt(sum(x²)) ile normalize eder; ham IR seviyesini geri al.
    return 20 * math.log10(math.sqrt(sum_squared) / 0.125)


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


def _levels(x: np.ndarray) -> dict:
    return {"rms_db": round(audio_metrics.rms_db(x), 1), "peak_db": round(audio_metrics.peak_db(x), 1)}


def _demo_dir() -> Path:
    here = Path(__file__).resolve().parent
    for c in (here / "static" / "preview", here.parent / "frontend" / "public" / "preview"):
        if c.exists():
            return c
    return here / "static" / "preview"


def _resolve_ir(cab_asset: dict, workdir: Path) -> Path:
    return _mono_wav48(cab_asset["path"], workdir)


def _resolve_reverb_ir(rtype: str, workdir: Path) -> Path:
    fname = {"room": "room.ir", "hall": "hall.ir", "plate": "plate.ir",
             "spring": "spring.ir"}.get(rtype, "room.ir")
    override = nam_models.models_dir() / "reverb" / fname
    src = override if override.exists() else _demo_dir() / "reverbs" / fname
    return _mono_wav48(src, workdir)


def _levels(x: np.ndarray) -> dict:
    return {"rms_db": round(audio_metrics.rms_db(x), 1), "peak_db": round(audio_metrics.peak_db(x), 1)}


def render_wav(spec: dict, di_path, out_path, workdir) -> dict:
    import pedalboard as pb
    from pedalboard.io import AudioFile

    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    params = map_chain(spec, renderer.catalog_payload())
    assets = asset_registry.resolve_assets(spec)
    x = _decode48(di_path)
    stages = {"di": _levels(x)}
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
    stages["nam_input"] = _levels(x)
    if params["amp"]["on"]:
        model_path = assets["amp"]["path"]
        cab_baked = "cab" in assets["amp"]["gear_type"]
        x = _run_nam(x, model_path, workdir)
    stages["nam_output"] = _levels(x)

    # Pedalboard seg3: amfi seviyesi + kabin + EQ'lar + pedalboard modlari
    seg3 = []
    if params["amp"]["on"]:
        seg3.append(_plugin(pb, "Gain", gain_db=float(params["amp"]["levelDb"])))
    cab = params["cab"]
    if cab.get("on") and not cab_baked:
        ir_path = _resolve_ir(assets["cab"], workdir)
        comp_db = _convolution_raw_makeup_db(ir_path) + _ir_gain_comp_db(ir_path)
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
        wet_db = _convolution_raw_makeup_db(ir_path) + 20 * math.log10(max(1e-4, wet))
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
    stages["master"] = _levels(y)
    return {
        "duration_sec": round(len(y) / SR, 3),
        "peak_db": stages["master"]["peak_db"],
        "rms_db": stages["master"]["rms_db"],
        "cab_baked": cab_baked,
        "reverb_mode": reverb_mode,
        "stages": stages,
        "spec_version": preview_spec.PREVIEW_SPEC_VERSION,
        "asset_hashes": {kind: asset["sha256"] for kind, asset in assets.items()},
    }

"""Ses hazırlığı: ffmpeg decode (16 kHz mono), segment seçimi, DSP özellikleri.

Tek decode yolu ffmpeg'dir; WAV örnekleri elle parse edilmez (24-bit tuzağı).
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import wave
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

import db as dbmod

SR = 16000
TARGET_RMS_DB = -18.0
MAX_DECODE_SECONDS = 600
MAX_TOTAL_SEGMENT_SECONDS = 60.0


class AudioPrepError(RuntimeError):
    pass


@dataclass
class PreparedAudio:
    segments: list[Path] = field(default_factory=list)
    source_title: str | None = None
    peaks_path: Path | None = None
    source_path: Path | None = None


def _run(cmd: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, timeout=900)


def _download(url: str, workdir: Path):
    # Baslik ayri --skip-download cagrisina alinir: --print, indirmeyi atlatir.
    title = None
    t = _run([sys.executable, "-m", "yt_dlp", "--skip-download", "--print", "title",
              "--no-playlist", url])
    if t.returncode == 0:
        lines = [ln.strip() for ln in t.stdout.decode("utf-8", "replace").splitlines() if ln.strip()]
        title = lines[-1] if lines else None
    out_tpl = str(workdir / "source.%(ext)s")
    cmd = [sys.executable, "-m", "yt_dlp", "-x", "--audio-format", "wav",
           "-o", out_tpl, "--no-playlist", url]
    r = _run(cmd)
    if r.returncode != 0:
        tail = r.stderr.decode("utf-8", "replace")[-400:]
        raise AudioPrepError(f"ses indirilemedi: {tail}")
    wav = workdir / "source.wav"
    if not wav.exists():
        found = sorted(workdir.glob("source.*"))
        if not found:
            tail = r.stderr.decode("utf-8", "replace")[-300:]
            raise AudioPrepError(f"indirilen ses dosyasi bulunamadi: {tail}")
        wav = found[0]
    return wav, title


def _cached_download(url: str):
    key = hashlib.sha256(url.encode()).hexdigest()
    cdir = dbmod.data_dir() / "downloads" / key
    cdir.mkdir(parents=True, exist_ok=True)
    meta_path = cdir / "meta.json"
    wav = cdir / "source.wav"
    found = wav if wav.exists() else (sorted(cdir.glob("source.*")) or [None])[0]
    if found is not None and meta_path.exists():
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            return found, meta.get("title")
        except Exception:  # noqa: BLE001 - bozuk meta yeniden indirir
            pass
    path, title = _download(url, cdir)
    try:
        meta_path.write_text(json.dumps({"title": title, "file": path.name}), encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass
    return path, title


def _write_peaks(x: np.ndarray, out_path: Path) -> dict:
    win = int(SR * 0.1)
    peaks = []
    for i in range(0, len(x) - win + 1, win):
        peaks.append(float(np.max(np.abs(x[i:i + win])) / 32768.0))
    top = max(peaks) if peaks else 0.0
    if top > 0:
        peaks = [round(p / top, 4) for p in peaks]
    data = {"duration_sec": round(len(x) / SR, 2), "interval_sec": 0.1, "peaks": peaks}
    out_path.write_text(json.dumps(data), encoding="utf-8")
    return data


def _decode_s16(path: Path) -> np.ndarray:
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-t", str(MAX_DECODE_SECONDS),
           "-vn", "-ar", str(SR), "-ac", "1", "-f", "s16le", "-"]
    r = _run(cmd)
    if r.returncode != 0:
        tail = r.stderr.decode("utf-8", "replace")[-400:]
        raise AudioPrepError(f"ses cozulemedi: {tail}")
    x = np.frombuffer(r.stdout, dtype=np.int16).astype(np.float64)
    if x.size == 0:
        raise AudioPrepError("ses bos ya da cozulemedi")
    return x


def _loudest_start(x: np.ndarray, width_s: float, step_s: float = 5.0) -> int:
    w = int(SR * width_s)
    step = int(SR * step_s)
    if len(x) <= w:
        return 0
    energy = np.cumsum(np.concatenate(([0.0], x * x)))
    best_i, best_e = 0, -1.0
    for start in range(0, len(x) - w + 1, step):
        e = energy[start + w] - energy[start]
        if e > best_e:
            best_i, best_e = start, e
    return best_i


def _write_wav(path: Path, samples: np.ndarray) -> None:
    clipped = np.clip(np.round(samples), -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(clipped.tobytes())


def prepare(source: str, workdir) -> PreparedAudio:
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    title = None
    src_path = Path(source)
    if str(source).startswith(("http://", "https://")):
        src_path, title = _cached_download(str(source))
    x = _decode_s16(src_path)
    peaks_path = workdir / "peaks.json"
    _write_peaks(x, peaks_path)
    duration = len(x) / SR
    if duration <= MAX_TOTAL_SEGMENT_SECONDS:
        spans = [(0, len(x))]
    else:
        intro_end = min(len(x), int(SR * 15))
        loud = _loudest_start(x, 45)
        spans = [(0, intro_end), (loud, min(len(x), loud + int(SR * 45)))]
    segments: list[Path] = []
    target = 32768 * 10 ** (TARGET_RMS_DB / 20)
    for i, (a, b) in enumerate(spans):
        seg = x[a:b]
        rms = float(np.sqrt(np.mean(seg * seg))) or 1.0
        seg = seg * (target / rms)
        out = workdir / f"segment-{i}.wav"
        _write_wav(out, seg)
        segments.append(out)
    return PreparedAudio(segments=segments, source_title=title, peaks_path=peaks_path, source_path=src_path)


def prepare_section(source_path, start_sec, duration_sec, workdir) -> PreparedAudio:
    """Kullanicinin sectigi araligi tek segmente cevirir (5-45 sn clamp)."""
    workdir = Path(workdir)
    workdir.mkdir(parents=True, exist_ok=True)
    start = max(0.0, float(start_sec))
    dur = min(max(float(duration_sec), 5.0), 45.0)
    cmd = ["ffmpeg", "-v", "error", "-ss", str(start), "-i", str(source_path),
           "-t", str(dur), "-vn", "-ar", str(SR), "-ac", "1", "-f", "s16le", "-"]
    r = _run(cmd)
    if r.returncode != 0:
        tail = r.stderr.decode("utf-8", "replace")[-400:]
        raise AudioPrepError(f"bolum hazirlanamadi: {tail}")
    x = np.frombuffer(r.stdout, dtype=np.int16).astype(np.float64)
    if len(x) < SR // 2:
        raise AudioPrepError("secim araligi bos (dosya sonunu asiyor olabilir)")
    rms = float(np.sqrt(np.mean(x * x))) or 1.0
    seg = x * ((32768 * 10 ** (TARGET_RMS_DB / 20)) / rms)
    out = workdir / "segment-0.wav"
    _write_wav(out, seg)
    return PreparedAudio(segments=[out], source_path=Path(source_path))


def _read_wav_s16(path) -> np.ndarray:
    with wave.open(str(path)) as wf:
        raw = wf.readframes(wf.getnframes())
        if wf.getsampwidth() != 2:
            raise AudioPrepError("beklenmeyen wav formatı; prepare() çıktısı kullanılmalı")
    return np.frombuffer(raw, dtype=np.int16).astype(np.float64)


def dsp_features(wav_path) -> dict:
    x = _read_wav_s16(wav_path)
    rms = float(np.sqrt(np.mean(x * x))) if x.size else 0.0
    rms_db = 20 * np.log10(max(rms, 1e-9) / 32768.0)
    win, hop = 1024, 512
    window = np.hanning(win)
    frames = []
    for start in range(0, max(0, len(x) - win + 1), hop):
        frames.append(np.abs(np.fft.rfft(x[start:start + win] * window)))
    if not frames:
        return {"tempo_bpm": None, "rms_db": float(rms_db),
                "band_energy": {"low": 0.0, "mid": 0.0, "high": 0.0},
                "spectral_centroid_hz": 0.0}
    mag = np.mean(np.stack(frames), axis=0)
    freqs = np.fft.rfftfreq(win, 1.0 / SR)
    def band(lo, hi):
        m = (freqs >= lo) & (freqs < hi)
        return float(np.mean(mag[m])) if m.any() else 0.0
    bands = {"low": band(20, 250), "mid": band(250, 2000), "high": band(2000, 8000)}
    total = sum(bands.values()) or 1.0
    bands = {k: v / total for k, v in bands.items()}
    centroid = float(np.sum(freqs * mag) / max(np.sum(mag), 1e-9))

    # tempo: onset zarfi otokorelasyonu
    energy = np.log1p(np.sum(np.stack(frames) ** 2, axis=1))
    onset = np.clip(np.diff(energy, prepend=energy[:1]), 0, None)
    onset = onset - np.mean(onset)
    tempo = None
    if len(onset) > 16 and np.max(onset) > 0:
        ac = np.correlate(onset, onset, mode="full")[len(onset) - 1:]
        frames_per_sec = SR / hop
        lo_lag = int(frames_per_sec * 60 / 200)   # 200 BPM
        hi_lag = int(frames_per_sec * 60 / 40)    # 40 BPM
        hi_lag = min(hi_lag, len(ac) - 2)
        if hi_lag > lo_lag:
            window = ac[lo_lag:hi_lag + 1]
            peak = np.max(window)
            # en kisa guclu tepe (oktat hatasini onler)
            lag = lo_lag + int(np.argmax(window))
            for i in range(1, len(window) - 1):
                if window[i] >= 0.7 * peak and window[i] >= window[i - 1] and window[i] >= window[i + 1]:
                    lag = lo_lag + i
                    break
            # parabolik ince ayar
            if 0 < lag < len(ac) - 1:
                a, b, c = ac[lag - 1], ac[lag], ac[lag + 1]
                denom = (a - 2 * b + c)
                shift = 0.5 * (a - c) / denom if denom != 0 else 0.0
            else:
                shift = 0.0
            tempo = float(60 * frames_per_sec / (lag + shift))
            if not (40 <= tempo <= 200):
                tempo = None
    return {"tempo_bpm": tempo, "rms_db": float(rms_db),
            "band_energy": bands, "spectral_centroid_hz": centroid}

"""Preview paritesi için numpy tabanlı ölçümler."""
from __future__ import annotations

import numpy as np


def _db(value: float) -> float:
    return 20 * np.log10(max(float(value), 1e-12))


def rms_db(samples) -> float:
    x = np.asarray(samples, dtype=np.float64)
    if not np.all(np.isfinite(x)):
        raise ValueError("ses sonlu örnekler içermeli")
    return _db(np.sqrt(np.mean(x * x))) if x.size else -240.0


def peak_db(samples) -> float:
    x = np.asarray(samples, dtype=np.float64)
    if not np.all(np.isfinite(x)):
        raise ValueError("ses sonlu örnekler içermeli")
    return _db(np.max(np.abs(x))) if x.size else -240.0


def null_metrics(reference, candidate, max_lag: int = 4800) -> dict:
    ref = np.asarray(reference, dtype=np.float64)
    cand = np.asarray(candidate, dtype=np.float64)
    if ref.ndim != 1 or cand.ndim != 1 or not len(ref) or not len(cand):
        raise ValueError("null metrikleri mono, boş olmayan ses ister")
    n = len(ref) + len(cand)
    fft_len = 1 << (n - 1).bit_length()
    corr = np.fft.irfft(
        np.fft.rfft(cand, fft_len) * np.conj(np.fft.rfft(ref, fft_len)), fft_len,
    )
    max_lag = min(int(max_lag), len(ref) - 1, len(cand) - 1)
    indexes = np.concatenate((np.arange(max_lag + 1), np.arange(fft_len - max_lag, fft_len)))
    lag = int(indexes[np.argmax(corr[indexes])])
    if lag > fft_len // 2:
        lag -= fft_len
    if lag >= 0:
        a, b = ref[:min(len(ref), len(cand) - lag)], cand[lag:lag + len(ref)]
    else:
        a, b = ref[-lag:-lag + len(cand)], cand[:min(len(cand), len(ref) + lag)]
    a = a[:len(b)]
    b = b[:len(a)]
    residual = a - b
    residual_db = rms_db(residual) - rms_db(a)
    norm = float(np.linalg.norm(a) * np.linalg.norm(b))
    correlation = float(np.dot(a, b) / norm) if norm else 1.0
    return {"lag_samples": lag, "residual_db": residual_db, "correlation": correlation}


def spectral_mae_db(reference, candidate, sr: int = 48000,
                    lo_hz: float = 80, hi_hz: float = 8000, bands: int = 64) -> float:
    ref = np.asarray(reference, dtype=np.float64)
    cand = np.asarray(candidate, dtype=np.float64)
    n = min(len(ref), len(cand))
    if n < 2:
        raise ValueError("spektrum için en az iki örnek gerekli")
    ref, cand = ref[:n], cand[:n]
    window = np.hanning(n)
    ref_mag = np.abs(np.fft.rfft(ref * window))
    cand_mag = np.abs(np.fft.rfft(cand * window))
    freqs = np.fft.rfftfreq(n, 1 / sr)
    targets = np.exp(np.linspace(np.log(lo_hz), np.log(hi_hz), bands))
    floor = max(float(np.max(ref_mag)), float(np.max(cand_mag)), 1e-12) * 1e-12
    ref_db = 20 * np.log10(np.maximum(np.interp(targets, freqs, ref_mag), floor))
    cand_db = 20 * np.log10(np.maximum(np.interp(targets, freqs, cand_mag), floor))
    return float(np.mean(np.abs(ref_db - cand_db)))


def first_arrival(samples, threshold_db: float = -60) -> int | None:
    x = np.abs(np.asarray(samples, dtype=np.float64))
    if not x.size or not np.max(x):
        return None
    threshold = np.max(x) * 10 ** (threshold_db / 20)
    found = np.flatnonzero(x >= threshold)
    return int(found[0]) if len(found) else None

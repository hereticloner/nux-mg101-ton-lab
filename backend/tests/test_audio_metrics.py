"""Preview v2 ses ölçümleri."""
import json
from pathlib import Path
import subprocess
import sys
import wave

import numpy as np
import pytest

import audio_metrics


def test_level_metrics_handle_silence_and_sine():
    assert audio_metrics.rms_db(np.zeros(16)) == -240.0
    assert audio_metrics.peak_db(np.zeros(16)) == -240.0
    x = 0.5 * np.sin(2 * np.pi * 100 * np.arange(4800) / 48000)
    assert audio_metrics.peak_db(x) == pytest.approx(-6.0206, abs=0.01)
    assert audio_metrics.rms_db(x) == pytest.approx(-9.0309, abs=0.01)


def test_null_metrics_aligns_delayed_identical_signal():
    ref = np.sin(2 * np.pi * 440 * np.arange(2000) / 48000)
    candidate = np.zeros(len(ref) + 20)
    candidate[7:7 + len(ref)] = ref
    result = audio_metrics.null_metrics(ref, candidate, max_lag=12)

    assert result["lag_samples"] == 7
    assert result["residual_db"] < -200
    assert result["correlation"] == pytest.approx(1.0)


def test_spectral_mae_and_first_arrival():
    sr = 48000
    t = np.arange(sr) / sr
    one = np.sin(2 * np.pi * 1000 * t)
    two = np.sin(2 * np.pi * 2000 * t)
    assert audio_metrics.spectral_mae_db(one, one, sr) == pytest.approx(0, abs=1e-9)
    assert audio_metrics.spectral_mae_db(one, two, sr) > 1

    impulse = np.zeros(1000)
    impulse[137] = 0.5
    assert audio_metrics.first_arrival(impulse, threshold_db=-20) == 137
    assert audio_metrics.first_arrival(impulse, threshold_db=1) is None


def test_metrics_reject_non_finite_input():
    with pytest.raises(ValueError, match="sonlu"):
        audio_metrics.rms_db(np.array([0.0, np.nan]))


def test_compare_preview_audio_cli(tmp_path):
    def write_wav(path, samples):
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(48000)
            w.writeframes((samples * 32767).astype("<i2").tobytes())

    reference = np.sin(2 * np.pi * 440 * np.arange(4800) / 48000) * 0.25
    candidate = np.concatenate((np.zeros(7), reference))
    ref_path = tmp_path / "reference.wav"
    cand_path = tmp_path / "candidate.wav"
    write_wav(ref_path, reference)
    write_wav(cand_path, candidate)

    script = Path(__file__).resolve().parents[2] / "scripts" / "compare_preview_audio.py"
    result = subprocess.run(
        [sys.executable, str(script), str(ref_path), str(cand_path)],
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["null"]["lag_samples"] == 7
    assert report["null"]["correlation"] == pytest.approx(1.0, abs=0.001)
    assert report["spectral_mae_db"] < 0.1
    assert report["first_arrival_samples"] == {"reference": report["first_arrival_samples"]["reference"],
                                              "candidate": report["first_arrival_samples"]["reference"] + 7}

"""audio_prep testleri: decode yolu ffmpeg, segment ve DSP özellikleri."""
import math
import struct
import wave
from pathlib import Path

import pytest

import audio_prep


def _write_wav16(path: Path, samples, sr=16000):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b"".join(struct.pack("<h", int(max(-32768, min(32767, v)))) for v in samples))


def _write_wav24(path: Path, samples, sr=16000):
    def enc(v):
        v = int(max(-8388608, min(8388607, v)))
        return v.to_bytes(3, "little", signed=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(3)
        w.setframerate(sr)
        w.writeframes(b"".join(enc(v) for v in samples))


def _sine(freq, seconds, sr=16000, amp=0.2):
    return [amp * 32767 * math.sin(2 * math.pi * freq * i / sr) for i in range(int(sr * seconds))]


def test_prepare_24bit_decodes_via_ffmpeg(tmp_path):
    src = tmp_path / "sine24.wav"
    _write_wav24(src, [int(v * 256) for v in _sine(440, 2)])
    out = audio_prep.prepare(str(src), tmp_path / "work")
    assert out.segments and out.segments[0].exists()
    feats = audio_prep.dsp_features(out.segments[0])
    assert feats["rms_db"] == pytest.approx(-18.0, abs=2.0)


def test_tempo_click_track(tmp_path):
    sr = 16000
    samples = [0] * (sr * 8)
    for t in range(0, 8 * sr, sr // 2):  # 120 BPM tıklama
        for i in range(200):
            if t + i < len(samples):
                samples[t + i] = 20000 if i == 0 else int(20000 * (1 - i / 200))
    src = tmp_path / "click.wav"
    _write_wav16(src, samples, sr)
    out = audio_prep.prepare(str(src), tmp_path / "work")
    feats = audio_prep.dsp_features(out.segments[0])
    assert feats["tempo_bpm"] == pytest.approx(120, rel=0.08)


def test_download_title_call_skips_download_and_download_has_no_print(tmp_path, monkeypatch):
    calls = []

    class R:
        def __init__(self, rc=0, out="", err=""):
            self.returncode = rc
            self.stdout = out.encode()
            self.stderr = err.encode()

    def fake_run(cmd):
        calls.append(list(cmd))
        if "--skip-download" in cmd:
            return R(out="Bir Sarkı\n")
        # indirme cagrisi: dosyayi olustur
        (tmp_path / "source.wav").write_bytes(b"RIFFfake")
        return R()

    monkeypatch.setattr(audio_prep, "_run", fake_run)
    path, title = audio_prep._download("https://youtube.com/watch?v=x", tmp_path)
    assert title == "Bir Sarkı"
    assert path.name == "source.wav"
    download_calls = [c for c in calls if "--skip-download" not in c]
    assert download_calls and "--print" not in download_calls[0]


def test_prepare_section_uses_offset_and_clamps(tmp_path):
    sr = 16000
    samples = [0] * (5 * sr) + [int(0.3 * 32767 * math.sin(2 * math.pi * 440 * i / sr)) for i in range(5 * sr)]
    src = tmp_path / "mixed.wav"
    _write_wav16(src, samples, sr)
    out = audio_prep.prepare_section(str(src), 8.0, 45.0, tmp_path / "work")
    assert len(out.segments) == 1
    with wave.open(str(out.segments[0])) as w:
        dur = w.getnframes() / w.getframerate()
    assert dur == pytest.approx(2.0, abs=0.3)  # dosya sonuna kisitli
    feats = audio_prep.dsp_features(out.segments[0])
    assert feats["rms_db"] == pytest.approx(-18.0, abs=2.0)


def test_peaks_cover_duration(tmp_path):
    src = tmp_path / "sine3.wav"
    _write_wav16(src, _sine(440, 3))
    out = audio_prep.prepare(str(src), tmp_path / "work")
    assert out.peaks_path is not None and out.peaks_path.exists()
    import json
    data = json.loads(out.peaks_path.read_text())
    assert data["duration_sec"] == pytest.approx(3.0, abs=0.6)
    assert len(data["peaks"]) == pytest.approx(30, abs=3)
    assert all(0.0 <= p <= 1.0 for p in data["peaks"])


def test_download_cache_reused(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    calls = {"n": 0}

    def fake_download(url, dest_dir):
        calls["n"] += 1
        p = Path(dest_dir) / "source.wav"
        _write_wav16(p, _sine(440, 2))
        return p, "Baslik"

    monkeypatch.setattr(audio_prep, "_download", fake_download)
    url = "https://youtube.com/watch?v=abc"
    audio_prep.prepare(url, tmp_path / "w1")
    audio_prep.prepare(url, tmp_path / "w2")
    assert calls["n"] == 1


def test_long_file_splits_into_two_segments(tmp_path):
    src = tmp_path / "long.wav"
    _write_wav16(src, _sine(220, 75))
    out = audio_prep.prepare(str(src), tmp_path / "work")
    assert len(out.segments) == 2
    total = 0.0
    for seg in out.segments:
        with wave.open(str(seg)) as w:
            total += w.getnframes() / w.getframerate()
    assert total <= 60.5

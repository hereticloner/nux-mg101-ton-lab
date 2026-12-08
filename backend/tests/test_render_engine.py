"""render_engine testleri: chainMap portu pinleri + düşük seviyeli render dumanı."""
import math
import struct
import wave

import pytest

import render_engine

CATALOG = {
    "blocks": [
        {"id": "amp", "models": [{"name": "BRIT 800", "params": [
            {"name": "gain", "min": 0, "max": 100}, {"name": "bass", "min": 0, "max": 100},
            {"name": "middle", "min": 0, "max": 100}, {"name": "treb", "min": 0, "max": 100},
            {"name": "pres", "min": 0, "max": 100}, {"name": "level", "min": 0, "max": 100},
        ]}]},
        {"id": "cab", "models": [{"name": "GREEN 412", "params": [
            {"name": "level", "min": 0, "max": 100}, {"name": "low_cut", "min": 0, "max": 100},
            {"name": "high_cut", "min": 0, "max": 100},
        ]}]},
        {"id": "efx", "models": [{"name": "T SCREAMER", "params": [
            {"name": "drive", "min": 0, "max": 100}, {"name": "tone", "min": 0, "max": 100},
            {"name": "level", "min": 0, "max": 100},
        ]}]},
        {"id": "gate", "models": [{"name": "NR", "params": [
            {"name": "sens", "min": 0, "max": 100}, {"name": "decay", "min": 0, "max": 100},
        ]}]},
        {"id": "eq", "models": [{"name": "6EQ", "params": [
            {"name": "parameter_0", "label": "100", "min": 0, "max": 100},
        ]}]},
        {"id": "cmp", "models": [{"name": "ROSE COMP", "params": [
            {"name": "sensitivity", "min": 0, "max": 100}, {"name": "output", "min": 0, "max": 100},
        ]}]},
        {"id": "mod", "models": [{"name": "CE-1", "params": [
            {"name": "rate", "min": 0, "max": 100}, {"name": "depth", "min": 0, "max": 100},
            {"name": "inten", "min": 0, "max": 100},
        ]}]},
        {"id": "dly", "models": [{"name": "ANALOG DELAY", "params": [
            {"name": "time", "min": 0, "max": 100}, {"name": "repeat", "min": 0, "max": 100},
            {"name": "level", "min": 0, "max": 100}, {"name": "tone", "min": 0, "max": 100},
        ]}]},
        {"id": "rvb", "models": [{"name": "ROOM", "params": [
            {"name": "decay", "min": 0, "max": 100}, {"name": "tone", "min": 0, "max": 100},
            {"name": "level", "min": 0, "max": 100},
        ]}]},
        {"id": "sr", "models": [{"name": "P.L", "params": [
            {"name": "patch_level", "min": 0, "max": 100},
        ]}]},
    ]
}


def _spec(**blocks):
    base = {
        "name": "TEST", "bpm": 120,
        "blocks": {
            "gate": {"on": True, "model": "NR", "knobs": {"sens": 50, "decay": 30}},
            "amp": {"on": True, "model": "BRIT 800",
                    "knobs": {"gain": 50, "bass": 50, "middle": 50, "treb": 50, "pres": 50, "level": 50}},
            "cab": {"on": True, "model": "GREEN 412", "knobs": {"level": 50, "low_cut": 0, "high_cut": 100}},
            "sr": {"knobs": {"patch_level": 75}},
        },
    }
    base["blocks"].update(blocks)
    return base


def test_map_chain_amp_gain_mid_is_zero_db():
    p = render_engine.map_chain(_spec(), CATALOG)
    assert p["amp"]["inputGainDb"] == pytest.approx(0, abs=0.01)
    assert p["amp"]["eq"]["bassDb"] == pytest.approx(0, abs=0.01)


def test_map_chain_efx_ts_profile():
    spec = _spec(efx={"on": True, "model": "T SCREAMER", "knobs": {"drive": 20, "tone": 55, "level": 70}})
    p = render_engine.map_chain(spec, CATALOG)
    assert p["efx"]["profile"] == "tubescreamer"
    assert p["efx"]["midBoostDb"] == 6


def test_map_chain_delay_time_from_bpm():
    spec = _spec(dly={"on": True, "model": "ANALOG DELAY",
                      "knobs": {"time": 50, "repeat": 50, "level": 50, "tone": 50}})
    p = render_engine.map_chain(spec, CATALOG)
    # (60/120) * (0.125 + 1.375*0.5) = 0.40625
    assert p["dly"]["time"] == pytest.approx(0.40625, abs=0.01)


def test_map_chain_cab_cuts():
    p = render_engine.map_chain(_spec(), CATALOG)
    assert p["cab"]["lowCutHz"] == pytest.approx(20, rel=0.05)
    assert p["cab"]["highCutHz"] == pytest.approx(20000, rel=0.05)


@pytest.mark.skipif(
    __import__("importlib.util", fromlist=["util"]).find_spec("pedalboard") is None,
    reason="pedalboard yok (yerel musl ortamı) - sunucu Debian'da kosulur",
)
def test_render_smoke_stubbed_nam(tmp_path, monkeypatch):
    sr = 48000
    di = tmp_path / "di.wav"
    with wave.open(str(di), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        frames = b"".join(
            struct.pack("<h", int(0.2 * 32767 * math.sin(2 * math.pi * 220 * i / sr)))
            for i in range(sr * 2)
        )
        w.writeframes(frames)

    def fake_nam(x, model_path, workdir):
        return x  # kimlik: zincirin geri kalani gercek pedalboard

    monkeypatch.setattr(render_engine, "_run_nam", fake_nam)
    out = tmp_path / "out.wav"
    metrics = render_engine.render_wav(_spec(), str(di), str(out), tmp_path)
    assert out.exists()
    assert metrics["duration_sec"] == pytest.approx(2.0, abs=0.1)
    assert metrics["peak_db"] <= 0.5


def test_soft_gate_attenuates_quiet_passes_loud():
    import numpy as np
    sr = 48000
    t = np.arange(sr * 2) / sr
    quiet = 0.001 * np.sin(2 * np.pi * 220 * t[:sr])
    loud = 0.3 * np.sin(2 * np.pi * 220 * t[:sr])
    x = np.concatenate([quiet, loud])
    y = render_engine._soft_gate(x, {"sens01": 0.5, "decay01": 0.5})
    in_q = float(np.sqrt(np.mean(quiet[sr // 2:] ** 2)))
    out_q = float(np.sqrt(np.mean(y[sr // 2:sr] ** 2)))
    out_l = float(np.sqrt(np.mean(y[sr:] ** 2)))
    in_l = float(np.sqrt(np.mean(loud ** 2)))
    assert 20 * np.log10(max(out_q, 1e-9) / in_q) < -15
    assert abs(20 * np.log10(out_l / in_l)) < 3


def test_drive_shaper_aliasing_low():
    import numpy as np
    sr = 48000
    t = np.arange(sr * 2) / sr
    x = 0.8 * np.sin(2 * np.pi * 1000 * t)
    y = render_engine._drive_shaper(x, {"drive": 31, "curve": "hard"})
    mag = np.abs(np.fft.rfft(y * np.hanning(len(y))))
    freqs = np.fft.rfftfreq(len(y), 1 / sr)
    total = float(np.sum(mag[(freqs > 100) & (freqs < 20000)] ** 2))
    harm = 0.0
    for k in range(1, 20):
        harm += float(np.sum(mag[np.abs(freqs - 1000 * k) < 30] ** 2))
    alias_ratio = 1 - harm / max(total, 1e-12)
    assert alias_ratio < 0.04, f"alias orani cok yuksek: {alias_ratio:.3f}"


@pytest.mark.skipif(
    __import__("importlib.util", fromlist=["util"]).find_spec("pedalboard") is None,
    reason="pedalboard yok (yerel musl ortamı)",
)
def test_reverb_is_convolution_tail_audible(tmp_path, monkeypatch):
    import numpy as np
    sr = 48000
    x = np.zeros(sr * 3, dtype=np.float32)
    x[4800] = 0.8
    di = tmp_path / "imp.wav"
    with wave.open(str(di), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
        w.writeframes((x * 32767).astype("<i2").tobytes())
    spec = _spec(rvb={"on": True, "model": "ROOM", "knobs": {"decay": 50, "tone": 50, "level": 60}},
                 amp={"on": False, "model": "BRIT 800", "knobs": {}},
                 cab={"on": False, "model": "GREEN 412", "knobs": {}})
    monkeypatch.setattr(render_engine, "_run_nam", lambda v, m, w: v)
    out = tmp_path / "out.wav"
    metrics = render_engine.render_wav(spec, str(di), str(out), tmp_path)
    assert metrics.get("reverb_mode") == "convolution"
    y = render_engine._decode48(out)
    tail = y[int(sr * 0.3):int(sr * 1.0)]
    tail_db = 20 * np.log10(max(1e-12, float(np.sqrt(np.mean(tail.astype(np.float64) ** 2)))))
    assert tail_db > -58, f"reverb kuyrugu duyulmuyor: {tail_db:.1f} dB"

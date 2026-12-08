#!/usr/bin/env python3
"""Deterministic synthetic reverb IRs for the MG-101 preview.

48 kHz stereo WAV, no external dependencies. Each tail is a seeded random-noise
field with an exponential decay envelope plus a handful of discrete early
reflection taps. Hall uses fewer, later taps and a longer decay than room.

Regenerate with: python3 generate.py
"""

import math
import random
import struct
import wave
from pathlib import Path

RATE = 48000
OUT = Path(__file__).resolve().parent

# seconds, PRNG seed, early-reflection count, tap window (s), decay tau (s), noise level
CONFIG = {
    "room": dict(seconds=1.2, seed=101, n_taps=18, tap_span=0.050, tau=0.22, noise=0.55),
    "hall": dict(seconds=3.8, seed=202, n_taps=11, tap_span=0.110, tau=0.85, noise=0.45),
}


def render(seconds, seed, n_taps, tap_span, tau, noise):
    n = int(RATE * seconds)
    channels = []
    for _ch in range(2):
        data = [0.0] * n
        rng = random.Random(seed)
        # early reflections: sparse taps, louder toward the front of the window
        for _ in range(n_taps):
            pos = int(rng.random() * tap_span * RATE)
            amp = (rng.random() * 2 - 1) * (0.8 - 0.6 * pos / (tap_span * RATE))
            if pos < n:
                data[pos] += amp
        # exponentially damped diffuse tail
        for i in range(n):
            env = math.exp(-i / (tau * RATE))
            data[i] += noise * rng.uniform(-1, 1) * env
        peak = max(abs(v) for v in data) or 1.0
        scale = 0.9 / peak
        channels.append([max(-1.0, min(1.0, v * scale)) for v in data])
    return channels


def write_wav(path, channels):
    n = len(channels[0])
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(RATE)
        frames = bytearray()
        for i in range(n):
            for ch in channels:
                frames += struct.pack("<h", int(ch[i] * 32767))
        w.writeframes(bytes(frames))


def main():
    for name, cfg in CONFIG.items():
        channels = render(**cfg)
        path = OUT / f"{name}.ir"
        write_wav(path, channels)
        with wave.open(str(path), "rb") as w:
            frames, rate = w.getnframes(), w.getframerate()
            print(f"{name}.ir: {w.getnchannels()}ch {rate}Hz {frames}frames "
                  f"({frames / rate:.2f}s)")


if __name__ == "__main__":
    main()

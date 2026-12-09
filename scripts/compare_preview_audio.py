#!/usr/bin/env python3
"""İki WAV render'ını Preview v2 ölçümleriyle karşılaştırır."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(BACKEND))

import audio_metrics  # noqa: E402
import render_engine  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference")
    parser.add_argument("candidate")
    parser.add_argument("--max-lag", type=int, default=4800, help="saniye değil, örnek sayısı")
    args = parser.parse_args()

    try:
        reference = render_engine._decode48(Path(args.reference))
        candidate = render_engine._decode48(Path(args.candidate))
        null = audio_metrics.null_metrics(reference, candidate, max_lag=args.max_lag)
        lag = null["lag_samples"]
        if lag >= 0:
            spectral_ref = reference[:min(len(reference), len(candidate) - lag)]
            spectral_cand = candidate[lag:lag + len(spectral_ref)]
        else:
            spectral_cand = candidate[:min(len(candidate), len(reference) + lag)]
            spectral_ref = reference[-lag:-lag + len(spectral_cand)]
        report = {
            "reference": {
                "samples": len(reference),
                "rms_db": audio_metrics.rms_db(reference),
                "peak_db": audio_metrics.peak_db(reference),
            },
            "candidate": {
                "samples": len(candidate),
                "rms_db": audio_metrics.rms_db(candidate),
                "peak_db": audio_metrics.peak_db(candidate),
            },
            "null": null,
            "spectral_mae_db": audio_metrics.spectral_mae_db(spectral_ref, spectral_cand),
            "first_arrival_samples": {
                "reference": audio_metrics.first_arrival(reference),
                "candidate": audio_metrics.first_arrival(candidate),
            },
        }
    except Exception as exc:  # noqa: BLE001 - CLI hatası JSON olarak raporlanır
        print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        return 1

    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

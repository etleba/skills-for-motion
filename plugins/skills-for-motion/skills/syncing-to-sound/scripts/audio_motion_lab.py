#!/usr/bin/env python3
"""Analyse PCM WAV for RMS, onset candidates, time-based following and numeric AV correlation."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from _audio_core import (best_correlation_lag, follow_values, pick_transients,
                         read_pcm_wav, rms_rows, tempo_candidates)


def analyse(args: argparse.Namespace) -> dict:
    source = read_pcm_wav(args.wav)
    rows = rms_rows(source["samples"], source["sample_rate"], args.window_ms,
                    args.hop_ms, args.origin_s)
    transients = pick_transients(rows, args.threshold, args.min_separation_ms)
    follower = follow_values([row["rms"] for row in rows], args.hop_ms / 1000.0,
                             args.attack_ms, args.release_ms,
                             args.gate_on, args.gate_off)
    for row, followed in zip(rows, follower["rows"]):
        row["follower"] = followed["follower"]
        row["gate"] = followed["gate"]
    result = {
        "status": "PASS",
        "operation": "analyse",
        "source": {k: source[k] for k in ("path", "sample_rate", "channels",
                                            "sample_width_bytes", "frames")},
        "analysis": {
            "window_ms": args.window_ms,
            "hop_ms": args.hop_ms,
            "timestamp": "window-centre",
            "origin_s": args.origin_s,
            "transient_threshold": args.threshold,
            "min_separation_ms": args.min_separation_ms,
            "attack_ms": args.attack_ms,
            "release_ms": args.release_ms,
            "gate_on": args.gate_on,
            "gate_off": args.gate_off,
        },
        "envelope": rows,
        "transients": transients,
        "tempo_candidates": tempo_candidates(rows, args.min_bpm, args.max_bpm, args.top_tempo),
        "interpretation": "RMS/onset/tempo rows are signal diagnostics, not loudness, semantic accents or musical ground truth."
    }
    return result


def compare_visual(result: dict, compare_path: str, max_lag_samples: int) -> None:
    data = json.loads(Path(compare_path).read_text(encoding="utf-8"))
    visual = data.get("visual_envelope")
    if not isinstance(visual, list) or len(visual) < 2:
        raise ValueError("compare JSON requires visual_envelope with at least two numeric values")
    audio = [row["onset_strength"] for row in result["envelope"]]
    best = best_correlation_lag(audio, visual, int(data.get("max_lag_samples", max_lag_samples)))
    if best is not None:
        best["lag_seconds"] = best["lag_samples"] * result["analysis"]["hop_ms"] / 1000.0
    result["visual_sync"] = best


def self_test() -> dict:
    rate = 1000
    samples = [0.0] * 1600
    for start, amplitude in ((300, 0.8), (900, 0.6)):
        for i in range(start, start + 40):
            samples[i] = amplitude
    rows = rms_rows(samples, rate, 20, 10)
    peaks = pick_transients(rows, 0.05, 100)
    f10 = follow_values([1.0] * 10, 0.01, 100, 100)
    f20 = follow_values([1.0] * 5, 0.02, 100, 100)
    h = follow_values([0.0, 0.8, 0.55, 0.45, 0.2], 0.01, 0, 0, 0.6, 0.3)
    corr = best_correlation_lag([0, 1, 0], [0, 1, 0], 1)
    checks = {
        "two_separated_transients": len(peaks) == 2,
        "time_constant_hop_invariance": abs(f10["rows"][-1]["follower"] - f20["rows"][-1]["follower"]) < 1e-12,
        "hysteresis_holds_band": [row["gate"] for row in h["rows"]] == [False, True, True, True, False],
        "zero_lag_correlation": corr is not None and corr["lag_samples"] == 0,
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL",
            "operation": "self-test", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wav")
    parser.add_argument("--compare-json")
    parser.add_argument("--window-ms", type=float, default=25.0)
    parser.add_argument("--hop-ms", type=float, default=10.0)
    parser.add_argument("--origin-s", type=float, default=0.0)
    parser.add_argument("--threshold", type=float, default=0.0)
    parser.add_argument("--min-separation-ms", type=float, default=0.0)
    parser.add_argument("--attack-ms", type=float, default=0.0)
    parser.add_argument("--release-ms", type=float, default=0.0)
    parser.add_argument("--gate-on", type=float)
    parser.add_argument("--gate-off", type=float)
    parser.add_argument("--min-bpm", type=int, default=50)
    parser.add_argument("--max-bpm", type=int, default=200)
    parser.add_argument("--top-tempo", type=int, default=5)
    parser.add_argument("--max-lag-samples", type=int, default=50)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            result = self_test()
        else:
            if not args.wav:
                parser.error("--wav is required unless --self-test is used")
            result = analyse(args)
            if args.compare_json:
                compare_visual(result, args.compare_json, args.max_lag_samples)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        result = {"status": "FAIL", "operation": "analyse", "error": str(exc)}
        print(json.dumps(result, indent=2, sort_keys=True))
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result.get("status") == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())

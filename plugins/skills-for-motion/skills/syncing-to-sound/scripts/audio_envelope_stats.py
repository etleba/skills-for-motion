#!/usr/bin/env python3
"""Analyse numeric audio samples with explicit sample rate, window/hop and dynamic cue settings."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from _audio_core import follow_values, normalise_samples, pick_transients, rms_rows


def analyse(data: dict, args: argparse.Namespace) -> dict:
    if not isinstance(data, dict) or not isinstance(data.get("samples"), list):
        raise ValueError("input JSON requires a samples array")
    samples = normalise_samples(data["samples"])
    sample_rate = args.sample_rate if args.sample_rate is not None else data.get("sample_rate")
    if sample_rate is None:
        raise ValueError("sample_rate is required in input JSON or --sample-rate")
    sample_rate = float(sample_rate)
    window = int(args.window)
    hop = int(args.hop if args.hop is not None else args.window)
    if sample_rate <= 0 or window < 1 or hop < 1:
        raise ValueError("sample_rate must be > 0 and window/hop must be >= 1 sample")
    window_ms = 1000.0 * window / sample_rate
    hop_ms = 1000.0 * hop / sample_rate
    rows = rms_rows(samples, sample_rate, window_ms, hop_ms, args.origin_s)
    transients = pick_transients(rows, args.threshold, args.min_separation_ms)
    follower = follow_values([row["rms"] for row in rows], hop / sample_rate,
                             args.attack_ms, args.release_ms, args.gate_on, args.gate_off)
    for row, followed in zip(rows, follower["rows"]):
        row["follower"] = followed["follower"]
        row["gate"] = followed["gate"]
    return {
        "status": "PASS",
        "operation": "audio-envelope-stats",
        "sample_rate": sample_rate,
        "channel_interpretation": data.get("channel_interpretation", "caller-supplied sample stream"),
        "timeline_origin_s": args.origin_s,
        "window_samples": window,
        "hop_samples": hop,
        "window_ms": window_ms,
        "hop_ms": hop_ms,
        "timestamp": "window-centre",
        "attack_ms": args.attack_ms,
        "release_ms": args.release_ms,
        "gate_on": args.gate_on,
        "gate_off": args.gate_off,
        "transient_threshold": args.threshold,
        "min_separation_ms": args.min_separation_ms,
        "rows": rows,
        "transients": transients,
        "interpretation": "RMS and derivative peaks are signal descriptors, not loudness or semantic importance."
    }


def self_test() -> dict:
    args = argparse.Namespace(sample_rate=1000.0, window=20, hop=10, origin_s=0.0,
                              threshold=0.05, min_separation_ms=80.0,
                              attack_ms=50.0, release_ms=120.0,
                              gate_on=0.2, gate_off=0.1)
    samples = [0.0] * 800
    for start in (200, 600):
        for i in range(start, start + 30):
            samples[i] = 0.8
    result = analyse({"samples": samples, "sample_rate": 1000}, args)
    checks = {
        "sample_rate_preserved": result["sample_rate"] == 1000.0,
        "window_hop_preserved": result["window_samples"] == 20 and result["hop_samples"] == 10,
        "transients_selected": len(result["transients"]) == 2,
        "follower_emitted": all("follower" in row for row in result["rows"]),
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL",
            "operation": "self-test", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?")
    parser.add_argument("--sample-rate", type=float)
    parser.add_argument("--window", type=int, default=1024, help="analysis window in samples")
    parser.add_argument("--hop", type=int, help="analysis hop in samples; defaults to --window")
    parser.add_argument("--origin-s", type=float, default=0.0)
    parser.add_argument("--threshold", type=float, default=0.0)
    parser.add_argument("--min-separation-ms", type=float, default=0.0)
    parser.add_argument("--attack-ms", type=float, default=0.0)
    parser.add_argument("--release-ms", type=float, default=0.0)
    parser.add_argument("--gate-on", type=float)
    parser.add_argument("--gate-off", type=float)
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            result = self_test()
        else:
            if not args.input:
                parser.error("input JSON is required unless --self-test is used")
            data = json.loads(Path(args.input).read_text(encoding="utf-8"))
            result = analyse(data, args)
        text = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            output = Path(args.output)
            if output.exists() and not args.force:
                raise ValueError(f"output exists; use --force to replace: {output}")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(text, encoding="utf-8")
        print(text, end="")
        return 0 if result.get("status") == "PASS" else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "FAIL", "operation": "audio-envelope-stats",
                          "error": str(exc)}, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

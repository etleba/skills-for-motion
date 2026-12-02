#!/usr/bin/env python3
"""Preview/write a bounded 16-bit mono PCM-WAV vocal double with delay, gain and stereo placement."""
from __future__ import annotations

import argparse
import json
import math
import tempfile
import wave
from pathlib import Path


def read_mono16(path: Path) -> tuple[int, list[float]]:
    with wave.open(str(path), "rb") as src:
        channels = src.getnchannels()
        width = src.getsampwidth()
        rate = src.getframerate()
        compression = src.getcomptype()
        frames = src.getnframes()
        raw = src.readframes(frames)
    if channels != 1 or width != 2 or compression != "NONE" or rate <= 0:
        raise ValueError("input must be mono 16-bit uncompressed PCM WAV")
    if not raw:
        raise ValueError("input WAV contains no frames")
    values = [int.from_bytes(raw[i:i + 2], "little", signed=True) / 32768.0
              for i in range(0, len(raw), 2)]
    return rate, values


def pan_gains(pan: float) -> tuple[float, float]:
    if not -1.0 <= pan <= 1.0:
        raise ValueError("pan must be in -1..1")
    angle = (pan + 1.0) * math.pi / 4.0
    return math.cos(angle), math.sin(angle)


def rms(values: list[float]) -> float:
    return math.sqrt(math.fsum(x * x for x in values) / len(values)) if values else 0.0


def build_mix(primary: list[float], double: list[float], rate: int, delay_ms: float,
              primary_gain: float, double_gain: float, primary_pan: float,
              double_pan: float) -> tuple[list[tuple[float, float]], dict]:
    if delay_ms < 0:
        raise ValueError("delay_ms must be >= 0; swap source roles for an anticipatory double")
    if primary_gain < 0 or double_gain < 0:
        raise ValueError("gains must be >= 0")
    delay_samples = round(rate * delay_ms / 1000.0)
    p_left, p_right = pan_gains(primary_pan)
    d_left, d_right = pan_gains(double_pan)
    length = max(len(primary), delay_samples + len(double))
    output: list[tuple[float, float]] = []
    peak = 0.0
    clipped = 0
    mono_fold: list[float] = []
    for i in range(length):
        p = primary[i] if i < len(primary) else 0.0
        j = i - delay_samples
        d = double[j] if 0 <= j < len(double) else 0.0
        left = primary_gain * p * p_left + double_gain * d * d_left
        right = primary_gain * p * p_right + double_gain * d * d_right
        peak = max(peak, abs(left), abs(right))
        if abs(left) > 1.0 or abs(right) > 1.0:
            clipped += int(abs(left) > 1.0) + int(abs(right) > 1.0)
        output.append((max(-1.0, min(1.0, left)), max(-1.0, min(1.0, right))))
        mono_fold.append((left + right) / 2.0)
    diagnostics = {
        "delay_ms": delay_ms,
        "delay_samples": delay_samples,
        "preclip_peak": peak,
        "clipped_channel_samples": clipped,
        "mono_fold_rms_preclip": rms(mono_fold),
        "primary_rms": rms(primary),
    }
    return output, diagnostics


def encode_stereo16(rows: list[tuple[float, float]]) -> bytes:
    raw = bytearray()
    for left, right in rows:
        for value in (left, right):
            sample = max(-32768, min(32767, round(value * 32767.0)))
            raw.extend(int(sample).to_bytes(2, "little", signed=True))
    return bytes(raw)


def run(args: argparse.Namespace) -> dict:
    primary_path = Path(args.primary)
    double_path = Path(args.double) if args.double else primary_path
    output_path = Path(args.output)
    if output_path.resolve() in {primary_path.resolve(), double_path.resolve()}:
        raise ValueError("output must not overwrite an input WAV")
    if output_path.exists() and not args.force:
        raise ValueError(f"output exists; use --force to replace: {output_path}")
    primary_rate, primary = read_mono16(primary_path)
    double_rate, double = read_mono16(double_path)
    if primary_rate != double_rate:
        raise ValueError("primary and double sample rates must match")
    rows, diagnostics = build_mix(primary, double, primary_rate, args.delay_ms,
                                  args.primary_gain, args.double_gain,
                                  args.primary_pan, args.double_pan)
    same_source = primary_path.resolve() == double_path.resolve()
    result = {
        "status": "PREVIEW" if not args.write else "PASS",
        "operation": "vocal-double",
        "primary": str(primary_path.resolve()),
        "double": str(double_path.resolve()),
        "same_source": same_source,
        "sample_rate": primary_rate,
        "output": str(output_path.resolve()),
        "output_frames": len(rows),
        "primary_gain": args.primary_gain,
        "double_gain": args.double_gain,
        "primary_pan": args.primary_pan,
        "double_pan": args.double_pan,
        "diagnostics": diagnostics,
        "comb_interference_risk": bool(same_source and args.delay_ms > 0 and args.double_gain > 0),
        "limitations": [
            "This helper performs no pitch shift, formant/timbre change or independent performance synthesis.",
            "Mono compatibility is a production listening decision; mono_fold_rms_preclip is only a numeric diagnostic.",
        ],
        "write_required": not args.write,
    }
    if args.write:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(output_path), "wb") as dst:
            dst.setnchannels(2)
            dst.setsampwidth(2)
            dst.setframerate(primary_rate)
            dst.writeframes(encode_stereo16(rows))
        with wave.open(str(output_path), "rb") as check:
            if check.getnchannels() != 2 or check.getsampwidth() != 2 or check.getframerate() != primary_rate:
                raise ValueError("post-write WAV validation failed")
        result["bytes"] = output_path.stat().st_size
    return result


def self_test() -> dict:
    with tempfile.TemporaryDirectory(prefix="vocal-double-") as tmp:
        source = Path(tmp) / "voice.wav"
        output = Path(tmp) / "double.wav"
        with wave.open(str(source), "wb") as dst:
            dst.setnchannels(1); dst.setsampwidth(2); dst.setframerate(1000)
            values = [round(12000 * math.sin(2 * math.pi * 50 * i / 1000)) for i in range(200)]
            dst.writeframes(b"".join(int(v).to_bytes(2, "little", signed=True) for v in values))
        args = argparse.Namespace(primary=str(source), double=None, output=str(output),
                                  delay_ms=20.0, primary_gain=0.6, double_gain=0.4,
                                  primary_pan=-0.3, double_pan=0.3,
                                  write=False, force=False)
        preview = run(args)
        args.write = True
        written = run(args)
        with wave.open(str(output), "rb") as check:
            shape_ok = check.getnchannels() == 2 and check.getnframes() == 220
        write_exists = output.is_file()
    checks = {
        "preview_non_mutating": preview["status"] == "PREVIEW" and preview["write_required"],
        "write": written["status"] == "PASS" and write_exists,
        "delay_length": shape_ok,
        "risk_flag": written["comb_interference_risk"] is True,
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL",
            "operation": "self-test", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--primary")
    parser.add_argument("--double", help="optional separate mono WAV; defaults to the primary source")
    parser.add_argument("--output")
    parser.add_argument("--delay-ms", type=float, default=20.0)
    parser.add_argument("--primary-gain", type=float, default=0.7)
    parser.add_argument("--double-gain", type=float, default=0.5)
    parser.add_argument("--primary-pan", type=float, default=-0.25)
    parser.add_argument("--double-pan", type=float, default=0.25)
    parser.add_argument("--write", action="store_true")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            result = self_test()
        else:
            if not args.primary or not args.output:
                parser.error("--primary and --output are required unless --self-test is used")
            result = run(args)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0 if result.get("status") in {"PASS", "PREVIEW"} else 1
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "FAIL", "operation": "vocal-double",
                          "error": str(exc)}, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

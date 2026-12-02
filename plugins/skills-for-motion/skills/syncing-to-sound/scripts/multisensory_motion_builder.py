#!/usr/bin/env python3
"""Build reactive motion keyframes, speech cues or haptic pulse maps from explicit inputs."""
from __future__ import annotations

import argparse
import json
import math
import tempfile
import wave
from pathlib import Path
from typing import Any

from _audio_core import follow_values, read_pcm_wav, rms_rows


def finite(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric")
    out = float(value)
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def build_reactive(args: argparse.Namespace) -> dict:
    if args.gamma <= 0:
        raise ValueError("gamma must be > 0")
    source = read_pcm_wav(args.input)
    rows = rms_rows(source["samples"], source["sample_rate"], args.window_ms, args.hop_ms,
                    args.timeline_origin_s)
    followed = follow_values([row["rms"] for row in rows], args.hop_ms / 1000.0,
                             args.attack_ms, args.release_ms, args.gate_on, args.gate_off)
    keyframes = []
    for row, state in zip(rows, followed["rows"]):
        value = args.base + args.gain * (max(0.0, state["follower"]) ** args.gamma)
        keyframes.append({"time_s": row["centre_s"], "value": value,
                          "source_rms": row["rms"], "follower": state["follower"],
                          "gate": state["gate"]})
    return {
        "status": "PASS",
        "operation": "reactive",
        "property": args.property,
        "source": {k: source[k] for k in ("path", "sample_rate", "channels", "frames")},
        "analysis": {"window_ms": args.window_ms, "hop_ms": args.hop_ms,
                     "timeline_origin_s": args.timeline_origin_s,
                     "attack_ms": args.attack_ms, "release_ms": args.release_ms,
                     "gate_on": args.gate_on, "gate_off": args.gate_off},
        "mapping": {"base": args.base, "gain": args.gain, "gamma": args.gamma},
        "keyframes": keyframes,
    }


def build_speech(args: argparse.Namespace) -> dict:
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    words = data.get("words", data) if isinstance(data, dict) else data
    if not isinstance(words, list) or not words:
        raise ValueError("speech input requires a non-empty words array")
    if args.lead < 0 or args.tail < 0 or args.default_duration < 0:
        raise ValueError("lead, tail and default_duration must be >= 0")
    cues = []
    seen = set()
    for index, word in enumerate(words):
        if not isinstance(word, dict):
            raise ValueError(f"words[{index}] must be an object")
        ident = str(word.get("id", f"w{index}"))
        if ident in seen:
            raise ValueError(f"duplicate word id: {ident}")
        seen.add(ident)
        start = finite(word.get("start"), f"{ident}.start")
        end = finite(word.get("end", start + args.default_duration), f"{ident}.end")
        if end < start:
            raise ValueError(f"{ident}: end must be >= start")
        cues.append({"id": ident, "text": str(word.get("text", "")),
                     "enter": max(0.0, start - args.lead), "accent": start,
                     "hold_end": end, "exit": end + args.tail})
    cues.sort(key=lambda row: (row["accent"], row["id"]))
    return {"status": "PASS", "operation": "speech-cues", "cues": cues,
            "interpretation": "Generated boundaries follow supplied word timing; semantic emphasis remains an authored decision."}


def build_haptics(args: argparse.Namespace) -> dict:
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    cues = data.get("cues", data) if isinstance(data, dict) else data
    if not isinstance(cues, list) or not cues:
        raise ValueError("haptic input requires a non-empty cues array")
    if args.duration_ms < 0 or not 0 <= args.strength <= 1:
        raise ValueError("duration_ms must be >= 0 and strength must be in 0..1")
    fallback = getattr(args, "fallback", None)
    if fallback is None and isinstance(data, dict):
        fallback = data.get("fallback")
    disable_supported = getattr(args, "disable_supported", None)
    if disable_supported is None and isinstance(data, dict):
        disable_supported = data.get("disable_supported")
    require_fallback = bool(getattr(args, "require_fallback", False) or
                            (isinstance(data, dict) and data.get("require_fallback", False)))
    require_disable_control = bool(getattr(args, "require_disable_control", False) or
                                   (isinstance(data, dict) and data.get("require_disable_control", False)))
    pulses = []
    seen = set()
    for index, cue in enumerate(cues):
        if not isinstance(cue, dict):
            raise ValueError(f"cues[{index}] must be an object")
        ident = str(cue.get("id", f"pulse-{index}"))
        if ident in seen:
            raise ValueError(f"duplicate cue id: {ident}")
        seen.add(ident)
        time_s = finite(cue.get("time", cue.get("start")), f"cues[{index}].time") + args.offset
        duration = finite(cue.get("duration_ms", args.duration_ms), f"cues[{index}].duration_ms")
        strength = finite(cue.get("strength", args.strength), f"cues[{index}].strength")
        if duration < 0 or not 0 <= strength <= 1:
            raise ValueError(f"cues[{index}]: duration must be >= 0 and strength in 0..1")
        pulses.append({"id": ident, "start": time_s, "duration_ms": duration,
                       "amplitude": strength, "actuator": str(cue.get("actuator", args.actuator)),
                       "purpose": str(cue.get("purpose", ""))})
    return {"status": "PASS", "operation": "haptics", "pulses": pulses,
            "fallback": fallback, "disable_supported": disable_supported,
            "require_fallback": require_fallback,
            "require_disable_control": require_disable_control,
            "interpretation": "This is a portable pulse map, not target-device actuation or felt-intensity validation."}


def write_result(result: dict, output_path: str, force: bool) -> None:
    output = Path(output_path)
    if output.exists() and not force:
        raise ValueError(f"output exists; use --force to replace: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def self_test() -> dict:
    with tempfile.TemporaryDirectory(prefix="audio-motion-builder-") as tmp:
        wav_path = Path(tmp) / "tone.wav"
        with wave.open(str(wav_path), "wb") as dst:
            dst.setnchannels(1); dst.setsampwidth(2); dst.setframerate(1000)
            values = [0] * 100 + [20000] * 100 + [0] * 100
            raw = b"".join(int(v).to_bytes(2, "little", signed=True) for v in values)
            dst.writeframes(raw)
        args = argparse.Namespace(input=str(wav_path), property="scale", window_ms=20.0,
                                  hop_ms=10.0, timeline_origin_s=1.25,
                                  attack_ms=50.0, release_ms=120.0,
                                  gate_on=0.2, gate_off=0.1, gamma=1.0, base=1.0, gain=0.5)
        reactive = build_reactive(args)
        words_path = Path(tmp) / "words.json"
        words_path.write_text(json.dumps({"words": [{"id": "w1", "text": "Hello", "start": 0.2, "end": 0.5}]}), encoding="utf-8")
        speech = build_speech(argparse.Namespace(input=str(words_path), lead=0.05, tail=0.08,
                                                 default_duration=0.3))
        haptic_path = Path(tmp) / "haptics.json"
        haptic_path.write_text(json.dumps({"cues": [{"id": "impact", "time": 0.4,
                                                       "strength": 0.8, "purpose": "confirmation"}]}),
                               encoding="utf-8")
        haptics = build_haptics(argparse.Namespace(input=str(haptic_path), offset=0.0,
                                                   duration_ms=35.0, strength=0.7, actuator="default",
                                                   fallback="visual state", disable_supported=True,
                                                   require_fallback=True, require_disable_control=True))
    checks = {
        "reactive_keyframes": len(reactive["keyframes"]) > 10,
        "time_based_parameters": reactive["analysis"]["attack_ms"] == 50.0,
        "timeline_origin_preserved": reactive["analysis"]["timeline_origin_s"] == 1.25 and reactive["keyframes"][0]["time_s"] > 1.25,
        "gate_emitted": any(row["gate"] is True for row in reactive["keyframes"]),
        "speech_branch": speech["cues"][0]["accent"] == 0.2 and speech["cues"][0]["exit"] == 0.58,
        "haptic_branch": haptics["pulses"][0]["id"] == "impact" and haptics["fallback"] == "visual state" and haptics["disable_supported"] is True,
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL",
            "operation": "self-test", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    sub = parser.add_subparsers(dest="command")

    reactive = sub.add_parser("reactive", help="map a PCM WAV RMS envelope to motion keyframes")
    reactive.add_argument("--input", required=True)
    reactive.add_argument("--property", default="scale")
    reactive.add_argument("--window-ms", type=float, default=25.0)
    reactive.add_argument("--hop-ms", type=float, default=10.0)
    reactive.add_argument("--timeline-origin-s", type=float, default=0.0)
    reactive.add_argument("--attack-ms", type=float, default=0.0)
    reactive.add_argument("--release-ms", type=float, default=0.0)
    reactive.add_argument("--gate-on", type=float)
    reactive.add_argument("--gate-off", type=float)
    reactive.add_argument("--gamma", type=float, default=1.0)
    reactive.add_argument("--base", type=float, default=1.0)
    reactive.add_argument("--gain", type=float, default=0.35)
    reactive.add_argument("--output", required=True)
    reactive.add_argument("--force", action="store_true")
    reactive.set_defaults(fn=build_reactive)

    speech = sub.add_parser("speech-cues", help="turn supplied word timing into enter/accent/hold/exit cues")
    speech.add_argument("--input", required=True)
    speech.add_argument("--lead", type=float, default=0.06)
    speech.add_argument("--tail", type=float, default=0.08)
    speech.add_argument("--default-duration", type=float, default=0.3)
    speech.add_argument("--output", required=True)
    speech.add_argument("--force", action="store_true")
    speech.set_defaults(fn=build_speech)

    haptics = sub.add_parser("haptics", help="turn supplied cue times into a portable haptic pulse map")
    haptics.add_argument("--input", required=True)
    haptics.add_argument("--offset", type=float, default=0.0)
    haptics.add_argument("--duration-ms", type=float, default=35.0)
    haptics.add_argument("--strength", type=float, default=0.7)
    haptics.add_argument("--actuator", default="default")
    haptics.add_argument("--fallback")
    haptics.add_argument("--disable-supported", action="store_true", default=None)
    haptics.add_argument("--require-fallback", action="store_true")
    haptics.add_argument("--require-disable-control", action="store_true")
    haptics.add_argument("--output", required=True)
    haptics.add_argument("--force", action="store_true")
    haptics.set_defaults(fn=build_haptics)

    args = parser.parse_args()
    try:
        if args.self_test:
            result = self_test()
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0 if result["status"] == "PASS" else 1
        if not args.command:
            parser.error("choose an operator or --self-test")
        result = args.fn(args)
        write_result(result, args.output, args.force)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "FAIL", "operation": args.command or "builder",
                          "error": str(exc)}, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

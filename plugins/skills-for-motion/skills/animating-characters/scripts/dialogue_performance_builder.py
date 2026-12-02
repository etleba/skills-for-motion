#!/usr/bin/env python3
"""Build overlapping facial/body control envelopes from authored dialogue performance cues."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from _schema_check import require_valid


def num(value, label):
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def smooth01(x: float) -> float:
    x = max(0.0, min(1.0, x))
    return x * x * (3.0 - 2.0 * x)


def envelope(cue: dict, t: float) -> float:
    start = num(cue["start"], "cue.start")
    end = num(cue.get("end", start), "cue.end")
    if end < start:
        raise ValueError("cue end before start")
    attack = max(0.0, num(cue.get("attack", 0.05), "cue.attack"))
    release = max(0.0, num(cue.get("release", 0.08), "cue.release"))
    strength = num(cue.get("strength", 1.0), "cue.strength")
    if t < start - attack or t > end + release:
        return 0.0
    if t < start:
        return strength * smooth01((t - (start - attack)) / max(attack, 1e-12))
    if t <= end:
        return strength
    return strength * smooth01(1.0 - (t - end) / max(release, 1e-12))

def build(spec: dict) -> dict:
    fps = num(spec.get("fps", 24), "fps")
    if fps <= 0:
        raise ValueError("fps must be positive")
    cues = spec.get("cues")
    if not isinstance(cues, list) or not cues:
        raise ValueError("cues must be a non-empty array")
    neutral = {str(k): num(v, f"neutral.{k}") for k, v in spec.get("neutral", {}).items()}
    controls = set(neutral)
    duration = num(spec.get("duration", 0), "duration")
    for i, cue in enumerate(cues):
        if not isinstance(cue, dict) or not isinstance(cue.get("target"), dict):
            raise ValueError(f"cues[{i}] needs a target object")
        start = num(cue.get("start"), f"cues[{i}].start")
        end = num(cue.get("end", start), f"cues[{i}].end")
        release = max(0.0, num(cue.get("release", 0.08), f"cues[{i}].release"))
        duration = max(duration, end + release)
        controls.update(str(k) for k in cue["target"])
    if duration <= 0:
        raise ValueError("duration must be positive")

    sample_count = max(2, int(math.ceil(duration * fps)) + 1)
    rows = []
    for frame in range(sample_count):
        t = min(duration, frame / fps)
        values = dict(neutral)
        weighted = {name: [] for name in controls}
        additive = {name: 0.0 for name in controls}
        active = []
        for cue in cues:
            w = envelope(cue, t)
            if abs(w) <= 1e-12:
                continue
            active.append(str(cue.get("id", "cue")))
            mode = str(cue.get("mode", "blend"))
            priority = max(0.0, num(cue.get("priority", 1.0), "cue.priority"))
            for name, raw in cue["target"].items():
                target = num(raw, f"target.{name}")
                if mode == "additive":
                    additive[str(name)] += w * target
                elif mode == "blend":
                    weighted[str(name)].append((w * priority, target))
                else:
                    raise ValueError("cue mode must be blend or additive")
        for name in controls:
            base = neutral.get(name, 0.0)
            parts = weighted[name]
            if parts:
                total = sum(abs(w) for w, _ in parts)
                if total > 1e-12:
                    blend_strength = min(1.0, total)
                    target = sum(abs(w) * v for w, v in parts) / total
                    base = base + (target - base) * blend_strength
            values[name] = base + additive[name]
        rows.append({"frame": frame, "time": t, "controls": values, "active_cues": active})

    return {"tool": "dialogue_performance_builder", "fps": fps, "duration": duration,
            "controls": sorted(controls), "samples": rows,
            "note": "Authored cue envelopes build blocking controls; they do not infer phonemes, intention or acting from audio."}

def self_test() -> dict:
    spec = {"fps": 20, "duration": 0.6, "neutral": {"jaw": 0, "lip_close": 0}, "cues": [
        {"id": "vowel", "start": 0.1, "end": 0.3, "attack": 0.1, "release": 0.1,
         "target": {"jaw": 0.8}},
        {"id": "closure", "start": 0.28, "end": 0.36, "attack": 0.04, "release": 0.06,
         "priority": 2, "target": {"jaw": 0.2, "lip_close": 1.0}},
    ]}
    out = build(spec)
    assert out["samples"] and max(x["controls"]["lip_close"] for x in out["samples"]) > 0.8
    return {"status": "PASS", "samples": len(out["samples"])}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", nargs="?")
    ap.add_argument("--output")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        obj = self_test()
    elif args.input:
        spec = json.loads(Path(args.input).read_text(encoding="utf-8"))
        require_valid(spec, "dialogue-performance.schema.json")
        obj = build(spec)
    else:
        ap.error("input required")
    text = json.dumps(obj, indent=2, ensure_ascii=False) + "\n"
    if args.output:
        target = Path(args.output); target.parent.mkdir(parents=True, exist_ok=True); target.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
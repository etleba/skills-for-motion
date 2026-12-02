#!/usr/bin/env python3
"""Validate authored dialogue/performance cues against timebase, exposure and channel ownership."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path


def number(value, label):
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def frame_index(seconds: float, fps: float) -> int:
    value = seconds * fps
    return math.floor(value + 0.5) if value >= 0 else math.ceil(value - 0.5)


def analyze(spec: dict) -> dict:
    fps = number(spec.get("fps", 24), "fps")
    if fps <= 0:
        raise ValueError("fps must be positive")
    allow_negative = bool(spec.get("allow_negative_time", False))
    raw = spec.get("cues")
    if not isinstance(raw, list) or not raw:
        raise ValueError("cues must be a non-empty array")

    seen = set()
    cues = []
    findings = []
    for i, cue in enumerate(raw):
        if not isinstance(cue, dict):
            raise ValueError(f"cues[{i}] must be an object")
        ident = str(cue.get("id", "")).strip()
        if not ident:
            raise ValueError(f"cues[{i}].id is required")
        if ident in seen:
            raise ValueError(f"duplicate cue id: {ident}")
        seen.add(ident)
        start = number(cue.get("start"), f"cues[{i}].start")
        end = number(cue.get("end", start), f"cues[{i}].end")
        if end < start:
            raise ValueError(f"cue {ident} ends before it starts")
        if not allow_negative and start < 0:
            raise ValueError(f"cue {ident} starts before zero")
        channel = str(cue.get("channel", "speech"))
        speaker = str(cue.get("speaker", "default"))
        kind = str(cue.get("kind", "phrase"))
        offset = number(cue.get("visual_offset", 0), f"{ident}.visual_offset")
        visual_start = start + offset
        visual_end = end + offset
        sf = frame_index(visual_start, fps)
        ef = frame_index(visual_end, fps)
        if end > start and ef <= sf:
            findings.append({"level": "WARN", "code": "collapsed-exposure", "cue": ident,
                             "message": "non-zero cue collapses to one frame boundary at the declared fps"})
        cues.append({"id": ident, "speaker": speaker, "channel": channel, "kind": kind,
                     "start": start, "end": end, "duration": end - start,
                     "visual_offset": offset, "visual_start": visual_start,
                     "visual_end": visual_end, "start_frame": sf, "end_frame": ef,
                     "stress": number(cue.get("stress", 0), f"{ident}.stress")})

    cues.sort(key=lambda c: (c["visual_start"], c["visual_end"], c["id"]))
    groups = {}
    for cue in cues:
        key = (cue["speaker"], cue["channel"])
        groups.setdefault(key, []).append(cue)
    for (speaker, channel), rows in groups.items():
        for left, right in zip(rows, rows[1:]):
            if right["visual_start"] < left["visual_end"]:
                findings.append({"level": "WARN", "code": "same-channel-overlap",
                                 "speaker": speaker, "channel": channel,
                                 "left": left["id"], "right": right["id"],
                                 "overlap_seconds": left["visual_end"] - right["visual_start"]})

    status = "WARN" if findings else "PASS"
    return {"tool": "dialogue_cue_lint", "status": status, "fps": fps,
            "cues": cues, "findings": findings,
            "interpretation_boundary": "Cue arithmetic does not establish convincing articulation or acting."}


def emit(obj: dict, path: str | None) -> None:
    text = json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    else:
        print(text, end="")

def self_test() -> dict:
    spec = {"fps": 24, "cues": [
        {"id": "phrase", "kind": "phrase", "start": 0, "end": 0.8, "channel": "phrase"},
        {"id": "stress", "kind": "stress", "start": 0.22, "end": 0.34, "channel": "stress", "stress": 1},
    ]}
    out = analyze(spec)
    assert out["status"] == "PASS" and len(out["cues"]) == 2
    return {"status": "PASS", "checked": len(out["cues"])}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input", nargs="?", help="JSON cue specification")
    ap.add_argument("--output")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    try:
        if args.self_test:
            emit(self_test(), args.output)
        else:
            if not args.input:
                ap.error("input JSON is required unless --self-test")
            emit(analyze(json.loads(Path(args.input).read_text(encoding="utf-8"))), args.output)
        return 0
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(f"dialogue_cue_lint: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
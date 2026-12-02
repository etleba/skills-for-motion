#!/usr/bin/env python3
"""Build validated conditioning schedules, prompt-keyframe segments, reference packs and loop anchors."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import tempfile
from pathlib import Path


def load_json(path: str):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def positive_frames(value: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 2:
        raise ValueError("frames must be an integer >= 2")
    return value


def write_result(result: dict, path: str, force: bool) -> None:
    output = Path(path)
    if output.exists() and not force:
        raise ValueError(f"output exists; use --force to replace: {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def cmd_conditioning(args: argparse.Namespace) -> dict:
    frames = positive_frames(args.frames)
    data = load_json(args.input)
    controls = data.get("controls", data) if isinstance(data, dict) else data
    if not isinstance(controls, list) or not controls:
        raise ValueError("conditioning input requires a non-empty controls array")
    rows = []
    seen = set()
    for index, control in enumerate(controls):
        if not isinstance(control, dict):
            raise ValueError(f"controls[{index}] must be an object")
        ident = str(control.get("id", ""))
        if not ident or ident in seen:
            raise ValueError(f"controls[{index}].id must be unique and non-empty")
        seen.add(ident)
        start = control.get("start_frame", 0)
        end = control.get("end_frame", frames - 1)
        if isinstance(start, bool) or not isinstance(start, int) or isinstance(end, bool) or not isinstance(end, int):
            raise ValueError(f"{ident}: start_frame/end_frame must be integers")
        if not 0 <= start <= end < frames:
            raise ValueError(f"{ident}: frame range must satisfy 0 <= start <= end < frames")
        role = str(control.get("role", ""))
        kind = str(control.get("kind", ""))
        if not role or not kind:
            raise ValueError(f"{ident}: role and kind are required")
        weight = control.get("weight", 1.0)
        if isinstance(weight, bool) or not isinstance(weight, (int, float)) or not 0 <= weight <= 1:
            raise ValueError(f"{ident}.weight must be in 0..1")
        rows.append({"id": ident, "role": role, "kind": kind, "start_frame": start,
                     "end_frame": end, "weight": float(weight), "source": control.get("source")})
    rows.sort(key=lambda row: (row["start_frame"], row["end_frame"], row["id"]))
    return {"status": "PASS", "operation": "conditioning", "frames": frames,
            "controls": rows}

def cmd_prompt(args: argparse.Namespace) -> dict:
    frames = positive_frames(args.frames)
    data = load_json(args.input)
    keys = data.get("keyframes", data) if isinstance(data, dict) else data
    if not isinstance(keys, list) or len(keys) < 2:
        raise ValueError("prompt-keyframes input requires at least two keyframes")
    rows = []
    seen = set()
    for index, key in enumerate(keys):
        if not isinstance(key, dict):
            raise ValueError(f"keyframes[{index}] must be an object")
        frame = key.get("frame")
        if isinstance(frame, bool) or not isinstance(frame, int) or not 0 <= frame < frames:
            raise ValueError(f"keyframes[{index}].frame must be an integer in range")
        if frame in seen:
            raise ValueError(f"duplicate keyframe: {frame}")
        seen.add(frame)
        prompt = key.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError(f"keyframes[{index}].prompt must be non-empty")
        rows.append({"frame": frame, "prompt": prompt.strip(),
                     "invariants": key.get("invariants", []), "role": key.get("role")})
    rows.sort(key=lambda row: row["frame"])
    segments = [{"start_frame": a["frame"], "end_frame": b["frame"],
                 "start_prompt": a["prompt"], "end_prompt": b["prompt"]}
                for a, b in zip(rows, rows[1:])]
    return {"status": "PASS", "operation": "prompt-keyframes", "frames": frames,
            "keyframes": rows, "segments": segments}

def cmd_reference_pack(args: argparse.Namespace) -> dict:
    data = load_json(args.input)
    refs = data.get("references", data) if isinstance(data, dict) else data
    if not isinstance(refs, list) or not refs:
        raise ValueError("reference-pack input requires a non-empty references array")
    entries = []
    validated = []
    for index, ref in enumerate(refs):
        if not isinstance(ref, dict) or not isinstance(ref.get("path"), str):
            raise ValueError(f"references[{index}] requires path")
        path = Path(ref["path"])
        if not path.is_file():
            raise ValueError(f"reference file not found: {path}")
        role = str(ref.get("role", ""))
        if not role:
            raise ValueError(f"references[{index}].role is required")
        entries.append({"path": str(path.resolve()), "role": role,
                        "sha256": hashlib.sha256(path.read_bytes()).hexdigest()})
        validated.append((path, role))
    if importlib.util.find_spec("PIL") is None:
        return {"status": "NOT RUN", "operation": "reference-pack", "references": entries,
                "missing_dependency": "Pillow (PIL)",
                "interpretation": "Reference files and roles were validated, but no contact sheet was rendered."}
    from PIL import Image, ImageDraw
    images = []
    for path, role in validated:
        with Image.open(path) as opened:
            image = opened.convert("RGB")
            image.thumbnail((args.cell, args.cell))
            images.append((image.copy(), role, path.name))
    width = args.cell * len(images)
    sheet = Image.new("RGB", (width, args.cell + 24), "white")
    draw = ImageDraw.Draw(sheet)
    for i, (image, role, name) in enumerate(images):
        sheet.paste(image, (i * args.cell, 0))
        draw.text((i * args.cell + 2, args.cell + 4), f"{role}: {name}"[:40], fill="black")
    sheet_path = Path(args.sheet_output)
    if sheet_path.exists() and not args.force:
        raise ValueError(f"sheet output exists; use --force to replace: {sheet_path}")
    sheet_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(sheet_path)
    with Image.open(sheet_path) as check:
        if check.size != (width, args.cell + 24):
            raise ValueError("post-write contact-sheet validation failed")
    return {"status": "PASS", "operation": "reference-pack", "references": entries,
            "sheet_output": str(sheet_path.resolve()), "sheet_size": [width, args.cell + 24]}


def cmd_loop(args: argparse.Namespace) -> dict:
    frames = positive_frames(args.frames)
    data = load_json(args.input)
    keys = data.get("keyframes", data) if isinstance(data, dict) else data
    if not isinstance(keys, list) or len(keys) < 2:
        raise ValueError("loop-anchors input requires at least two keyframes")
    parsed = []
    seen = set()
    for index, key in enumerate(keys):
        if not isinstance(key, dict):
            raise ValueError(f"keyframes[{index}] must be an object")
        frame = key.get("frame")
        if isinstance(frame, bool) or not isinstance(frame, int) or not 0 <= frame < frames:
            raise ValueError(f"keyframes[{index}].frame must be an integer in range")
        if frame in seen:
            raise ValueError(f"duplicate keyframe: {frame}")
        seen.add(frame)
        parsed.append(dict(key))
    parsed.sort(key=lambda row: row["frame"])
    first, last = parsed[0], parsed[-1]
    if first["frame"] != 0 or last["frame"] != frames - 1:
        raise ValueError("loop anchors must include frame 0 and frame frames-1")
    return {"status": "PASS", "operation": "loop-anchors", "frames": frames,
            "start_anchor": first, "end_anchor": last,
            "conditioning_schedule": [{"frame": 0, "strength": 1.0},
                                      {"frame": frames // 2, "strength": args.mid_strength},
                                      {"frame": frames - 1, "strength": 1.0}],
            "interpretation": "Matching endpoint conditioning proposes a return state; it does not prove a continuous loop seam."}

def self_test() -> dict:
    with tempfile.TemporaryDirectory(prefix="generative-motion-builder-") as tmp:
        base = Path(tmp)
        controls = base / "controls.json"
        controls.write_text(json.dumps({"controls": [{"id": "pose", "kind": "image",
            "role": "identity", "start_frame": 0, "end_frame": 11, "weight": 0.8}]}), encoding="utf-8")
        keyframes = base / "keys.json"
        keyframes.write_text(json.dumps({"keyframes": [
            {"frame": 0, "prompt": "start", "invariants": ["subject"]},
            {"frame": 11, "prompt": "end", "invariants": ["subject"]}]}), encoding="utf-8")
        conditioning = cmd_conditioning(argparse.Namespace(input=str(controls), frames=12))
        prompted = cmd_prompt(argparse.Namespace(input=str(keyframes), frames=12))
        looped = cmd_loop(argparse.Namespace(input=str(keyframes), frames=12, mid_strength=0.4))
        optional = "AVAILABLE" if importlib.util.find_spec("PIL") else "NOT RUN"
    checks = {"conditioning": conditioning["controls"][0]["role"] == "identity",
              "prompt_segments": len(prompted["segments"]) == 1,
              "loop_schedule": looped["conditioning_schedule"][-1]["frame"] == 11,
              "optional_dependency_reported": optional in {"AVAILABLE", "NOT RUN"}}
    return {"status": "PASS" if all(checks.values()) else "FAIL", "operation": "self-test",
            "checks": checks, "reference_pack": optional}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true")
    sub = parser.add_subparsers(dest="command")
    conditioning = sub.add_parser("conditioning")
    conditioning.add_argument("--input", required=True)
    conditioning.add_argument("--frames", type=int, required=True)
    conditioning.add_argument("--output", required=True)
    conditioning.add_argument("--force", action="store_true")
    conditioning.set_defaults(fn=cmd_conditioning)

    prompt = sub.add_parser("prompt-keyframes")
    prompt.add_argument("--input", required=True)
    prompt.add_argument("--frames", type=int, required=True)
    prompt.add_argument("--output", required=True)
    prompt.add_argument("--force", action="store_true")
    prompt.set_defaults(fn=cmd_prompt)

    refs = sub.add_parser("reference-pack")
    refs.add_argument("--input", required=True)
    refs.add_argument("--cell", type=int, default=256)
    refs.add_argument("--sheet-output", required=True)
    refs.add_argument("--output", required=True)
    refs.add_argument("--force", action="store_true")
    refs.set_defaults(fn=cmd_reference_pack)

    loop = sub.add_parser("loop-anchors")
    loop.add_argument("--input", required=True)
    loop.add_argument("--frames", type=int, required=True)
    loop.add_argument("--mid-strength", type=float, default=0.35)
    loop.add_argument("--output", required=True)
    loop.add_argument("--force", action="store_true")
    loop.set_defaults(fn=cmd_loop)
    args = parser.parse_args()
    try:
        if args.self_test:
            result = self_test()
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0 if result["status"] == "PASS" else 1
        if not args.command:
            parser.error("choose an operator or --self-test")
        if args.command == "reference-pack" and args.cell < 32:
            raise ValueError("reference-pack --cell must be >= 32")
        if args.command == "loop-anchors" and not 0 <= args.mid_strength <= 1:
            raise ValueError("--mid-strength must be in 0..1")
        output = Path(args.output)
        if output.exists() and not args.force:
            raise ValueError(f"output exists; use --force to replace: {output}")
        if args.command == "reference-pack" and Path(args.sheet_output).resolve() == output.resolve():
            raise ValueError("reference-pack sheet and manifest outputs must be different files")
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

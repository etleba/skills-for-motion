#!/usr/bin/env python3
"""Validate explicit 3D interchange conventions, frame range and animation metadata."""
from __future__ import annotations
import argparse, json, math, sys, hashlib, statistics
from pathlib import Path
from _safe_output import emit_json_text
from typing import Any

TOOL='interchange_manifest_lint'
PURPOSE='Validate 3D interchange manifest conventions and required animation metadata.'
SELF_TEST={'format': 'gltf', 'units': 'meter', 'up_axis': 'Y', 'handedness': 'right', 'frame_rate': 24, 'start_frame': 1, 'end_frame': 48, 'source_version': 'scene-v3'}

def load_json(path: str) -> dict[str, Any]:
    try:
        data=json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError as e:
        raise ValueError(f"input does not exist: {path}") from e
    except json.JSONDecodeError as e:
        raise ValueError(f"invalid JSON at line {e.lineno}, column {e.colno}: {e.msg}") from e
    if not isinstance(data,dict): raise ValueError("input root must be an object")
    return data

def num(v,label):
    try: out=float(v)
    except (TypeError,ValueError) as e: raise ValueError(f"{label} must be numeric") from e
    if not math.isfinite(out): raise ValueError(f"{label} must be finite")
    return out


def whole(v,label):
    value=num(v,label)
    if not value.is_integer():
        raise ValueError(f"{label} must be an integer")
    return int(value)

def result(status, **payload):
    return {"tool":TOOL,"purpose":PURPOSE,"status":status,**payload,
            "interpretation_boundary":"This tool checks a deterministic mechanical contract only. Perceptual and aesthetic review remain required."}

def analyze(spec):
    req=["format","units","up_axis","handedness","frame_rate","start_frame","end_frame","source_version"]
    missing=[k for k in req if k not in spec or spec[k] in ("",None)]
    if missing:
        return result("FAIL",missing=missing,warnings=[],duration_frames=0,frame_rate=None)
    fps=num(spec["frame_rate"],"frame_rate")
    if fps <= 0: raise ValueError("frame_rate must be positive")
    start=whole(spec["start_frame"],"start_frame"); end=whole(spec["end_frame"],"end_frame")
    if end < start: raise ValueError("end_frame must be >= start_frame")
    warns=[]
    if str(spec.get("format","")).lower()=="gltf" and str(spec.get("up_axis","")).upper() not in ("Y","Y_UP"):
        warns.append("glTF commonly uses +Y up; verify conversion")
    return result("WARN" if warns else "PASS",missing=[],warnings=warns,duration_frames=end-start+1,duration_seconds=(end-start+1)/fps,frame_rate=fps)

def emit(payload, output, source=None, force=False):
    s=json.dumps(payload,indent=2,sort_keys=True,ensure_ascii=False)+"\n"
    emit_json_text(s, output, source, force)

def main():
    ap=argparse.ArgumentParser(description=PURPOSE)
    ap.add_argument("--input",help="JSON input contract")
    ap.add_argument("--output",help="optional JSON output path")
    ap.add_argument("--force",action="store_true",help="replace an existing output file")
    ap.add_argument("--self-test",action="store_true",help="run embedded deterministic fixture")
    args=ap.parse_args()
    if not args.self_test and not args.input:
        ap.error("provide --input FILE or --self-test")
    try:
        payload=analyze(SELF_TEST if args.self_test else load_json(args.input))
        emit(payload,args.output,None if args.self_test else args.input,args.force)
        return 1 if payload.get("status")=="FAIL" else 0
    except Exception as e:
        sys.stderr.write(f"{TOOL}: {e}\n"); return 2

if __name__=="__main__": raise SystemExit(main())

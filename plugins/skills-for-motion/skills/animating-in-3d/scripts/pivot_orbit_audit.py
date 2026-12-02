#!/usr/bin/env python3
"""Measure orbit-radius consistency around an authored 3D pivot."""
from __future__ import annotations
import argparse, json, math, sys, hashlib, statistics
from pathlib import Path
from _safe_output import emit_json_text
from typing import Any

TOOL='pivot_orbit_audit'
PURPOSE='Compute orbit radius consistency around an authored 3D pivot.'
SELF_TEST={'pivot': [0, 0, 0], 'points': [[1, 0, 0], [0, 1, 0], [-1, 0, 0]], 'tolerance': 0.001}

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

def result(status, **payload):
    return {"tool":TOOL,"purpose":PURPOSE,"status":status,**payload,
            "interpretation_boundary":"This tool checks a deterministic mechanical contract only. Perceptual and aesthetic review remain required."}

def analyze(spec):
    pivot=[num(x,"pivot") for x in spec.get("pivot",[])]
    pts=spec.get("points")
    if len(pivot)!=3 or not isinstance(pts,list) or len(pts)<2: raise ValueError("pivot[3] and at least two points required")
    d=[]
    for i,p in enumerate(pts):
        if not isinstance(p,list) or len(p)!=3: raise ValueError(f"points[{i}] must have 3 values")
        q=[num(x,f"points[{i}]") for x in p]
        d.append(math.sqrt(sum((q[j]-pivot[j])**2 for j in range(3))))
    mean=statistics.fmean(d); dev=max(abs(x-mean) for x in d)
    tol=num(spec.get("tolerance",1e-3),"tolerance")
    return result("PASS" if dev<=tol else "FAIL", radii=d, mean_radius=mean, max_deviation=dev, tolerance=tol)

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

#!/usr/bin/env python3
"""Measure 3D polyline arc length, segment distribution and speed implications."""
import argparse, json, math, sys, hashlib, statistics
from pathlib import Path
from _safe_output import emit_json_text
from typing import Any

TOOL='curve_arclength_profile'
PURPOSE='Measure 3D polyline arc length, segment distribution and speed implications.'
SELF_TEST={'points': [[0, 0, 0], [1, 0, 0], [1, 1, 0], [1, 1, 1]]}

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
    pts=spec.get("points")
    if not isinstance(pts,list) or len(pts)<2: raise ValueError("points requires at least two 3D points")
    p=[]
    for i,q in enumerate(pts):
        if not isinstance(q,list) or len(q)!=3: raise ValueError("each point must be 3D")
        p.append([num(x,f"points[{i}]") for x in q])
    seg=[math.sqrt(sum((p[i+1][j]-p[i][j])**2 for j in range(3))) for i in range(len(p)-1)]
    total=sum(seg); mean=statistics.fmean(seg)
    cv=statistics.pstdev(seg)/mean if mean else 0
    return result("PASS", segment_lengths=seg,total_length=total,segment_cv=cv,
                  note="High segment CV can indicate nonuniform sampling; it is not itself a path-quality defect.")

def emit(payload, output, source=None, force=False):
    s=json.dumps(payload,indent=2,sort_keys=True,ensure_ascii=False)+"\n"
    emit_json_text(s, output, source, force)

def main():
    ap=argparse.ArgumentParser(description=PURPOSE)
    ap.add_argument("input_pos",nargs="?",help="JSON input contract (positional form)")
    ap.add_argument("--input",help="JSON input contract (flag form)")
    ap.add_argument("--output",help="optional JSON output path")
    ap.add_argument("--force",action="store_true",help="replace an existing output file")
    ap.add_argument("--self-test",action="store_true",help="run embedded deterministic fixture")
    args=ap.parse_args()
    if not args.self_test and not (args.input or args.input_pos):
        ap.error("provide INPUT/--input or --self-test")
    try:
        input_path=args.input or args.input_pos
        if not args.self_test and not input_path: ap.error("provide INPUT/--input or --self-test")
        payload=analyze(SELF_TEST if args.self_test else load_json(input_path))
        emit(payload,args.output,None if args.self_test else (getattr(args,"input",None) or getattr(args,"input_pos",None)),args.force)
        return 1 if payload.get("status")=="FAIL" else 0
    except Exception as e:
        sys.stderr.write(f"{TOOL}: {e}\n"); return 2

if __name__=="__main__": raise SystemExit(main())

#!/usr/bin/env python3
"""Estimate instance population, expanded triangle load and declared per-instance bytes."""
from __future__ import annotations
import argparse, json, math, sys, hashlib, statistics
from pathlib import Path
from _safe_output import emit_json_text
from typing import Any

TOOL='instance_population_budget'
PURPOSE='Estimate instance population memory/triangle burden from authored counts and prototype costs.'
SELF_TEST={'groups': [{'count': 1000, 'triangles': 120, 'bytes_per_instance': 64}], 'max_instances': 2000}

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


def whole(v,label,minimum=0):
    value=num(v,label)
    if not value.is_integer() or value < minimum:
        raise ValueError(f"{label} must be an integer >= {minimum}")
    return int(value)

def result(status, **payload):
    return {"tool":TOOL,"purpose":PURPOSE,"status":status,**payload,
            "interpretation_boundary":"This tool checks a deterministic mechanical contract only. Perceptual and aesthetic review remain required."}

def analyze(spec):
    groups=spec.get("groups")
    if not isinstance(groups,list) or not groups: raise ValueError("groups required")
    total_i=0; total_tri=0; instance_bytes=0.0
    group_rows=[]
    for i,g in enumerate(groups):
        if not isinstance(g,dict): raise ValueError(f"groups[{i}] must be an object")
        c=whole(g.get("count"),f"groups[{i}].count")
        tri=whole(g.get("triangles"),f"groups[{i}].triangles")
        per_instance=num(g.get("bytes_per_instance",64),f"groups[{i}].bytes_per_instance")
        if per_instance < 0: raise ValueError(f"groups[{i}].bytes_per_instance must be non-negative")
        total_i+=c; total_tri+=c*tri; instance_bytes+=c*per_instance
        group_rows.append({"count":c,"triangles_per_instance":tri,"expanded_triangles":c*tri,"bytes_per_instance":per_instance,"instance_bytes":c*per_instance})
    lim=spec.get("max_instances")
    limit=None if lim is None else whole(lim,"max_instances")
    fail=limit is not None and total_i>limit
    return result("FAIL" if fail else "PASS",instances=total_i,expanded_triangles=total_tri,estimated_instance_bytes=instance_bytes,max_instances=limit,groups=group_rows,
                  note="The byte estimate covers only the declared per-instance state, not shared geometry, textures, acceleration structures, render targets, driver/runtime overhead or total GPU memory.")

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

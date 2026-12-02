#!/usr/bin/env python3
"""Compose an ordered affine 4x4 transform stack and report linear-part singularity and final translation."""
from __future__ import annotations
import argparse, json, math, sys, hashlib, statistics
from pathlib import Path
from _safe_output import emit_json_text
from typing import Any

TOOL='transform_stack_audit'
PURPOSE='Compose an ordered affine 4x4 transform stack and report linear-part determinants and final translation.'
SELF_TEST={'matrices': [[[1, 0, 0, 1], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]], [[1, 0, 0, 0], [0, 1, 0, 2], [0, 0, 1, 0], [0, 0, 0, 1]]]}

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

def matmul(a,b):
    return [[sum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
def analyze(spec):
    mats=spec.get("matrices")
    if not isinstance(mats,list) or not mats: raise ValueError("matrices must be a non-empty array")
    cur=[[1.0 if i==j else 0.0 for j in range(4)] for i in range(4)]
    dets=[]; non_affine=[]
    for idx,m in enumerate(mats):
        if not (isinstance(m,list) and len(m)==4 and all(isinstance(r,list) and len(r)==4 for r in m)):
            raise ValueError(f"matrix {idx} must be 4x4")
        mm=[[num(v,f"matrices[{idx}]") for v in row] for row in m]
        if any(abs(mm[3][j] - ([0.0,0.0,0.0,1.0][j])) > 1e-9 for j in range(4)):
            non_affine.append(idx)
        cur=matmul(cur,mm)
        d=(mm[0][0]*(mm[1][1]*mm[2][2]-mm[1][2]*mm[2][1])
          -mm[0][1]*(mm[1][0]*mm[2][2]-mm[1][2]*mm[2][0])
          +mm[0][2]*(mm[1][0]*mm[2][1]-mm[1][1]*mm[2][0]))
        dets.append(d)
    singular=[i for i,d in enumerate(dets) if abs(d)<1e-9]
    status="FAIL" if singular or non_affine else "PASS"
    return result(status, composed=cur, linear_determinants=dets, singular_linear_parts=singular, non_affine_indices=non_affine,
                  translation=[cur[0][3],cur[1][3],cur[2][3]])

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

#!/usr/bin/env python3
"""Validate a 3D parent hierarchy for missing parents, cycles and roots."""
from __future__ import annotations
import argparse, json, math, sys, hashlib, statistics
from pathlib import Path
from _safe_output import emit_json_text
from typing import Any

TOOL='hierarchy_cycle_lint'
PURPOSE='Validate parent relationships for duplicate IDs, cycles, missing parents and roots.'
SELF_TEST={'nodes': [{'id': 'root', 'parent': None}, {'id': 'a', 'parent': 'root'}, {'id': 'b', 'parent': 'a'}]}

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
    nodes=spec.get("nodes")
    if not isinstance(nodes,list) or not nodes: raise ValueError("nodes required")
    ids=[]
    for i,n in enumerate(nodes):
        if not isinstance(n,dict): raise ValueError(f"nodes[{i}] must be an object")
        ident=str(n.get("id","")).strip()
        if not ident: raise ValueError(f"nodes[{i}].id must be non-empty")
        ids.append(ident)
    duplicates=sorted({ident for ident in ids if ids.count(ident)>1})
    if duplicates:
        return result("FAIL", roots=[], missing_parents=[], cycles=[], duplicate_ids=duplicates)
    parent={ident: (None if n.get("parent") in (None,"") else str(n.get("parent"))) for ident,n in zip(ids,nodes)}
    missing=sorted({p for p in parent.values() if p is not None and p not in parent})
    cycles=[]
    for start in parent:
        seen=[]; cur=start
        while cur is not None and cur in parent:
            if cur in seen:
                cycle=seen[seen.index(cur):]+[cur]
                if cycle not in cycles: cycles.append(cycle)
                break
            seen.append(cur); cur=parent[cur]
    roots=[n for n,p in parent.items() if p is None]
    status="FAIL" if missing or cycles else "PASS"
    return result(status, roots=roots, missing_parents=missing, cycles=cycles, duplicate_ids=[])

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

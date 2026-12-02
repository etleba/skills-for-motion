#!/usr/bin/env python3
"""Detect cross-domain salience collisions in an authored hierarchy map."""
from __future__ import annotations
import argparse, collections, json, math, sys
from pathlib import Path
from typing import Any

class HierarchyError(ValueError): pass

def load(path: Path) -> dict[str, Any]:
    try: value=json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc: raise HierarchyError(f"cannot read JSON {path}: {exc}") from exc
    if not isinstance(value,dict): raise HierarchyError("top-level JSON must be an object")
    return value

def analyse(spec: dict[str, Any]) -> dict[str, Any]:
    items=spec.get("items"); threshold=spec.get("high_salience_threshold",0.75); forbid=spec.get("forbid_collisions",False)
    if not isinstance(items,list) or not items: raise HierarchyError("items must be a non-empty array")
    if isinstance(threshold,bool) or not isinstance(threshold,(int,float)) or not math.isfinite(float(threshold)) or not 0<=float(threshold)<=1: raise HierarchyError("high_salience_threshold must be within [0,1]")
    if not isinstance(forbid,bool): raise HierarchyError("forbid_collisions must be boolean")
    seen=set(); bybeat=collections.defaultdict(list); domains=collections.defaultdict(collections.Counter)
    for i,row in enumerate(items):
        if not isinstance(row,dict): raise HierarchyError(f"items[{i}] must be an object")
        ident=row.get("id"); domain=row.get("domain"); beat=row.get("beat"); role=row.get("role","support"); sal=row.get("salience",0)
        if not isinstance(ident,str) or not ident or ident in seen: raise HierarchyError(f"items[{i}].id must be unique and non-empty")
        if not isinstance(domain,str) or not domain: raise HierarchyError(f"items[{i}].domain must be non-empty")
        if beat is None: raise HierarchyError(f"items[{i}].beat is required")
        if role not in {"primary","support","ambient","still"}: raise HierarchyError(f"items[{i}].role is invalid")
        if isinstance(sal,bool) or not isinstance(sal,(int,float)) or not math.isfinite(float(sal)) or not 0<=float(sal)<=1: raise HierarchyError(f"items[{i}].salience must be within [0,1]")
        seen.add(ident); rec={**row,"salience":float(sal)}; bybeat[str(beat)].append(rec); domains[domain][role]+=1
    beats=[]
    for beat,rows in sorted(bybeat.items()):
        high=[r for r in rows if r["salience"]>=float(threshold)]; collision=len(high)>1 and len({r["domain"] for r in high})>1
        beats.append({"beat":beat,"primary_ids":[r["id"] for r in rows if r["role"]=="primary"],"high_salience_ids":[r["id"] for r in high],"collision":collision,"stillness_present":any(r["role"]=="still" for r in rows)})
    collisions=[b["beat"] for b in beats if b["collision"]]
    status="FAIL" if forbid and collisions else ("WARN" if collisions else "PASS")
    return {"status":status,"operation":"analyse","high_salience_threshold":float(threshold),"collision_beats":collisions,"beats":beats,"domain_role_profile":{k:dict(v) for k,v in domains.items()},"interpretation":"Collision means multiple authored high-salience systems compete across domains; perceptual review decides whether that tension is intentional."}

def self_test():
    base={"items":[{"id":"type","domain":"type","beat":1,"role":"primary","salience":.9},{"id":"light","domain":"light","beat":1,"role":"support","salience":.8}]}
    warn=analyse(base); fail=analyse({**base,"forbid_collisions":True})
    checks={"warns":warn["status"]=="WARN" and warn["collision_beats"]==["1"],"hard_gate":fail["status"]=="FAIL"}
    return {"status":"PASS" if all(checks.values()) else "FAIL","operation":"self-test","checks":checks}

def emit(payload): print(json.dumps(payload,indent=2,sort_keys=True))
def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("--input",type=Path); ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    try:
        if a.self_test: payload=self_test()
        elif a.input: payload=analyse(load(a.input))
        else: ap.error("provide --input FILE or --self-test")
        emit(payload); return 1 if payload["status"]=="FAIL" else 0
    except HierarchyError as exc: emit({"status":"FAIL","operation":"analyse","error":str(exc)}); return 2
if __name__=="__main__": raise SystemExit(main())
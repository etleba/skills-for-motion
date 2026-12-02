#!/usr/bin/env python3
"""Measure declared separation between authored creative territories."""
from __future__ import annotations
import argparse, itertools, json, math
from pathlib import Path
from typing import Any

class TerritoryError(ValueError): pass

def load(path: Path) -> dict[str, Any]:
    try: value=json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError,UnicodeDecodeError,json.JSONDecodeError) as exc: raise TerritoryError(f"cannot read JSON {path}: {exc}") from exc
    if not isinstance(value,dict): raise TerritoryError("top-level JSON must be an object")
    return value

def parse(spec):
    axes=spec.get("axes"); territories=spec.get("territories"); required=spec.get("required_materially_different_axes")
    if not isinstance(axes,list) or not axes: raise TerritoryError("axes must be a non-empty array")
    if not isinstance(territories,list) or len(territories)<2: raise TerritoryError("territories must contain at least two alternatives")
    if required is not None and (isinstance(required,bool) or not isinstance(required,int) or required<0): raise TerritoryError("required_materially_different_axes must be a non-negative integer")
    seen=set(); axis_ids=set()
    for i,axis in enumerate(axes):
        if not isinstance(axis,dict): raise TerritoryError(f"axes[{i}] must be an object")
        name=axis.get("name"); typ=axis.get("type","categorical"); cut=axis.get("materially_different_at",0.5)
        if not isinstance(name,str) or not name or name in axis_ids: raise TerritoryError(f"axes[{i}].name must be unique and non-empty")
        if typ not in {"categorical","numeric"}: raise TerritoryError(f"axis {name}.type must be categorical or numeric")
        if isinstance(cut,bool) or not isinstance(cut,(int,float)) or not math.isfinite(float(cut)) or float(cut)<0: raise TerritoryError(f"axis {name}.materially_different_at must be >= 0")
        axis_ids.add(name); axis["materially_different_at"]=float(cut)
        if typ=="numeric":
            lo,hi=axis.get("min"),axis.get("max")
            if isinstance(lo,bool) or isinstance(hi,bool) or not isinstance(lo,(int,float)) or not isinstance(hi,(int,float)) or not math.isfinite(float(lo)) or not math.isfinite(float(hi)) or float(hi)<=float(lo): raise TerritoryError(f"axis {name} requires finite min < max")
    for i,row in enumerate(territories):
        if not isinstance(row,dict): raise TerritoryError(f"territories[{i}] must be an object")
        ident=row.get("id"); values=row.get("axes")
        if not isinstance(ident,str) or not ident or ident in seen: raise TerritoryError(f"territories[{i}].id must be unique and non-empty")
        if not isinstance(values,dict): raise TerritoryError(f"territory {ident}.axes must be an object")
        unknown=set(values)-axis_ids
        if unknown: raise TerritoryError(f"territory {ident} has unknown axes: {sorted(unknown)}")
        seen.add(ident)
    return axes,territories,required

def delta(a,b,axis):
    name=axis["name"]; av=a.get(name); bv=b.get(name)
    if av is None or bv is None: return None
    if axis.get("type","categorical")=="categorical": return 0.0 if av==bv else 1.0
    try: av=float(av); bv=float(bv)
    except (TypeError,ValueError) as exc: raise TerritoryError(f"axis {name} values must be numeric") from exc
    return abs(av-bv)/(float(axis["max"])-float(axis["min"]))

def analyse(spec):
    axes,territories,required=parse(spec); pairs=[]
    for a,b in itertools.combinations(territories,2):
        ds={axis["name"]:delta(a["axes"],b["axes"],axis) for axis in axes}; valid=[v for v in ds.values() if v is not None]
        count=sum(v is not None and v>=axis["materially_different_at"] for axis in axes for v in [ds[axis["name"]]])
        pairs.append({"a":a["id"],"b":b["id"],"axis_distance":ds,"mean_distance":sum(valid)/len(valid) if valid else 0.0,"materially_different_axes":count})
    closest=min(pairs,key=lambda row:(row["mean_distance"],row["a"],row["b"]))
    failures=[row for row in pairs if required is not None and row["materially_different_axes"]<required]
    status="FAIL" if failures else "PASS"
    return {"status":status,"operation":"analyse","required_materially_different_axes":required,"pairs":pairs,"closest_pair":closest,"failed_pairs":[{"a":r["a"],"b":r["b"],"materially_different_axes":r["materially_different_axes"]} for r in failures],"interpretation":"Axis separation describes the authored comparison model only; it does not establish creative quality."}

def self_test():
    spec={"axes":[{"name":"density","type":"numeric","min":0,"max":10},{"name":"material"}],"territories":[{"id":"a","axes":{"density":1,"material":"paper"}},{"id":"b","axes":{"density":9,"material":"glass"}}],"required_materially_different_axes":2}
    good=analyse(spec); bad=analyse({**spec,"territories":[{"id":"a","axes":{"density":1,"material":"paper"}},{"id":"b","axes":{"density":1.1,"material":"paper"}}]})
    checks={"separation":good["status"]=="PASS" and good["pairs"][0]["materially_different_axes"]==2,"gate":bad["status"]=="FAIL"}
    return {"status":"PASS" if all(checks.values()) else "FAIL","operation":"self-test","checks":checks}

def emit(payload): print(json.dumps(payload,indent=2,sort_keys=True))
def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("--input",type=Path); ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    try:
        if a.self_test: payload=self_test()
        elif a.input: payload=analyse(load(a.input))
        else: ap.error("provide --input FILE or --self-test")
        emit(payload); return 1 if payload["status"]=="FAIL" else 0
    except TerritoryError as exc: emit({"status":"FAIL","operation":"analyse","error":str(exc)}); return 2
if __name__=="__main__": raise SystemExit(main())
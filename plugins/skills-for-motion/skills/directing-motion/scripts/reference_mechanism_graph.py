#!/usr/bin/env python3
"""Audit an explicit reference-to-mechanism-to-decision graph."""
from __future__ import annotations
import argparse, collections, json
from pathlib import Path
from typing import Any
from _schema_check import require_valid

class GraphError(ValueError): pass

def load(path: Path) -> dict[str, Any]:
    try: value=json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError,UnicodeDecodeError,json.JSONDecodeError) as exc: raise GraphError(f"cannot read JSON {path}: {exc}") from exc
    if not isinstance(value,dict): raise GraphError("top-level JSON must be an object")
    return value

def keyed(rows,name):
    if not isinstance(rows,list): raise GraphError(f"{name} must be an array")
    out={}
    for i,row in enumerate(rows):
        if not isinstance(row,dict): raise GraphError(f"{name}[{i}] must be an object")
        ident=row.get("id")
        if not isinstance(ident,str) or not ident or ident in out: raise GraphError(f"{name}[{i}].id must be unique and non-empty")
        out[ident]=row
    return out

def audit(spec):
    require_valid(spec, "reference-mechanism-graph.schema.json")
    src=keyed(spec.get("sources"),"sources"); mech=keyed(spec.get("mechanisms"),"mechanisms"); dec=keyed(spec.get("decisions"),"decisions")
    unsupported=[]; domain_mix={}
    for mid,row in mech.items():
        ids=row.get("sources",[])
        if not isinstance(ids,list) or not all(isinstance(x,str) for x in ids): raise GraphError(f"mechanism {mid}.sources must be a string array")
        missing=sorted(x for x in ids if x not in src)
        if missing: unsupported.append({"mechanism":mid,"missing_sources":missing})
        domain_mix[mid]=sorted({str(src[x].get("domain","unknown")) for x in ids if x in src})
    decisions=[]; missing_mechanisms=[]
    for did,row in dec.items():
        ids=row.get("mechanisms",[])
        if not isinstance(ids,list) or not all(isinstance(x,str) for x in ids): raise GraphError(f"decision {did}.mechanisms must be a string array")
        missing=sorted(x for x in ids if x not in mech)
        if missing: missing_mechanisms.append({"decision":did,"missing_mechanisms":missing})
        domains=sorted({domain for mid in ids for domain in domain_mix.get(mid,[])})
        decisions.append({"id":did,"mechanisms":ids,"domains":domains,"cross_domain":len(domains)>=2,"missing_mechanisms":missing})
    counts=collections.Counter(mid for row in dec.values() for mid in row.get("mechanisms",[]) if isinstance(row.get("mechanisms",[]),list))
    invalid=bool(unsupported or missing_mechanisms)
    return {"status":"FAIL" if invalid else "PASS","operation":"audit","unsupported":unsupported,"missing_mechanisms":missing_mechanisms,"decisions":decisions,"mechanism_use_counts":dict(sorted(counts.items())),"cross_domain_decision_rate":sum(row["cross_domain"] for row in decisions)/max(1,len(decisions)),"interpretation":"Graph validity proves only that declared support links resolve; source relevance and art-direction quality remain semantic judgements."}

def self_test():
    good={"sources":[{"id":"a","domain":"vision"},{"id":"b","domain":"animation"}],"mechanisms":[{"id":"m","sources":["a","b"]}],"decisions":[{"id":"d","mechanisms":["m"]}]}
    bad={"sources":[],"mechanisms":[{"id":"m","sources":["missing"]}],"decisions":[{"id":"d","mechanisms":["m"]}]}
    a=audit(good); b=audit(bad); checks={"valid":a["status"]=="PASS" and a["cross_domain_decision_rate"]==1.0,"missing_source":b["status"]=="FAIL" and bool(b["unsupported"])}
    return {"status":"PASS" if all(checks.values()) else "FAIL","operation":"self-test","checks":checks}

def emit(payload): print(json.dumps(payload,indent=2,sort_keys=True))
def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("input",nargs="?",type=Path); ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    try:
        if a.self_test: payload=self_test()
        elif a.input: payload=audit(load(a.input))
        else: ap.error("provide INPUT or --self-test")
        emit(payload); return 1 if payload["status"]=="FAIL" else 0
    except GraphError as exc: emit({"status":"FAIL","operation":"audit","error":str(exc)}); return 2
if __name__=="__main__": raise SystemExit(main())
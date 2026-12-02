#!/usr/bin/env python3
"""Validate creative reference provenance, usage intent, rights status and unresolved restrictions for project-facing reference material."""

TOOL='reference_ledger'
PURPOSE='Validate creative reference provenance, usage intent, rights status and unresolved restrictions for project-facing reference material.'
SELF_TEST={'references': [{'id': 'r1', 'source': 'client-board', 'source_type': 'client', 'usage': 'style-direction', 'rights': 'provided', 'status': 'approved'}, {'id': 'r2', 'source': 'https://example.com/frame', 'source_type': 'web', 'usage': 'comparative-study', 'rights': 'reference-only', 'status': 'reviewed'}]}
CONTRACT='This ledger is for project-facing creative references and rights/usage decisions. It checks the rights status declared in the input and does not verify rights.'

import argparse, json, math, statistics, hashlib, os, re, struct, sys, random
from pathlib import Path
from typing import Any

SEV={"PASS":0,"WARN":1,"FAIL":2}
def finding(status:str, code:str, message:str, **details):
    d={"status":status,"code":code,"message":message}
    if details: d["details"]=details
    return d
def result_status(findings):
    return max((f.get("status","PASS") for f in findings), key=lambda s:SEV.get(s,0), default="PASS")
def num(x,name="value"):
    if isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(float(x)):
        raise ValueError(f"{name} must be a finite number")
    return float(x)
def nums(xs,name="values"):
    if not isinstance(xs,(list,tuple)) or not xs: raise ValueError(f"{name} must be a non-empty array")
    return [num(v,f"{name}[{i}]") for i,v in enumerate(xs)]
def dist(a,b):
    if isinstance(a,(list,tuple)) or isinstance(b,(list,tuple)):
        aa=nums(a,"a"); bb=nums(b,"b")
        if len(aa)!=len(bb): raise ValueError("vector dimensions differ")
        return math.sqrt(sum((x-y)**2 for x,y in zip(aa,bb)))
    return abs(num(a)-num(b))
def mean(xs): return sum(xs)/len(xs) if xs else 0.0
def percentile(xs,p):
    if not xs: return None
    ys=sorted(xs); q=(len(ys)-1)*p; i=int(math.floor(q)); j=int(math.ceil(q))
    return ys[i] if i==j else ys[i]*(j-q)+ys[j]*(q-i)
def _load(path):
    data=json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data,dict): raise ValueError("input JSON root must be an object")
    return data
def _write(obj,path,pretty=False):
    text=json.dumps(obj,indent=2 if pretty else None,sort_keys=bool(pretty))
    if path: Path(path).write_text(text+"\n",encoding="utf-8")
    print(text)
def _cli():
    ap=argparse.ArgumentParser(description=PURPOSE, epilog=CONTRACT, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input",nargs="?",help="JSON input path (positional form)")
    ap.add_argument("--input",dest="input_flag",help="JSON input path (flag form; equivalent to positional input)")
    ap.add_argument("--output",help="optional JSON output path")
    ap.add_argument("--pretty",action="store_true",help="pretty-print JSON")
    ap.add_argument("--self-test",action="store_true",help="run embedded deterministic fixture")
    ns=ap.parse_args()
    try:
        if ns.self_test:
            spec=SELF_TEST
        else:
            ip=ns.input_flag or ns.input
            if not ip: ap.error("provide INPUT/--input or --self-test")
            spec=_load(ip)
        out=analyze(spec)
        _write(out,ns.output,ns.pretty)
        return 1 if out.get("status")=="FAIL" else 0
    except Exception as exc:
        err={"tool":TOOL,"status":"FAIL","error":str(exc),"error_type":type(exc).__name__}
        _write(err,ns.output,ns.pretty)
        return 2

def analyze(spec):
    refs=spec.get("references",spec.get("items",[]))
    if not isinstance(refs,list) or not refs:raise ValueError("references/items required")
    findings=[];rows=[];seen=set()
    allowed_rights=set(map(str,spec.get("allowed_rights",["provided","licensed","public-domain","reference-only","fair-use-review","unknown"])))
    for i,r in enumerate(refs):
        if not isinstance(r,dict):raise ValueError("reference record must be object")
        ident=str(r.get("id",i))
        if ident in seen:findings.append(finding("FAIL","duplicate-id","duplicate reference id",id=ident))
        seen.add(ident)
        source=r.get("source");usage=r.get("usage");rights=str(r.get("rights","unknown"))
        if not source:findings.append(finding("FAIL","missing-source","reference has no source locator",id=ident))
        if not usage:findings.append(finding("WARN","missing-usage","reference has no declared design use",id=ident))
        if rights not in allowed_rights:findings.append(finding("FAIL","rights-vocabulary","reference has unsupported rights status",id=ident,rights=rights))
        if rights=="unknown":findings.append(finding("WARN","unresolved-rights","reference rights remain unresolved",id=ident))
        if r.get("intended_for_delivery") and rights in {"reference-only","unknown"}:
            findings.append(finding("FAIL","delivery-rights","reference is marked for delivery without delivery-safe rights",id=ident,rights=rights))
        rows.append({"id":ident,"source":source,"source_type":r.get("source_type"),"usage":usage,"rights":rights,"status":r.get("status")})
    return {"tool":TOOL,"status":result_status(findings),"references":rows,"findings":findings}

if __name__=="__main__":
    raise SystemExit(_cli())

#!/usr/bin/env python3
"""Analyse frame/key spacing progression, velocity, acceleration and timing accents from authored positions."""

TOOL='spacing_chart'
PURPOSE='Analyse frame/key spacing progression, velocity, acceleration and timing accents from authored positions.'
SELF_TEST={'samples': [{'t': 0, 'value': 0}, {'t': 0.1, 'value': 0.05}, {'t': 0.2, 'value': 0.2}, {'t': 0.3, 'value': 0.5}, {'t': 0.4, 'value': 1.0}]}
CONTRACT='Spacing is measured directly from the authored values and timestamps. Detected accents are mechanical spacing changes, not a judgement of performance quality.'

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
    data=json.loads(Path(path).read_text(encoding="utf-8"))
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
    raw=spec.get("samples",[])
    if len(raw)<3:raise ValueError("samples need >=3")
    rows=sorted([{"t":num(s.get("t",i)),"value":s.get("value",s.get("position"))} for i,s in enumerate(raw)],key=lambda r:r["t"])
    gaps=[];findings=[]
    for a,b in zip(rows,rows[1:]):
        dt=b["t"]-a["t"]
        if dt<=0:raise ValueError("times must increase")
        d=dist(a["value"],b["value"]);gaps.append({"from":a["t"],"to":b["t"],"spacing":d,"velocity":d/dt})
    acc=[]
    for a,b in zip(gaps,gaps[1:]):
        dt=(b["to"]+b["from"]-a["to"]-a["from"])/2
        if dt>0:acc.append({"t":(a["to"]+b["from"])/2,"acceleration":(b["velocity"]-a["velocity"])/dt})
    ratios=[b["spacing"]/a["spacing"] if a["spacing"]>1e-12 else math.inf for a,b in zip(gaps,gaps[1:])]
    accents=[i+1 for i,r in enumerate(ratios) if r>=num(spec.get("accent_ratio",1.75),"accent_ratio")]
    return {"tool":TOOL,"status":result_status(findings),"gaps":gaps,"accelerations":acc,"spacing_ratios":ratios,"accent_indices":accents,
            "summary":{"min_spacing":min(g["spacing"] for g in gaps),"max_spacing":max(g["spacing"] for g in gaps),"peak_velocity":max(g["velocity"] for g in gaps)},"findings":findings}

if __name__=="__main__":
    raise SystemExit(_cli())

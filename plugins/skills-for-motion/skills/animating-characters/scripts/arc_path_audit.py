#!/usr/bin/env python3
"""Measure path curvature, turning direction, spacing and discontinuities for animated joint/object trajectories."""

TOOL='arc_path_audit'
PURPOSE='Measure path curvature, turning direction, spacing and discontinuities for animated joint/object trajectories.'
SELF_TEST={'samples': [{'t': 0, 'position': [0, 0]}, {'t': 0.25, 'position': [1, 0.5]}, {'t': 0.5, 'position': [2, 1]}, {'t': 0.75, 'position': [3, 0.5]}, {'t': 1, 'position': [4, 0]}], 'max_step': 2}
CONTRACT='The audit measures geometric arc behaviour from supplied positions; whether a reversal is expressive or undesirable remains a performance decision.'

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

def _sub(a,b):return [x-y for x,y in zip(a,b)]
def _norm(v):return math.sqrt(sum(x*x for x in v))
def analyze(spec):
    raw=spec.get("samples",[])
    if len(raw)<3:raise ValueError("samples need >=3")
    rows=sorted([{"t":num(s.get("t")),"p":nums(s.get("position",s.get("value")),"position")} for s in raw],key=lambda r:r["t"])
    steps=[];curv=[];turns=[];findings=[]
    for a,b in zip(rows,rows[1:]):
        d=dist(a["p"],b["p"]);dt=b["t"]-a["t"]
        if dt<=0:raise ValueError("times must increase")
        steps.append({"t":b["t"],"distance":d,"speed":d/dt})
        if spec.get("max_step") is not None and d>num(spec["max_step"],"max_step"):findings.append(finding("WARN","step-discontinuity","path step exceeds threshold",t=b["t"],distance=d))
    for i in range(1,len(rows)-1):
        a,b,c=rows[i-1]["p"],rows[i]["p"],rows[i+1]["p"];u=_sub(b,a);v=_sub(c,b);w=_sub(c,a)
        if len(a)>=2:
            cross=u[0]*v[1]-u[1]*v[0]
            denom=max(_norm(u)*_norm(v)*_norm(w),1e-12);k=2*abs(cross)/denom
            curv.append({"t":rows[i]["t"],"curvature":k,"turn_sign":0 if abs(cross)<1e-12 else (1 if cross>0 else -1)})
    signs=[x["turn_sign"] for x in curv if x["turn_sign"]]
    reversals=sum(1 for a,b in zip(signs,signs[1:]) if a!=b)
    return {"tool":TOOL,"status":result_status(findings),"steps":steps,"curvature":curv,"turn_reversals":reversals,
            "path_length":sum(s["distance"] for s in steps),"findings":findings}

if __name__=="__main__":
    raise SystemExit(_cli())

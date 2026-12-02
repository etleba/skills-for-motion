#!/usr/bin/env python3
"""Prioritise critique findings by causal layer, severity, confidence, blast radius, evidence strength and reversibility."""

TOOL='critique_triage'
PURPOSE='Prioritise critique findings by causal layer, severity, confidence, blast radius, evidence strength and reversibility.'
SELF_TEST={'findings': [{'id': 'hierarchy', 'layer': 'composition', 'severity': 5, 'confidence': 0.9, 'blast_radius': 4, 'evidence_strength': 0.9, 'reversibility': 0.8}, {'id': 'micro', 'layer': 'polish', 'severity': 2, 'confidence': 0.8, 'blast_radius': 1, 'evidence_strength': 0.7, 'reversibility': 1.0}]}
CONTRACT='The triage algorithm prioritises supplied critique evidence; it does not fabricate aesthetic observations. Severity and confidence remain authored/observed inputs. Set the layer of each finding to one of strategy, narrative, composition, timing, motion, render or polish, listed from the earliest causal layer to the latest; earlier layers weigh more, and an unknown label weighs like render.'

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
    raw=spec.get("findings",spec.get("items",[]))
    if not isinstance(raw,list) or not raw:raise ValueError("findings/items must be non-empty")
    rows=[];findings=[]
    layer_weight={"strategy":1.3,"narrative":1.25,"composition":1.2,"timing":1.15,"motion":1.1,"render":1.0,"polish":0.8}
    for i,x in enumerate(raw):
        if not isinstance(x,dict):raise ValueError("finding must be object")
        ident=str(x.get("id",i));sev=num(x.get("severity",3),"severity");conf=num(x.get("confidence",0.5),"confidence")
        blast=num(x.get("blast_radius",1),"blast_radius");ev=num(x.get("evidence_strength",0.5),"evidence_strength");rev=num(x.get("reversibility",0.5),"reversibility")
        if not(0<=conf<=1 and 0<=ev<=1 and 0<=rev<=1):raise ValueError("confidence/evidence_strength/reversibility must be [0,1]")
        lw=layer_weight.get(str(x.get("layer","")).lower(),1.0)
        priority=sev*lw*(0.5+0.5*conf)*(0.5+0.5*ev)*(1+math.log1p(max(0,blast)))*(0.75+0.25*rev)
        rows.append({**x,"id":ident,"priority_score":priority})
        if ev<0.25 and sev>=4:findings.append(finding("WARN","high-severity-low-evidence","high-severity critique has weak evidence",id=ident))
    rows.sort(key=lambda r:(-r["priority_score"],str(r["id"])))
    for rank,r in enumerate(rows,1):r["rank"]=rank
    return {"tool":TOOL,"status":result_status(findings),"ranked_findings":rows,"findings":findings}

if __name__=="__main__":
    raise SystemExit(_cli())

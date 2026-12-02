#!/usr/bin/env python3
"""Validate specialist ownership, dependency order and actual deliverable files/hashes at a motion-production handoff."""

TOOL='handoff_matrix'
PURPOSE='Validate specialist ownership, dependency order and actual deliverable files/hashes at a motion-production handoff.'
SELF_TEST={'base_dir': '.', 'tasks': [{'id': 'anim', 'owner': 'motion', 'depends_on': [], 'deliverables': []}, {'id': 'comp', 'owner': 'comp', 'depends_on': ['anim'], 'deliverables': []}]}
CONTRACT='A handoff is validated against actual dependency and deliverable state when paths are supplied; ownership/review gates remain explicit production contracts.'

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
    tasks=spec.get("tasks",spec.get("items",[]));base=Path(spec.get("base_dir",".")).resolve()
    if not isinstance(tasks,list) or not tasks:raise ValueError("tasks/items required")
    by={str(t.get("id",i)):t for i,t in enumerate(tasks)};findings=[];rows=[]
    # dependency validation and cycle detection
    for tid,t in by.items():
        if not t.get("owner"):findings.append(finding("FAIL","missing-owner","task has no owner",id=tid))
        for dep in t.get("depends_on",[]) or []:
            if str(dep) not in by:findings.append(finding("FAIL","unknown-dependency","task dependency is unknown",id=tid,dependency=dep))
    visiting=set();done=set()
    def visit(n,stack):
        if n in visiting:findings.append(finding("FAIL","dependency-cycle","handoff dependency cycle",cycle=stack+[n]));return
        if n in done:return
        visiting.add(n)
        for d in by[n].get("depends_on",[]) or []:
            if str(d) in by:visit(str(d),stack+[n])
        visiting.discard(n);done.add(n)
    for n in by:visit(n,[])
    for tid,t in by.items():
        drecs=[]
        for d in t.get("deliverables",[]) or []:
            if isinstance(d,str):d={"path":d}
            p=Path(d.get("path",""));p=p if p.is_absolute() else base/p
            rec={"path":str(p),"exists":p.exists()}
            if not p.exists():findings.append(finding("FAIL","missing-deliverable","handoff deliverable missing",task=tid,path=str(p)))
            else:
                h=hashlib.sha256(p.read_bytes()).hexdigest();rec["sha256"]=h;rec["bytes"]=p.stat().st_size
                if d.get("sha256") and str(d["sha256"]).lower()!=h:findings.append(finding("FAIL","deliverable-hash","handoff deliverable hash mismatch",task=tid,path=str(p)))
            drecs.append(rec)
        rows.append({"id":tid,"owner":t.get("owner"),"depends_on":t.get("depends_on",[]),"deliverables":drecs,"review_gate":t.get("review_gate")})
    return {"tool":TOOL,"status":result_status(findings),"tasks":rows,"findings":findings}

if __name__=="__main__":
    raise SystemExit(_cli())

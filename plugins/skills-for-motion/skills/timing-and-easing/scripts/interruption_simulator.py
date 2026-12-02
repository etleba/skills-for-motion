#!/usr/bin/env python3
"""Simulate mid-flight retargeting and test both position and velocity continuity at the interruption boundary."""

TOOL='interruption_simulator'
PURPOSE='Simulate mid-flight retargeting and test both position and velocity continuity at the interruption boundary.'
SELF_TEST={'start': 0, 'target': 100, 'duration': 1, 'interrupt_time': 0.4, 'new_target': 20, 'new_duration': 0.5, 'retarget': 'cubic-hermite'}
CONTRACT='Cubic-Hermite retargeting preserves the computed incoming velocity by construction. Linear mode is retained as a deliberate discontinuity comparison.'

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
def _write(obj,path,pretty=False,force=False):
    text=json.dumps(obj,indent=2 if pretty else None,sort_keys=bool(pretty))
    if path:
        target=Path(path).expanduser().resolve()
        if target.exists() and not force: raise ValueError(f"output exists; pass --force to replace it: {target}")
        target.parent.mkdir(parents=True,exist_ok=True); target.write_text(text+"\n",encoding="utf-8")
    print(text)
def _cli():
    ap=argparse.ArgumentParser(description=PURPOSE, epilog=CONTRACT, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input",nargs="?",help="JSON input path (positional form)")
    ap.add_argument("--input",dest="input_flag",help="JSON input path (flag form; equivalent to positional input)")
    ap.add_argument("--output",help="optional JSON output path")
    ap.add_argument("--force",action="store_true",help="replace an existing output path")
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
        _write(out,ns.output,ns.pretty,ns.force)
        return 1 if out.get("status")=="FAIL" else 0
    except Exception as exc:
        err={"tool":TOOL,"status":"FAIL","error":str(exc),"error_type":type(exc).__name__}
        _write(err,None,ns.pretty)
        return 2

def _smooth(t):return t*t*(3-2*t)
def _smooth_d(t):return 6*t*(1-t)
def _hermite(p0,v0,p1,v1,T,u):
    # u in [0,1], v terms are physical units/s
    h00=2*u**3-3*u**2+1;h10=u**3-2*u**2+u;h01=-2*u**3+3*u**2;h11=u**3-u**2
    p=h00*p0+h10*T*v0+h01*p1+h11*T*v1
    dpdu=(6*u*u-6*u)*p0+(3*u*u-4*u+1)*T*v0+(-6*u*u+6*u)*p1+(3*u*u-2*u)*T*v1
    return p,dpdu/T
def analyze(spec):
    start=num(spec.get("start",0),"start");target=num(spec.get("target",1),"target");dur=num(spec.get("duration",1),"duration")
    ti=num(spec.get("interrupt_time"),"interrupt_time");new=num(spec.get("new_target"),"new_target");nd=num(spec.get("new_duration",dur),"new_duration")
    if dur<=0 or not(0<=ti<=dur) or nd<=0:raise ValueError("duration/new_duration must be positive and interrupt_time must lie in [0,duration]")
    # initial trajectory defaults to smoothstep unless explicit incoming velocity supplied
    u=0 if dur==0 else ti/dur
    p=start+(target-start)*_smooth(u)
    incoming=(target-start)*_smooth_d(u)/dur if dur>0 else 0
    if spec.get("incoming_velocity") is not None:incoming=num(spec["incoming_velocity"],"incoming_velocity")
    mode=str(spec.get("retarget","cubic-hermite"))
    samples=[];fps=num(spec.get("fps",60),"fps")
    if fps<=0 or fps>1000: raise ValueError("fps must be > 0 and <= 1000")
    n=max(2,int(round(nd*fps)))
    if n>100000: raise ValueError("retarget sample count exceeds 100000")
    if mode=="cubic-hermite":
        for i in range(n+1):
            q=i/n;pos,vel=_hermite(p,incoming,new,num(spec.get("final_velocity",0),"final_velocity"),nd,q)
            samples.append({"t":ti+q*nd,"value":pos,"velocity":vel})
    elif mode=="linear":
        # supported as an explicit comparison; it will generally reset velocity
        for i in range(n+1):
            q=i/n;pos=p+(new-p)*q;vel=(new-p)/nd;samples.append({"t":ti+q*nd,"value":pos,"velocity":vel})
    else:raise ValueError("retarget must be cubic-hermite or linear")
    out_v=samples[0]["velocity"];vdiff=abs(out_v-incoming);findings=[]
    tol=num(spec.get("velocity_tolerance",1e-8),"velocity_tolerance")
    if tol<0: raise ValueError("velocity_tolerance must be non-negative")
    if vdiff>tol:findings.append(finding("WARN","velocity-discontinuity","retarget resets or changes incoming velocity",incoming=incoming,outgoing=out_v,difference=vdiff))
    return {"tool":TOOL,"status":result_status(findings),"interrupt":{"time":ti,"position":p,"incoming_velocity":incoming},
            "retarget":mode,"outgoing_velocity":out_v,"velocity_difference":vdiff,"samples":samples,"findings":findings}

if __name__=="__main__":
    raise SystemExit(_cli())

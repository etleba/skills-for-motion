#!/usr/bin/env python3
"""Sample the analytic damped second-order spring response across underdamped, critical and overdamped regimes."""

TOOL='spring_response'
PURPOSE='Sample the analytic damped second-order spring response across underdamped, critical and overdamped regimes.'
SELF_TEST={'mass': 1, 'stiffness': 120, 'damping': 16, 'initial': 0, 'target': 1, 'velocity': 0, 'duration': 2, 'fps': 60, 'settle_tolerance': 0.02}
CONTRACT='The solver uses closed-form second-order solutions, preserving the supplied initial velocity. This avoids presentation-frame partition dependence of a simple Euler sampler.'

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

def _spring_state(t,m,k,c,x0,v0,target):
    w0=math.sqrt(k/m); z=c/(2*math.sqrt(k*m)); y0=x0-target
    if z<1-1e-9:
        wd=w0*math.sqrt(1-z*z); A=y0; B=(v0+z*w0*y0)/wd; e=math.exp(-z*w0*t)
        co=math.cos(wd*t);si=math.sin(wd*t)
        y=e*(A*co+B*si)
        v=e*((-z*w0)*(A*co+B*si)+(-A*wd*si+B*wd*co))
    elif z<=1+1e-9:
        A=y0;B=v0+w0*y0;e=math.exp(-w0*t)
        y=(A+B*t)*e;v=(B-w0*(A+B*t))*e
    else:
        s=math.sqrt(z*z-1);r1=-w0*(z-s);r2=-w0*(z+s)
        A=(v0-r2*y0)/(r1-r2);B=y0-A
        y=A*math.exp(r1*t)+B*math.exp(r2*t);v=A*r1*math.exp(r1*t)+B*r2*math.exp(r2*t)
    return target+y,v,z,w0
def analyze(spec):
    m=num(spec.get("mass",1),"mass");k=num(spec.get("stiffness",100),"stiffness");c=num(spec.get("damping",10),"damping")
    x0=num(spec.get("initial",0),"initial");target=num(spec.get("target",1),"target");v0=num(spec.get("velocity",0),"velocity")
    dur=num(spec.get("duration",2),"duration");fps=num(spec.get("fps",60),"fps")
    if min(m,k,dur,fps)<=0 or c<0:raise ValueError("mass/stiffness/duration/fps must be positive and damping nonnegative")
    if fps>1000: raise ValueError("fps must be <= 1000")
    n=max(2,int(round(dur*fps)))
    if n>100000: raise ValueError("sample count exceeds 100000; reduce duration or fps")
    rows=[];peak_over=0;settle=None
    tol=num(spec.get("settle_tolerance",0.02),"settle_tolerance")
    if tol<=0: raise ValueError("settle_tolerance must be positive")
    vtol=num(spec.get("settle_velocity_tolerance",tol*max(1,abs(target-x0))*fps/10),"settle_velocity_tolerance")
    if vtol<=0: raise ValueError("settle_velocity_tolerance must be positive")
    for i in range(n+1):
        t=dur*i/n;x,v,z,w0=_spring_state(t,m,k,c,x0,v0,target)
        rows.append({"t":t,"value":x,"velocity":v})
        direction=1 if target>=x0 else -1
        peak_over=max(peak_over,max(0,direction*(x-target)))
    # first time after which all samples remain inside positional/velocity tolerance
    for i,r in enumerate(rows):
        if all(abs(q["value"]-target)<=tol and abs(q["velocity"])<=vtol for q in rows[i:]):
            settle=r["t"];break
    z=c/(2*math.sqrt(k*m)); regime="underdamped" if z<1-1e-9 else ("critical" if z<=1+1e-9 else "overdamped")
    findings=[]
    if settle is None:findings.append(finding("WARN","not-settled","spring did not settle within supplied duration",duration=dur,tolerance=tol))
    return {"tool":TOOL,"status":result_status(findings),"solver":"analytic","regime":regime,"damping_ratio":z,
            "natural_frequency_rad_s":math.sqrt(k/m),"overshoot":peak_over,"settling_time":settle,"samples":rows,"findings":findings}

if __name__=="__main__":
    raise SystemExit(_cli())

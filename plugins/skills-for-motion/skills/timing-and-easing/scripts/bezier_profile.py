#!/usr/bin/env python3
"""Evaluate cubic Bézier easing in the time domain, including input-progress inversion, velocity and acceleration."""

TOOL='bezier_profile'
PURPOSE='Evaluate cubic Bézier easing in the time domain, including input-progress inversion, velocity and acceleration.'
SELF_TEST={'x1': 0.25, 'y1': 0.1, 'x2': 0.25, 'y2': 1, 'samples': 41}
CONTRACT='CSS cubic-bezier mode follows the timing-function definition: input progress is the curve x-coordinate and output progress is y. Legacy scalar cubic inputs remain supported for explicit analytic studies.'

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

def _bez(p0,p1,p2,p3,t):
    u=1-t
    return u*u*u*p0+3*u*u*t*p1+3*u*t*t*p2+t*t*t*p3
def _dbez(p0,p1,p2,p3,t):
    u=1-t
    return 3*u*u*(p1-p0)+6*u*t*(p2-p1)+3*t*t*(p3-p2)
def _ddbez(p0,p1,p2,p3,t):
    return 6*(1-t)*(p2-2*p1+p0)+6*t*(p3-2*p2+p1)
def _solve_t_for_x(x,x1,x2):
    if x<=0:return 0.0
    if x>=1:return 1.0
    t=x
    for _ in range(8):
        fx=_bez(0,x1,x2,1,t)-x; d=_dbez(0,x1,x2,1,t)
        if abs(fx)<1e-12:return t
        if abs(d)<1e-10:break
        nt=t-fx/d
        if not 0<=nt<=1:break
        t=nt
    lo,hi=0.0,1.0
    for _ in range(60):
        t=(lo+hi)/2; fx=_bez(0,x1,x2,1,t)
        if fx<x:lo=t
        else:hi=t
    return (lo+hi)/2
def analyze(spec):
    raw_samples=spec.get("samples",101)
    if isinstance(raw_samples,bool): raise ValueError("samples must be an integer")
    n=int(raw_samples)
    if float(raw_samples)!=n or not 3<=n<=10001: raise ValueError("samples must be an integer from 3 through 10001")
    # CSS timing-function mode when x/y controls are supplied.
    if any(k in spec for k in ("x1","y1","x2","y2","control_points")):
        if "control_points" in spec:
            cp=spec["control_points"]
            if len(cp)!=2:raise ValueError("control_points must contain P1 and P2")
            x1,y1=nums(cp[0],"control_points[0]"); x2,y2=nums(cp[1],"control_points[1]")
        else:
            x1=num(spec.get("x1"),"x1");y1=num(spec.get("y1"),"y1");x2=num(spec.get("x2"),"x2");y2=num(spec.get("y2"),"y2")
        if not(0<=x1<=1 and 0<=x2<=1):raise ValueError("CSS cubic-bezier x1/x2 must be in [0,1]")
        rows=[]; vals=[]; findings=[]
        def value_at(progress):
            param=_solve_t_for_x(progress,x1,x2)
            return _bez(0,y1,y2,1,param)
        for i in range(n):
            x=i/(n-1); t=_solve_t_for_x(x,x1,x2)
            y=_bez(0,y1,y2,1,t); xp=_dbez(0,x1,x2,1,t); yp=_dbez(0,y1,y2,1,t)
            xpp=_ddbez(0,x1,x2,1,t); ypp=_ddbez(0,y1,y2,1,t)
            if abs(xp)>1e-12:
                dydx=yp/xp; d2=(ypp*xp-yp*xpp)/(xp**3); derivative_method="analytic"
            else:
                h=1e-5
                if x<=h:
                    f0,f1,f2=value_at(x),value_at(min(1.0,x+h)),value_at(min(1.0,x+2*h))
                    dydx=(f1-f0)/h; d2=(f2-2*f1+f0)/(h*h)
                elif x>=1-h:
                    f0,f1,f2=value_at(x),value_at(max(0.0,x-h)),value_at(max(0.0,x-2*h))
                    dydx=(f0-f1)/h; d2=(f0-2*f1+f2)/(h*h)
                else:
                    fm,f0,fp=value_at(x-h),value_at(x),value_at(x+h)
                    dydx=(fp-fm)/(2*h); d2=(fp-2*f0+fm)/(h*h)
                derivative_method="finite-difference-limit"
            rows.append({"input_progress":x,"parameter_t":t,"output_progress":y,"velocity":dydx,"acceleration":d2,"derivative_method":derivative_method})
            vals.append(y)
        if any(b<a-1e-10 for a,b in zip(vals,vals[1:])):findings.append(finding("WARN","output-reversal","output progress reverses"))
        return {"tool":TOOL,"status":result_status(findings),"mode":"css-cubic-bezier","control_points":[[x1,y1],[x2,y2]],
                "samples":rows,"output_range":[min(vals),max(vals)],
                "peak_velocity":max((abs(r["velocity"]) for r in rows if r["velocity"] is not None),default=None),
                "peak_acceleration":max((abs(r["acceleration"]) for r in rows if r["acceleration"] is not None),default=None),"findings":findings}
    # Legacy scalar cubic mode.
    p0=num(spec.get("p0",0),"p0");p1=num(spec.get("p1"),"p1");p2=num(spec.get("p2"),"p2");p3=num(spec.get("p3",1),"p3")
    rows=[]; vals=[]
    for i in range(n):
        t=i/(n-1); y=_bez(p0,p1,p2,p3,t); dy=_dbez(p0,p1,p2,p3,t); ddy=_ddbez(p0,p1,p2,p3,t)
        rows.append({"t":t,"value":y,"velocity_parameter":dy,"acceleration_parameter":ddy}); vals.append(y)
    mono=all(b>=a-1e-12 for a,b in zip(vals,vals[1:]))
    findings=[] if mono else [finding("WARN","non-monotone","scalar cubic reverses")]
    return {"tool":TOOL,"status":result_status(findings),"mode":"scalar-cubic","samples":rows,"range":[min(vals),max(vals)],
            "monotone_non_decreasing":mono,"findings":findings}

if __name__=="__main__":
    raise SystemExit(_cli())

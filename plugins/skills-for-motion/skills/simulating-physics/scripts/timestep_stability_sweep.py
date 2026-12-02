#!/usr/bin/env python3
"""Evaluate timestep stability using convergence between supplied runs or controlled oscillator probes, alongside travel-per-step diagnostics."""

TOOL='timestep_stability_sweep'
PURPOSE='Evaluate timestep stability using convergence between supplied runs or controlled oscillator probes, alongside travel-per-step diagnostics.'
SELF_TEST={'oscillator': {'mass': 1, 'stiffness': 100, 'damping': 0.5, 'x0': 1, 'v0': 0, 'duration': 2}, 'dts': [0.02, 0.01, 0.005], 'integrator': 'semi-implicit'}
CONTRACT='A fine-timestep run is treated as a numerical reference, not ground truth. Stability claims require representative states/forces and appropriate error observables.'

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
def _write(obj,path,pretty=False,source=None,force=False):
    text=json.dumps(obj,indent=2 if pretty else None,sort_keys=bool(pretty))+"\n"
    if path:
        sys.path.insert(0,str(Path(__file__).resolve().parent))
        from _safe_output import emit_json_text
        emit_json_text(text,path,source,force)
    sys.stdout.write(text)
def _cli():
    ap=argparse.ArgumentParser(description=PURPOSE, epilog=CONTRACT, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input",nargs="?",help="JSON input path (positional form)")
    ap.add_argument("--input",dest="input_flag",help="JSON input path (flag form; equivalent to positional input)")
    ap.add_argument("--output",help="optional JSON output path; refuses to replace an existing file unless --force")
    ap.add_argument("--force",action="store_true",help="replace an existing --output file")
    ap.add_argument("--pretty",action="store_true",help="pretty-print JSON")
    ap.add_argument("--self-test",action="store_true",help="run embedded deterministic fixture")
    ns=ap.parse_args()
    ip=None
    try:
        if ns.self_test:
            spec=SELF_TEST
        else:
            ip=ns.input_flag or ns.input
            if not ip: ap.error("provide INPUT/--input or --self-test")
            spec=_load(ip)
        out=analyze(spec)
        _write(out,ns.output,ns.pretty,ip,ns.force)
        return 1 if out.get("status")=="FAIL" else 0
    except Exception as exc:
        # Errors go to stdout only; an existing output file is never replaced by an error record.
        err={"tool":TOOL,"status":"FAIL","error":str(exc),"error_type":type(exc).__name__}
        _write(err,None,ns.pretty)
        return 2

def _simulate(cfg,dt,integrator):
    m=num(cfg.get("mass",1),"mass");k=num(cfg.get("stiffness",100),"stiffness");c=num(cfg.get("damping",0),"damping")
    x=num(cfg.get("x0",1),"x0");v=num(cfg.get("v0",0),"v0");duration=num(cfg.get("duration",1),"duration")
    if min(m,k,dt,duration)<=0: raise ValueError("mass/stiffness/dt/duration must be positive")
    n=int(math.ceil(duration/dt)); dt=duration/n; e0=.5*m*v*v+.5*k*x*x; samples=[]
    for i in range(n+1):
        t=i*dt; e=.5*m*v*v+.5*k*x*x; samples.append({"t":t,"value":x,"velocity":v,"energy":e})
        if i==n:break
        a=(-c*v-k*x)/m
        if integrator=="explicit":
            x=x+dt*v; v=v+dt*a
        elif integrator=="semi-implicit":
            v=v+dt*a; x=x+dt*v
        elif integrator=="velocity-verlet":
            # damping approximated using current velocity in each acceleration evaluation
            x2=x+v*dt+0.5*a*dt*dt
            a2=(-c*(v+a*dt)-k*x2)/m
            v=v+0.5*(a+a2)*dt; x=x2
        else: raise ValueError("integrator must be explicit, semi-implicit or velocity-verlet")
    return {"dt":dt,"samples":samples,"energy_drift":(samples[-1]["energy"]-e0)/max(abs(e0),1e-12)}
def _interp(samples,t):
    if t<=samples[0]["t"]:return num(samples[0]["value"])
    if t>=samples[-1]["t"]:return num(samples[-1]["value"])
    for a,b in zip(samples,samples[1:]):
        if a["t"]<=t<=b["t"]:
            u=(t-a["t"])/(b["t"]-a["t"]);return num(a["value"])+(num(b["value"])-num(a["value"]))*u
def _compare(run,ref):
    errs=[]
    for s in run["samples"]:
        errs.append((_interp(ref["samples"],s["t"])-num(s["value"]))**2)
    return math.sqrt(mean(errs))
def analyze(spec):
    findings=[]; runs=[]
    if "runs" in spec:
        for i,r in enumerate(spec["runs"]):
            dt=num(r.get("dt"),f"runs[{i}].dt"); samples=r.get("samples",[])
            if len(samples)<2:raise ValueError("each run needs >=2 samples")
            runs.append({"dt":dt,"samples":sorted(samples,key=lambda s:num(s.get("t"))),
                         "energy_drift":r.get("energy_drift")})
    elif "oscillator" in spec:
        dts=sorted([num(x,"dt") for x in spec.get("dts",[])],reverse=True)
        if len(dts)<2:raise ValueError("dts must contain at least two step sizes")
        runs=[_simulate(spec["oscillator"],dt,str(spec.get("integrator","semi-implicit"))) for dt in dts]
    else:
        # retain legacy scale diagnostic, but clearly return no convergence claim
        fps=num(spec.get("fps"),"fps");sub=int(spec.get("substeps",1));speed=num(spec.get("max_speed"),"max_speed");feat=num(spec.get("min_feature"),"min_feature")
        frac=speed/(fps*sub)/feat
        limit=num(spec.get("max_travel_fraction",0.5),"max_travel_fraction")
        if frac>limit:findings.append(finding("WARN","travel-fraction","travel per substep exceeds authored limit",fraction=frac,limit=limit))
        return {"tool":TOOL,"status":result_status(findings),"mode":"scale-only","travel_fraction":frac,
                "findings":findings+[finding("WARN","no-convergence-runs","stability/convergence was not tested; provide runs or oscillator+dts")]}
    runs=sorted(runs,key=lambda r:r["dt"],reverse=True);ref=runs[-1]; comps=[]
    for r in runs[:-1]:
        comps.append({"dt":r["dt"],"rms_vs_finest":_compare(r,ref),"energy_drift":r.get("energy_drift")})
    errs=[c["rms_vs_finest"] for c in comps]
    if len(errs)>=2 and all(e>0 for e in errs):
        orders=[]
        for a,b in zip(comps,comps[1:]):
            ratio=a["dt"]/b["dt"]
            if ratio>1 and b["rms_vs_finest"]>0: orders.append(math.log(a["rms_vs_finest"]/b["rms_vs_finest"])/math.log(ratio))
    else: orders=[]
    tol=spec.get("max_rms_error")
    if tol is not None:
        t=num(tol,"max_rms_error")
        for c in comps:
            if c["rms_vs_finest"]>t:findings.append(finding("WARN","convergence-error","run differs from finest reference",dt=c["dt"],rms=c["rms_vs_finest"],threshold=t))
    maxdrift=spec.get("max_abs_energy_drift")
    if maxdrift is not None:
        md=num(maxdrift,"max_abs_energy_drift")
        for r in runs:
            if r.get("energy_drift") is not None and abs(num(r["energy_drift"]))>md:
                findings.append(finding("WARN","energy-drift","energy drift exceeds threshold",dt=r["dt"],drift=r["energy_drift"],threshold=md))
    return {"tool":TOOL,"status":result_status(findings),"mode":"convergence","reference_dt":ref["dt"],"comparisons":comps,
            "observed_orders":orders,"median_observed_order":statistics.median(orders) if orders else None,
            "runs":[{"dt":r["dt"],"energy_drift":r.get("energy_drift"),"sample_count":len(r["samples"])} for r in runs],"findings":findings}

if __name__=="__main__":
    raise SystemExit(_cli())

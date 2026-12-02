#!/usr/bin/env python3
"""Estimate lead/lag and coupling between primary and secondary motion channels using resampling and normalized cross-correlation."""

TOOL='secondary_overlap'
PURPOSE='Estimate lead/lag and coupling between primary and secondary motion channels using resampling and normalized cross-correlation.'
SELF_TEST={'primary': [{'t': 0, 'value': 0}, {'t': 0.25, 'value': 1}, {'t': 0.5, 'value': 0}, {'t': 0.75, 'value': -1}, {'t': 1, 'value': 0}], 'secondary': [{'t': 0, 'value': 0}, {'t': 0.25, 'value': 0}, {'t': 0.5, 'value': 1}, {'t': 0.75, 'value': 0}, {'t': 1, 'value': -1}], 'max_lag_seconds': 0.5, 'sample_rate': 20}
CONTRACT='Positive lag means the secondary channel follows the primary. Cross-correlation estimates temporal coupling, not artistic appropriateness; non-stationary or multi-event performances may require event-wise analysis.'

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

def _series(raw,label):
    if not isinstance(raw,list) or len(raw)<3: raise ValueError(f"{label} must contain at least 3 samples")
    out=[]
    for i,s in enumerate(raw):
        if not isinstance(s,dict): raise ValueError(f"{label}[{i}] must be object")
        out.append((num(s.get("t"),f"{label}[{i}].t"),num(s.get("value",s.get("position")),f"{label}[{i}].value")))
    out.sort()
    if any(b[0]<=a[0] for a,b in zip(out,out[1:])): raise ValueError(f"{label} times must strictly increase")
    return out
def _interp(series,t):
    if t<=series[0][0]: return series[0][1]
    if t>=series[-1][0]: return series[-1][1]
    for a,b in zip(series,series[1:]):
        if a[0]<=t<=b[0]:
            u=(t-a[0])/(b[0]-a[0]); return a[1]+u*(b[1]-a[1])
    return series[-1][1]
def _corr(a,b):
    ma=mean(a);mb=mean(b); da=[x-ma for x in a]; db=[x-mb for x in b]
    den=math.sqrt(sum(x*x for x in da)*sum(y*y for y in db))
    return 0.0 if den<=1e-15 else sum(x*y for x,y in zip(da,db))/den
def analyze(spec):
    if "primary" not in spec or "secondary" not in spec:
        # old single-channel spacing input: retain useful metrics but cannot fabricate lag
        raw=spec.get("samples",[])
        s=_series([{"t":x.get("t",i),"value":x.get("value",x.get("position",0))} for i,x in enumerate(raw)],"samples")
        speeds=[abs(b[1]-a[1])/(b[0]-a[0]) for a,b in zip(s,s[1:])]
        return {"tool":TOOL,"status":"WARN","mode":"single-channel","peak_speed":max(speeds) if speeds else 0,
                "lag_seconds":None,"correlation":None,"findings":[finding("WARN","missing-secondary","lag requires primary and secondary channels")]}
    p=_series(spec["primary"],"primary"); s=_series(spec["secondary"],"secondary")
    start=max(p[0][0],s[0][0]); end=min(p[-1][0],s[-1][0])
    if end<=start: raise ValueError("primary and secondary have no overlapping time interval")
    rate=num(spec.get("sample_rate",60),"sample_rate")
    if rate<=0 or rate>2000: raise ValueError("sample_rate out of range")
    dt=1/rate; n=max(3,int(math.floor((end-start)/dt))+1)
    times=[start+i*(end-start)/(n-1) for i in range(n)]
    pv=[_interp(p,t) for t in times]; sv=[_interp(s,t) for t in times]
    maxlag=num(spec.get("max_lag_seconds",(end-start)/3),"max_lag_seconds")
    maxk=min(n-2,int(round(maxlag/dt)))
    scored=[]
    for k in range(-maxk,maxk+1):
        if k<0: a=pv[-k:]; b=sv[:len(sv)+k]
        elif k>0: a=pv[:-k]; b=sv[k:]
        else: a=pv; b=sv
        if len(a)>=3: scored.append((k,_corr(a,b)))
    k,c=max(scored,key=lambda x:abs(x[1]))
    lag=k*dt  # positive => secondary occurs later
    findings=[]
    if spec.get("expected_lag_range"):
        lo,hi=nums(spec["expected_lag_range"],"expected_lag_range")[:2]
        if not(lo<=lag<=hi): findings.append(finding("WARN","lag-range","estimated lag lies outside expected range",lag_seconds=lag,expected=[lo,hi]))
    return {"tool":TOOL,"status":result_status(findings),"mode":"cross-correlation","lag_seconds":lag,
            "lag_samples":k,"correlation":c,"sample_rate":rate,"overlap":[start,end],"findings":findings}

if __name__=="__main__":
    raise SystemExit(_cli())

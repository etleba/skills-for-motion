#!/usr/bin/env python3
"""Audit loop closure in value, velocity, acceleration and optional rendered endpoint pixels."""

TOOL='loop_seam_audit'
PURPOSE='Audit loop closure in value, velocity, acceleration and optional rendered endpoint pixels.'
SELF_TEST={'samples': [{'t': 0, 'value': [0, 0]}, {'t': 0.25, 'value': [1, 0]}, {'t': 0.5, 'value': [0, 0]}, {'t': 0.75, 'value': [-1, 0]}, {'t': 1, 'value': [0, 0]}], 'position_tolerance': 0.01, 'velocity_tolerance': 0.2, 'acceleration_tolerance': 2.0}
CONTRACT='The seam audit can now combine mathematical boundary continuity with actual decoded endpoint-frame evidence. A renderer/browser may still require broader temporal review beyond the two endpoints.'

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

def _subv(a,b):
    if isinstance(a,(list,tuple)) or isinstance(b,(list,tuple)):
        aa=nums(a,"a"); bb=nums(b,"b")
        if len(aa)!=len(bb): raise ValueError("vector dimensions differ")
        return [x-y for x,y in zip(aa,bb)]
    return num(a)-num(b)
def _mul(v,s): return [x*s for x in v] if isinstance(v,list) else v*s
def _mag(v): return math.sqrt(sum(x*x for x in v)) if isinstance(v,list) else abs(v)
def _pixel_diff(a,b):
    try: from PIL import Image,ImageChops,ImageStat
    except ImportError as exc: raise ValueError("Pillow is required for rendered endpoint comparison") from exc
    with Image.open(a).convert("RGBA") as ia,Image.open(b).convert("RGBA") as ib:
        if ia.size!=ib.size:return {"same_dimensions":False,"size_a":ia.size,"size_b":ib.size}
        d=ImageChops.difference(ia,ib);st=ImageStat.Stat(d)
        return {"same_dimensions":True,"size":ia.size,"mean_abs_channel_difference":sum(st.mean)/len(st.mean),"peak_channel_difference":max(x[1] for x in d.getextrema())}
def analyze(spec):
    raw=spec.get("samples",[]); findings=[]; out={}
    if raw:
        if not isinstance(raw,list) or len(raw)<5: raise ValueError("samples must contain at least five items for derivative seam analysis")
        rows=sorted([{"t":num(s.get("t"),"t"),"value":s.get("value")} for s in raw],key=lambda r:r["t"])
        if any(b["t"]<=a["t"] for a,b in zip(rows,rows[1:])): raise ValueError("times must strictly increase")
        def slope(a,b): return _mul(_subv(b["value"],a["value"]),1/(b["t"]-a["t"]))
        v0=slope(rows[0],rows[1]); v1=slope(rows[-2],rows[-1])
        a0=_mul(_subv(slope(rows[1],rows[2]),v0),2/(rows[2]["t"]-rows[0]["t"]))
        a1=_mul(_subv(v1,slope(rows[-3],rows[-2])),2/(rows[-1]["t"]-rows[-3]["t"]))
        pd=_mag(_subv(rows[-1]["value"],rows[0]["value"])); vd=_mag(_subv(v1,v0)); ad=_mag(_subv(a1,a0))
        pt=num(spec.get("position_tolerance",spec.get("tolerance",0.01)),"position_tolerance")
        vt=num(spec.get("velocity_tolerance",pt*10),"velocity_tolerance"); at=num(spec.get("acceleration_tolerance",vt*10),"acceleration_tolerance")
        if pt<0 or vt<0 or at<0: raise ValueError("seam tolerances must be non-negative")
        if pd>pt: findings.append(finding("FAIL","position-seam","endpoint position mismatch",difference=pd,tolerance=pt))
        if vd>vt: findings.append(finding("WARN","velocity-seam","endpoint velocity mismatch",difference=vd,tolerance=vt))
        if ad>at: findings.append(finding("WARN","acceleration-seam","endpoint acceleration mismatch",difference=ad,tolerance=at))
        out.update({"period":rows[-1]["t"]-rows[0]["t"],"position_difference":pd,"velocity_difference":vd,"acceleration_difference":ad,
                    "endpoint_velocity":{"start":v0,"end":v1},"endpoint_acceleration":{"start":a0,"end":a1}})
    first=spec.get("first_frame");last=spec.get("last_frame")
    if first or last:
        if not(first and last):findings.append(finding("FAIL","missing-render-endpoint","both first_frame and last_frame are required"))
        elif not Path(first).exists() or not Path(last).exists():findings.append(finding("FAIL","missing-render-endpoint","rendered endpoint file missing"))
        else:
            pdiff=_pixel_diff(first,last);out["pixel_endpoint"]=pdiff
            if pdiff.get("same_dimensions") is False:findings.append(finding("FAIL","pixel-dimensions","rendered endpoints have different dimensions"))
            else:
                tol=num(spec.get("pixel_mean_tolerance",0),"pixel_mean_tolerance")
                if tol<0: raise ValueError("pixel_mean_tolerance must be non-negative")
                if pdiff["mean_abs_channel_difference"]>tol:findings.append(finding("WARN","pixel-seam","rendered endpoint pixels differ",mean=pdiff["mean_abs_channel_difference"],tolerance=tol))
    if not raw and not(first or last):raise ValueError("provide samples and/or first_frame+last_frame")
    return {"tool":TOOL,"status":result_status(findings),**out,"findings":findings}

if __name__=="__main__":
    raise SystemExit(_cli())

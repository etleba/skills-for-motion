#!/usr/bin/env python3
"""Compute perspective or orthographic projection scale, field of view and projected object size across distances."""

TOOL='camera_projection_math'
PURPOSE='Compute perspective or orthographic projection scale, field of view and projected object size across distances.'
SELF_TEST={'projection': 'perspective', 'focal_mm': 50, 'sensor_width_mm': 36, 'sensor_height_mm': 24, 'object_size': [1, 2], 'distances': [2, 4, 8]}
CONTRACT='Perspective projection uses a physical focal/sensor model. Orthographic projection explicitly preserves projected scale with distance.'

import argparse, json, math, statistics, hashlib, os, re, struct, sys, random
from pathlib import Path
from _safe_output import emit_json_text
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
def _write(obj, path, pretty=False, source=None, force=False):
    text=json.dumps(obj,indent=2 if pretty else None,sort_keys=bool(pretty))+"\n"
    emit_json_text(text, path, source, force)
def _cli():
    ap=argparse.ArgumentParser(description=PURPOSE, epilog=CONTRACT, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input",nargs="?",help="JSON input path (positional form)")
    ap.add_argument("--input",dest="input_flag",help="JSON input path (flag form; equivalent to positional input)")
    ap.add_argument("--output",help="optional JSON output path")
    ap.add_argument("--force",action="store_true",help="replace an existing output file")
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
        err={"tool":TOOL,"status":"FAIL","error":str(exc),"error_type":type(exc).__name__}
        sys.stderr.write(json.dumps(err,sort_keys=True)+"\n")
        return 2

def analyze(spec):
    mode=str(spec.get("projection","perspective"));obj=spec.get("object_size",1)
    if isinstance(obj,(int,float)):ow=oh=num(obj,"object_size")
    else:ow,oh=nums(obj,"object_size")[:2]
    findings=[];rows=[]
    if mode=="perspective":
        focal=num(spec.get("focal_mm"),"focal_mm");sw=num(spec.get("sensor_width_mm",36),"sensor_width_mm");sh=num(spec.get("sensor_height_mm",sw*2/3),"sensor_height_mm")
        if min(focal,sw,sh)<=0:raise ValueError("focal/sensor dimensions must be positive")
        hfov=2*math.degrees(math.atan(sw/(2*focal)));vfov=2*math.degrees(math.atan(sh/(2*focal)))
        for d0 in spec.get("distances",[]):
            d=num(d0,"distance")
            if d<=0:raise ValueError("distance must be positive")
            sensor_w=focal*ow/d;sensor_h=focal*oh/d
            rows.append({"distance":d,"projected_sensor_width_mm":sensor_w,"projected_sensor_height_mm":sensor_h,
                         "frame_width_fraction":sensor_w/sw,"frame_height_fraction":sensor_h/sh})
        return {"tool":TOOL,"status":"PASS","projection":"perspective","horizontal_fov_deg":hfov,"vertical_fov_deg":vfov,"samples":rows,"findings":[]}
    if mode=="orthographic":
        aspect=num(spec.get("aspect",16/9),"aspect")
        if aspect<=0: raise ValueError("aspect must be positive")
        if spec.get("ortho_width") is not None:
            width=num(spec.get("ortho_width"),"ortho_width"); height=width/aspect
        elif spec.get("ortho_height") is not None:
            height=num(spec.get("ortho_height"),"ortho_height"); width=height*aspect
        else:
            raise ValueError("orthographic projection requires ortho_width or ortho_height")
        if width<=0 or height<=0:raise ValueError("orthographic dimensions must be positive")
        # distance intentionally does not change projected size
        for d0 in spec.get("distances",[1]):
            d=num(d0,"distance")
            rows.append({"distance":d,"frame_width_fraction":ow/width,"frame_height_fraction":oh/height})
        return {"tool":TOOL,"status":"PASS","projection":"orthographic","ortho_width":width,"ortho_height":height,"samples":rows,"findings":[]}
    raise ValueError("projection must be perspective or orthographic")

if __name__=="__main__":
    raise SystemExit(_cli())

#!/usr/bin/env python3
"""Build bounded easing, path, choreography, retarget and periodic-track artefacts."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any


def finite(value: Any,label: str) -> float:
    if isinstance(value,bool): raise ValueError(f"{label} must be numeric, not boolean")
    try: out=float(value)
    except (TypeError,ValueError) as exc: raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out): raise ValueError(f"{label} must be finite")
    return out


def positive(value: Any,label: str) -> float:
    out=finite(value,label)
    if out<=0: raise ValueError(f"{label} must be positive")
    return out


def count(value: Any,label: str,minimum: int=2,maximum: int=100001) -> int:
    if isinstance(value,bool): raise ValueError(f"{label} must be an integer")
    out=int(value)
    if float(value)!=out or not minimum<=out<=maximum: raise ValueError(f"{label} must be an integer from {minimum} through {maximum}")
    return out


def emit(obj: Any,output: str|None,force: bool) -> None:
    text=json.dumps(obj,indent=2,ensure_ascii=False,sort_keys=True)+"\n"
    if output:
        target=Path(output).expanduser().resolve()
        if target.exists() and not force: raise ValueError(f"output exists; pass --force to replace it: {target}")
        target.parent.mkdir(parents=True,exist_ok=True); target.write_text(text,encoding="utf-8")
    else: sys.stdout.write(text)

def ease(name: str,t: float) -> float:
    if name=="linear": return t
    if name=="ease-in": return t*t*t
    if name=="ease-out": return 1-(1-t)**3
    if name=="ease-in-out": return 4*t*t*t if t<.5 else 1-((-2*t+2)**3)/2
    if name=="smoothstep": return t*t*(3-2*t)
    if name=="smootherstep": return t*t*t*(t*(t*6-15)+10)
    if name=="back-out":
        c1=1.70158; c3=c1+1; return 1+c3*(t-1)**3+c1*(t-1)**2
    raise ValueError(f"unknown easing: {name}")


def ease_d(name: str,t: float) -> float:
    if name=="linear": return 1.0
    if name=="ease-in": return 3*t*t
    if name=="ease-out": return 3*(1-t)**2
    if name=="ease-in-out": return 12*t*t if t<.5 else 3*(-2*t+2)**2
    if name=="smoothstep": return 6*t*(1-t)
    if name=="smootherstep": return 30*t*t*(t-1)*(t-1)
    if name=="back-out":
        c1=1.70158; c3=c1+1; return 3*c3*(t-1)**2+2*c1*(t-1)
    raise ValueError(f"unknown easing: {name}")


def catmull(points: list[list[float]],t: float) -> list[float]:
    seg=min(len(points)-2,int(t*(len(points)-1))); local=t*(len(points)-1)-seg
    p0=points[max(0,seg-1)]; p1=points[seg]; p2=points[seg+1]; p3=points[min(len(points)-1,seg+2)]
    def c(v0,v1,v2,v3,u): return .5*((2*v1)+(-v0+v2)*u+(2*v0-5*v1+4*v2-v3)*u*u+(-v0+3*v1-3*v2+v3)*u*u*u)
    return [c(p0[j],p1[j],p2[j],p3[j],local) for j in range(len(p1))]

def parse_points(text: str) -> list[list[float]]:
    points=[]
    for i,part in enumerate(text.split(";")):
        coords=[finite(x,f"point[{i}]") for x in part.split(",")]
        if len(coords)!=2: raise ValueError("path points must be 2D x,y pairs")
        points.append(coords)
    if len(points)<2: raise ValueError("need at least two path points")
    return points


def cmd_easing(a) -> dict[str,Any]:
    n=count(a.samples,"samples"); duration=positive(a.duration,"duration")
    rows=[]
    for i in range(n):
        t=i/(n-1); rows.append({"t":t,"time":t*duration,"value":ease(a.curve,t)})
    out={"operator":"easing","curve":a.curve,"duration":duration,"samples":rows}
    if a.css:
        body=",\n".join(f"  {r['t']*100:.3f}% {{ --motion-value: {r['value']:.6f}; }}" for r in rows)
        out["css"]="@keyframes generated-motion {\n"+body+"\n}"
    return out


def cmd_path(a) -> dict[str,Any]:
    points=parse_points(a.points); n=count(a.samples,"samples")
    raw=[catmull(points,i/(n-1)) for i in range(n)]
    lengths=[0.0]
    for left,right in zip(raw,raw[1:]): lengths.append(lengths[-1]+math.dist(left,right))
    if a.arc_length and lengths[-1]>0:
        targets=[lengths[-1]*i/(n-1) for i in range(n)]; retimed=[]; j=1
        for target in targets:
            while j<len(lengths)-1 and lengths[j]<target: j+=1
            lo=max(0,j-1); span=lengths[j]-lengths[lo]
            u=0.0 if span==0 else (target-lengths[lo])/span
            retimed.append([raw[lo][k]+(raw[j][k]-raw[lo][k])*u for k in range(2)])
        raw=retimed
    return {"operator":"path","samples":[{"t":i/(n-1),"x":p[0],"y":p[1]} for i,p in enumerate(raw)],"svg_path":"M "+" L ".join(f"{p[0]:.3f},{p[1]:.3f}" for p in raw),"arc_length_retimed":bool(a.arc_length)}

def cmd_choreography(a) -> dict[str,Any]:
    names=[x.strip() for x in a.items.split(",") if x.strip()]
    if not names: raise ValueError("items must contain at least one name")
    if len(set(names))!=len(names): raise ValueError("item names must be unique")
    start=finite(a.start,"start"); duration=positive(a.duration,"duration"); stagger=finite(a.stagger,"stagger")
    if stagger<0: raise ValueError("stagger must be non-negative")
    events=[]
    for i,name in enumerate(names):
        event_start=start+i*stagger
        events.append({"id":name,"start":event_start,"peak":event_start+duration*.55,"end":event_start+duration})
    return {"operator":"choreography","events":events,"total_duration":events[-1]["end"]-start,
            "interpretation_boundary":"The .55 peak is only a builder convenience marker; event meaning and perceptual peak require authored review."}


def hermite(p0: float,v0: float,p1: float,v1: float,duration: float,u: float) -> tuple[float,float]:
    h00=2*u**3-3*u**2+1; h10=u**3-2*u**2+u; h01=-2*u**3+3*u**2; h11=u**3-u**2
    value=h00*p0+h10*duration*v0+h01*p1+h11*duration*v1
    dv=(6*u*u-6*u)*p0+(3*u*u-4*u+1)*duration*v0+(-6*u*u+6*u)*p1+(3*u*u-2*u)*duration*v1
    return value,dv/duration


def cmd_retarget(a) -> dict[str,Any]:
    progress=finite(a.interrupt,"interrupt")
    if not 0<=progress<=1: raise ValueError("interrupt must be in [0,1]")
    start=finite(a.start,"start"); old=finite(a.original_target,"original-target"); new=finite(a.new_target,"new-target")
    old_duration=positive(a.original_duration,"original-duration"); new_duration=positive(a.new_duration,"new-duration")
    final_velocity=finite(a.final_velocity,"final-velocity"); n=count(a.samples,"samples")
    current=start+(old-start)*ease(a.curve,progress)
    incoming=(old-start)*ease_d(a.curve,progress)/old_duration
    rows=[]
    for i in range(n):
        u=i/(n-1); value,velocity=hermite(current,incoming,new,final_velocity,new_duration,u)
        rows.append({"t":u*new_duration,"progress":u,"value":value,"velocity":velocity})
    return {"operator":"retarget","interrupt_progress":progress,"current_value":current,"incoming_velocity":incoming,"new_segment":rows,"velocity_difference":abs(rows[0]["velocity"]-incoming),"model":"cubic-hermite"}

def cmd_loop(a) -> dict[str,Any]:
    n=count(a.samples,"samples",5); duration=positive(a.duration,"duration")
    cycles=finite(a.cycles,"cycles")
    if cycles<=0 or not cycles.is_integer(): raise ValueError("seamless periodic loop requires a positive integer cycle count")
    center=finite(a.center,"center"); amplitude=finite(a.amplitude,"amplitude"); phase=finite(a.phase,"phase")
    rows=[]
    omega=2*math.pi*cycles/duration
    for i in range(n):
        t=duration*i/(n-1); angle=2*math.pi*(cycles*t/duration+phase)
        rows.append({"time":t,"progress":t/duration,"value":center+amplitude*math.sin(angle),"velocity":amplitude*omega*math.cos(angle),"acceleration":-amplitude*omega*omega*math.sin(angle)})
    return {"operator":"loop","period":duration,"cycles":int(cycles),"samples":rows,"closure":{"position":abs(rows[-1]["value"]-rows[0]["value"]),"velocity":abs(rows[-1]["velocity"]-rows[0]["velocity"]),"acceleration":abs(rows[-1]["acceleration"]-rows[0]["acceleration"])},
            "interpretation_boundary":"Analytic parameter closure does not prove rendered pixel, simulation-state, random-seed or compositor-history closure."}


def self_test() -> dict[str,Any]:
    class A: pass
    r=A(); r.start=0.; r.original_target=10.; r.new_target=4.; r.interrupt=.4; r.curve="smoothstep"; r.samples=11; r.original_duration=1.; r.new_duration=.5; r.final_velocity=0.
    ret=cmd_retarget(r)
    l=A(); l.center=0.; l.amplitude=1.; l.cycles=1.; l.phase=0.; l.duration=1.; l.samples=33
    loop=cmd_loop(l)
    checks={"ease":abs(ease("smoothstep",.5)-.5)<1e-9,"retarget_velocity":ret["velocity_difference"]<1e-9,"loop_derivatives":max(loop["closure"].values())<1e-9,"path":len(parse_points("0,0;10,10"))==2}
    return {"status":"PASS" if all(checks.values()) else "FAIL","checks":checks}

def output_flags(p):
    p.add_argument("--output"); p.add_argument("--force",action="store_true")


def main() -> int:
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("--self-test",action="store_true"); sp=ap.add_subparsers(dest="cmd")
    p=sp.add_parser("easing"); p.add_argument("--curve",default="ease-in-out",choices=["linear","ease-in","ease-out","ease-in-out","smoothstep","smootherstep","back-out"]); p.add_argument("--duration",type=float,default=.6); p.add_argument("--samples",type=int,default=21); p.add_argument("--css",action="store_true"); output_flags(p); p.set_defaults(fn=cmd_easing)
    p=sp.add_parser("path"); p.add_argument("--points",required=True); p.add_argument("--samples",type=int,default=41); p.add_argument("--arc-length",action="store_true"); output_flags(p); p.set_defaults(fn=cmd_path)
    p=sp.add_parser("choreography"); p.add_argument("--items",required=True); p.add_argument("--start",type=float,default=0); p.add_argument("--duration",type=float,default=.5); p.add_argument("--stagger",type=float,default=.08); output_flags(p); p.set_defaults(fn=cmd_choreography)
    p=sp.add_parser("retarget"); p.add_argument("--start",type=float,required=True); p.add_argument("--original-target",type=float,required=True); p.add_argument("--new-target",type=float,required=True); p.add_argument("--interrupt",type=float,default=.5); p.add_argument("--curve",default="smoothstep",choices=["linear","ease-in","ease-out","ease-in-out","smoothstep","smootherstep"]); p.add_argument("--original-duration",type=float,default=1.0); p.add_argument("--new-duration",type=float,default=1.0); p.add_argument("--final-velocity",type=float,default=0.0); p.add_argument("--samples",type=int,default=21); output_flags(p); p.set_defaults(fn=cmd_retarget)
    p=sp.add_parser("loop"); p.add_argument("--center",type=float,default=0); p.add_argument("--amplitude",type=float,default=1); p.add_argument("--cycles",type=float,default=1); p.add_argument("--phase",type=float,default=0); p.add_argument("--duration",type=float,default=1); p.add_argument("--samples",type=int,default=33); output_flags(p); p.set_defaults(fn=cmd_loop)
    a=ap.parse_args()
    try:
        if a.self_test: report=self_test()
        else:
            if not a.cmd: ap.error("choose an operator or --self-test")
            report=a.fn(a)
        emit(report,getattr(a,"output",None),getattr(a,"force",False)); return 0 if report.get("status","PASS")=="PASS" else 1
    except (ValueError,OSError,TypeError,KeyError) as exc:
        print(f"error: {exc}",file=sys.stderr); return 2


if __name__=="__main__": raise SystemExit(main())

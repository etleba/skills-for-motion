#!/usr/bin/env python3
"""Search bounded Bézier or spring candidates against caller-authored mechanical objectives."""
from __future__ import annotations

import argparse
import itertools
import json
import math
import sys
from pathlib import Path
from typing import Any

TOOL="motion_candidate_search"


def finite(value: Any,label: str) -> float:
    if isinstance(value,bool): raise ValueError(f"{label} must be numeric, not boolean")
    try: out=float(value)
    except (TypeError,ValueError) as exc: raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out): raise ValueError(f"{label} must be finite")
    return out


def integer(value: Any,label: str,minimum: int,maximum: int) -> int:
    if isinstance(value,bool): raise ValueError(f"{label} must be an integer")
    out=int(value)
    if float(value)!=out or not minimum<=out<=maximum: raise ValueError(f"{label} must be an integer from {minimum} through {maximum}")
    return out


def load(path: str) -> dict[str,Any]:
    value=json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value,dict): raise ValueError("input root must be an object")
    return value

def bezier_coord(t: float,p1: float,p2: float) -> float:
    u=1-t
    return 3*u*u*t*p1+3*u*t*t*p2+t**3


def invert_x(x: float,x1: float,x2: float) -> float:
    lo,hi=0.0,1.0
    for _ in range(60):
        mid=(lo+hi)/2
        if bezier_coord(mid,x1,x2)<x: lo=mid
        else: hi=mid
    return (lo+hi)/2


def sample_bezier(params: tuple[float,...],count: int) -> list[float]:
    x1,y1,x2,y2=params
    if not 0<=x1<=1 or not 0<=x2<=1: raise ValueError("Bezier x controls must be in [0,1]")
    return [bezier_coord(invert_x(i/(count-1),x1,x2),y1,y2) for i in range(count)]


def spring_value(t: float,mass: float,stiffness: float,damping: float) -> float:
    if mass<=0 or stiffness<=0 or damping<0: raise ValueError("spring mass/stiffness must be positive and damping non-negative")
    w0=math.sqrt(stiffness/mass); ratio=damping/(2*math.sqrt(stiffness*mass))
    if ratio<1-1e-9:
        wd=w0*math.sqrt(1-ratio*ratio); b=ratio/math.sqrt(1-ratio*ratio)
        return 1-math.exp(-ratio*w0*t)*(math.cos(wd*t)+b*math.sin(wd*t))
    if ratio<=1+1e-9: return 1-math.exp(-w0*t)*(1+w0*t)
    root=math.sqrt(ratio*ratio-1); r1=-w0*(ratio-root); r2=-w0*(ratio+root)
    a=r2/(r1-r2); b=-r1/(r1-r2)
    return 1-(a*math.exp(r1*t)+b*math.exp(r2*t))

def derivatives(values: list[float],dt: float) -> tuple[list[float],list[float],list[float]]:
    velocity=[(b-a)/dt for a,b in zip(values,values[1:])]
    acceleration=[(b-a)/dt for a,b in zip(velocity,velocity[1:])]
    jerk=[(b-a)/dt for a,b in zip(acceleration,acceleration[1:])]
    return velocity,acceleration,jerk


def metrics(values: list[float],duration: float,tolerance: float) -> dict[str,float]:
    dt=duration/(len(values)-1); velocity,acceleration,jerk=derivatives(values,dt)
    settle=duration
    for i in range(len(values)):
        if all(abs(value-1)<=tolerance for value in values[i:]):
            settle=i*dt; break
    return {
        "peak_velocity":max(map(abs,velocity),default=0.0),
        "peak_acceleration":max(map(abs,acceleration),default=0.0),
        "peak_jerk":max(map(abs,jerk),default=0.0),
        "overshoot":max(0.0,max(values)-1.0),
        "undershoot":max(0.0,-min(values)),
        "settling_time":settle,
        "endpoint_error":abs(values[-1]-1.0),
    }


def candidate_values(raw: Any,label: str) -> list[float]:
    if not isinstance(raw,list) or not raw: raise ValueError(f"{label} must be a non-empty array")
    return [finite(value,f"{label}[{i}]") for i,value in enumerate(raw)]

def penalty(values: dict[str,float],objectives: dict[str,Any],weights: dict[str,Any]) -> tuple[float,dict[str,float]]:
    terms: dict[str,float]={}
    limits=(("max_jerk","peak_jerk","jerk"),("max_acceleration","peak_acceleration","acceleration"),("max_overshoot","overshoot","overshoot"))
    for objective,metric,name in limits:
        if objective in objectives:
            target=finite(objectives[objective],f"objectives.{objective}")
            if target<0: raise ValueError(f"objectives.{objective} must be non-negative")
            terms[name]=max(0.0,values[metric]-target)/max(1e-12,target if target else 1.0)
    for objective,metric,name in (("target_peak_velocity","peak_velocity","peak_velocity"),("target_settling_time","settling_time","settling")):
        if objective in objectives:
            target=finite(objectives[objective],f"objectives.{objective}")
            if target<=0: raise ValueError(f"objectives.{objective} must be positive")
            terms[name]=abs(values[metric]-target)/target
    terms["endpoint"]=values["endpoint_error"]
    score=0.0
    for name,value in terms.items():
        weight=finite(weights.get(name,1.0),f"weights.{name}")
        if weight<0: raise ValueError(f"weights.{name} must be non-negative")
        score+=weight*value
    return score,terms


def dominates(a: dict[str,float],b: dict[str,float],keys: list[str]) -> bool:
    return all(a[key]<=b[key]+1e-12 for key in keys) and any(a[key]<b[key]-1e-12 for key in keys)

def run(spec: dict[str,Any]) -> dict[str,Any]:
    family=str(spec.get("family","")); count=integer(spec.get("samples",101),"samples",11,10001)
    duration=finite(spec.get("duration",1.0),"duration")
    if duration<=0: raise ValueError("duration must be positive")
    tolerance=finite(spec.get("settle_tolerance",0.02),"settle_tolerance")
    if tolerance<=0: raise ValueError("settle_tolerance must be positive")
    grid=spec.get("candidates")
    if not isinstance(grid,dict): raise ValueError("candidates must be an object")
    if family=="bezier": keys=["x1","y1","x2","y2"]
    elif family=="spring": keys=["mass","stiffness","damping"]
    else: raise ValueError("family must be bezier or spring")
    axes=[candidate_values(grid.get(key),f"candidates.{key}") for key in keys]
    total=math.prod(len(axis) for axis in axes)
    maximum=integer(spec.get("max_candidates",100000),"max_candidates",1,1000000)
    if total>maximum: raise ValueError(f"candidate grid has {total} combinations, above max_candidates={maximum}")
    objectives=spec.get("objectives",{}); weights=spec.get("weights",{})
    if not isinstance(objectives,dict) or not isinstance(weights,dict): raise ValueError("objectives and weights must be objects")
    rows=[]
    for combo in itertools.product(*axes):
        if family=="bezier": values=sample_bezier(combo,count)
        else: values=[spring_value(duration*i/(count-1),*combo) for i in range(count)]
        measured=metrics(values,duration,tolerance); score,terms=penalty(measured,objectives,weights)
        rows.append({"params":dict(zip(keys,combo)),"metrics":measured,"score":score,"penalties":terms})
    rows.sort(key=lambda row:(row["score"],tuple(row["params"].values())))
    top_k=integer(spec.get("top_k",8),"top_k",1,50)
    pareto_keys=["peak_jerk","peak_acceleration","endpoint_error","overshoot","settling_time"]
    pareto=[row for row in rows if not any(other is not row and dominates(other["metrics"],row["metrics"],pareto_keys) for other in rows)]
    return {"tool":TOOL,"status":"PASS","family":family,"duration":duration,"evaluated":len(rows),"top":rows[:top_k],"pareto":pareto[:50],
            "interpretation_boundary":"Scores and objectives are caller-authored mechanical proxies over the enumerated candidates. This search does not infer aesthetic quality, semantic fit, or a global optimum outside the tested grid."}


def emit(report: dict[str,Any],output: str|None,force: bool) -> None:
    payload=json.dumps(report,indent=2,ensure_ascii=False,sort_keys=True)+"\n"
    if output:
        target=Path(output).expanduser().resolve()
        if target.exists() and not force: raise ValueError(f"output exists; pass --force to replace it: {target}")
        target.parent.mkdir(parents=True,exist_ok=True); target.write_text(payload,encoding="utf-8")
    else: sys.stdout.write(payload)


def self_test() -> dict[str,Any]:
    report=run({"family":"bezier","samples":101,"candidates":{"x1":[.2,.4],"y1":[0],"x2":[.6,.8],"y2":[1]},"objectives":{"target_peak_velocity":1.5,"max_overshoot":0.01},"top_k":2})
    checks={"count":report["evaluated"]==4,"top":len(report["top"])==2,"pareto":bool(report["pareto"]),"boundary":"caller-authored" in report["interpretation_boundary"]}
    return {"tool":TOOL,"status":"PASS" if all(checks.values()) else "FAIL","checks":checks}

def main() -> int:
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input",nargs="?",help="JSON candidate-search specification")
    ap.add_argument("--output"); ap.add_argument("--force",action="store_true")
    ap.add_argument("--self-test",action="store_true")
    a=ap.parse_args()
    try:
        report=self_test() if a.self_test else run(load(a.input)) if a.input else None
        if report is None: ap.error("input is required unless --self-test is used")
        emit(report,a.output,a.force); return 0 if report.get("status")=="PASS" else 1
    except (ValueError,OSError,TypeError,KeyError,json.JSONDecodeError) as exc:
        print(f"error: {exc}",file=sys.stderr); return 2


if __name__=="__main__": raise SystemExit(main())

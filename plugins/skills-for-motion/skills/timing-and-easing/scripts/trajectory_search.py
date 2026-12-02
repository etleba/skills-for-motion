#!/usr/bin/env python3
"""Search cubic Bézier trajectories using time-normalised mechanical objectives."""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from pathlib import Path
from typing import Any
from _schema_check import require_valid

TOOL="trajectory_search"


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


def vec(value: Any,label: str,dimension: int|None=None) -> list[float]:
    if not isinstance(value,list) or not value: raise ValueError(f"{label} must be a non-empty number array")
    out=[finite(x,f"{label}[{i}]") for i,x in enumerate(value)]
    if dimension is not None and len(out)!=dimension: raise ValueError(f"{label} must have dimension {dimension}")
    return out


def sub(a: list[float],b: list[float]) -> list[float]: return [x-y for x,y in zip(a,b)]
def norm(a: list[float]) -> float: return math.sqrt(sum(x*x for x in a))

def bezier(p0,p1,p2,p3,t):
    u=1-t
    return [u**3*p0[j]+3*u*u*t*p1[j]+3*u*t*t*p2[j]+t**3*p3[j] for j in range(len(p0))]


def metrics(points: list[list[float]],duration: float,obstacles: list[dict[str,Any]]) -> dict[str,float]:
    dt=duration/(len(points)-1)
    velocity=[[x/dt for x in sub(b,a)] for a,b in zip(points,points[1:])]
    acceleration=[[x/dt for x in sub(b,a)] for a,b in zip(velocity,velocity[1:])]
    jerk=[[x/dt for x in sub(b,a)] for a,b in zip(acceleration,acceleration[1:])]
    penalty=0.0
    for point in points:
        for obstacle in obstacles:
            d=norm(sub(point,obstacle["center"])); radius=obstacle["radius"]
            if d<radius: penalty+=(radius-d)**2
    return {
        "length":sum(norm(sub(b,a)) for a,b in zip(points,points[1:])),
        "max_speed_per_second":max((norm(v) for v in velocity),default=0.0),
        "max_acceleration_per_second2":max((norm(a) for a in acceleration),default=0.0),
        "max_jerk_per_second3":max((norm(j) for j in jerk),default=0.0),
        "obstacle_penalty":penalty,
    }


def normalise_obstacles(raw: Any,dimension: int) -> list[dict[str,Any]]:
    if raw is None: return []
    if not isinstance(raw,list): raise ValueError("obstacles must be an array")
    out=[]
    for i,item in enumerate(raw):
        if not isinstance(item,dict): raise ValueError(f"obstacles[{i}] must be an object")
        center=vec(item.get("center"),f"obstacles[{i}].center",dimension); radius=finite(item.get("radius"),f"obstacles[{i}].radius")
        if radius<=0: raise ValueError(f"obstacles[{i}].radius must be positive")
        out.append({"center":center,"radius":radius})
    return out

def solve(spec: dict[str,Any]) -> dict[str,Any]:
    p0=vec(spec.get("start"),"start"); dimension=len(p0); p3=vec(spec.get("end"),"end",dimension)
    duration=finite(spec.get("duration"),"duration")
    if duration<=0: raise ValueError("duration must be positive")
    samples=integer(spec.get("samples",61),"samples",4,5001); iterations=integer(spec.get("iterations",3000),"iterations",0,200000)
    radius=finite(spec.get("search_radius",1),"search_radius")
    if radius<0: raise ValueError("search_radius must be non-negative")
    seed=integer(spec.get("seed",7),"seed",-2147483648,2147483647); rng=random.Random(seed)
    obstacles=normalise_obstacles(spec.get("obstacles",[]),dimension)
    p1=[p0[j]+(p3[j]-p0[j])/3 for j in range(dimension)]; p2=[p0[j]+2*(p3[j]-p0[j])/3 for j in range(dimension)]
    raw_weights=spec.get("weights",{"length":1,"max_jerk_per_second3":5,"obstacle_penalty":100})
    if not isinstance(raw_weights,dict): raise ValueError("weights must be an object")
    allowed={"length","max_speed_per_second","max_acceleration_per_second2","max_jerk_per_second3","obstacle_penalty"}
    weights={}
    for key,value in raw_weights.items():
        if key not in allowed: raise ValueError(f"unsupported weight metric: {key}")
        weight=finite(value,f"weights.{key}")
        if weight<0: raise ValueError(f"weights.{key} must be non-negative")
        weights[key]=weight
    def evaluate(a,b):
        points=[bezier(p0,a,b,p3,i/(samples-1)) for i in range(samples)]
        values=metrics(points,duration,obstacles); score=sum(weights.get(key,0.0)*value for key,value in values.items())
        return score,values,points
    best_score,best_metrics,best_points=evaluate(p1,p2)
    for step in range(iterations):
        scale=radius*(1-step/max(1,iterations))
        a=[p1[j]+rng.gauss(0,scale) for j in range(dimension)]; b=[p2[j]+rng.gauss(0,scale) for j in range(dimension)]
        score,values,points=evaluate(a,b)
        if score<best_score: p1,p2,best_score,best_metrics,best_points=a,b,score,values,points
    return {"tool":TOOL,"status":"PASS","duration":duration,"seed":seed,"score":best_score,"control_points":[p0,p1,p2,p3],"metrics":best_metrics,
            "samples":[{"time":duration*i/(samples-1),"position":p} for i,p in enumerate(best_points)],
            "interpretation_boundary":"Speed, acceleration and jerk use the supplied duration and are therefore time-normalised. The scalar score is caller-authored and does not prove perceptual quality or physical plausibility."}

def load(path: str) -> dict[str,Any]:
    value=json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value,dict): raise ValueError("input root must be an object")
    return value


def emit(report: dict[str,Any],output: str|None,force: bool) -> None:
    payload=json.dumps(report,indent=2,ensure_ascii=False,sort_keys=True)+"\n"
    if output:
        target=Path(output).expanduser().resolve()
        if target.exists() and not force: raise ValueError(f"output exists; pass --force to replace it: {target}")
        target.parent.mkdir(parents=True,exist_ok=True); target.write_text(payload,encoding="utf-8")
    else: sys.stdout.write(payload)


def self_test() -> dict[str,Any]:
    low=solve({"start":[0,0],"end":[1,1],"duration":1,"iterations":0,"samples":21,"weights":{"length":1}})
    high=solve({"start":[0,0],"end":[1,1],"duration":1,"iterations":0,"samples":81,"weights":{"length":1}})
    checks={"count":len(low["samples"])==21,"time_units":low["metrics"]["max_speed_per_second"]>0,"sampling_stability":abs(low["metrics"]["max_speed_per_second"]-high["metrics"]["max_speed_per_second"])/high["metrics"]["max_speed_per_second"]<0.1}
    return {"tool":TOOL,"status":"PASS" if all(checks.values()) else "FAIL","checks":checks}


def main() -> int:
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("input",nargs="?"); ap.add_argument("--output"); ap.add_argument("--force",action="store_true"); ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    try:
        if a.self_test: report=self_test()
        elif a.input:
            spec=load(a.input); require_valid(spec,"trajectory-search.schema.json"); report=solve(spec)
        else: report=None
        if report is None: ap.error("input is required unless --self-test is used")
        emit(report,a.output,a.force); return 0 if report.get("status")=="PASS" else 1
    except (ValueError,OSError,TypeError,KeyError,json.JSONDecodeError) as exc:
        print(f"error: {exc}",file=sys.stderr); return 2


if __name__=="__main__": raise SystemExit(main())

#!/usr/bin/env python3
"""Evaluate scalar timed keyframes with one easing law per interval."""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

TOOL = "piecewise_track"
NAMED = {
    "linear": (0.0, 0.0, 1.0, 1.0),
    "ease": (0.25, 0.1, 0.25, 1.0),
    "ease-in": (0.42, 0.0, 1.0, 1.0),
    "ease-out": (0.0, 0.0, 0.58, 1.0),
    "ease-in-out": (0.42, 0.0, 0.58, 1.0),
}
BEZIER_RE = re.compile(r"cubic-bezier\(\s*([-+\d.eE]+)\s*,\s*([-+\d.eE]+)\s*,\s*([-+\d.eE]+)\s*,\s*([-+\d.eE]+)\s*\)")


def finite(value: Any, label: str) -> float:
    if isinstance(value,bool): raise ValueError(f"{label} must be numeric, not boolean")
    try: out = float(value)
    except (TypeError, ValueError) as exc: raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out): raise ValueError(f"{label} must be finite")
    return out

def axis(t: float, a: float, b: float) -> float:
    u = 1.0 - t
    return 3*u*u*t*a + 3*u*t*t*b + t*t*t


def axis_d(t: float, a: float, b: float) -> float:
    u = 1.0 - t
    return 3*u*u*a + 6*u*t*(b-a) + 3*t*t*(1-b)


def parse_easing(value: Any) -> tuple[float, float, float, float]:
    if isinstance(value, str):
        key = value.strip().lower()
        if key in NAMED: points = NAMED[key]
        else:
            match = BEZIER_RE.fullmatch(key)
            if not match: raise ValueError(f"unsupported easing: {value!r}")
            points = tuple(float(x) for x in match.groups())
    elif isinstance(value, list) and len(value) == 4:
        points = tuple(finite(x, "easing control") for x in value)
    else: raise ValueError("easing must be a named easing, cubic-bezier(...) or four-number array")
    x1,y1,x2,y2 = points
    if not all(math.isfinite(x) for x in points): raise ValueError("easing controls must be finite")
    if not (0 <= x1 <= 1 and 0 <= x2 <= 1): raise ValueError("cubic-bezier x controls must be in [0,1]")
    return x1,y1,x2,y2


def parameter_for_x(progress: float, points: tuple[float,float,float,float]) -> float:
    x1,_,x2,_ = points; target=max(0.0,min(1.0,progress)); t=target
    for _ in range(8):
        err=axis(t,x1,x2)-target; dx=axis_d(t,x1,x2)
        if abs(err)<1e-10: return t
        if abs(dx)<1e-8: break
        next_t=t-err/dx
        if not 0<=next_t<=1: break
        t=next_t
    lo,hi=0.0,1.0
    for _ in range(40):
        t=(lo+hi)/2
        if axis(t,x1,x2)<target: lo=t
        else: hi=t
    return (lo+hi)/2

def eased(progress: float, points: tuple[float,float,float,float]) -> float:
    t=parameter_for_x(progress,points)
    return axis(t,points[1],points[3])


def normalize_frames(spec: dict[str, Any]) -> list[dict[str, Any]]:
    raw=spec.get("keyframes")
    if not isinstance(raw,list) or len(raw)<2: raise ValueError("keyframes must contain at least two objects")
    frames=[]
    present=[]
    for i,row in enumerate(raw):
        if not isinstance(row,dict): raise ValueError(f"keyframes[{i}] must be an object")
        frames.append(dict(row)); present.append(row.get("time_ms") is not None)
    if any(present) and not all(present): raise ValueError("either every keyframe time_ms is authored or all are omitted")
    if not any(present):
        if spec.get("time_policy") != "even": raise ValueError("missing keyframe times require time_policy='even'")
        duration=finite(spec.get("duration_ms"),"duration_ms")
        if duration<=0: raise ValueError("duration_ms must be positive")
        for i,row in enumerate(frames): row["time_ms"]=duration*i/(len(frames)-1)
    fallback=spec.get("segment_easing")
    for i,row in enumerate(frames):
        row["time_ms"]=finite(row["time_ms"],f"keyframes[{i}].time_ms")
        row["value"]=finite(row.get("value"),f"keyframes[{i}].value")
        if i < len(frames)-1:
            if row.get("easing") is None and fallback is None: raise ValueError(f"keyframes[{i}] requires easing or segment_easing")
            row["easing"]=row.get("easing",fallback)
            row["controls"]=parse_easing(row["easing"])
    times=[row["time_ms"] for row in frames]
    if any(b<=a for a,b in zip(times,times[1:])): raise ValueError("keyframe time_ms values must increase strictly; duplicate boundaries are unsupported")
    return frames


def locate(frames: list[dict[str,Any]], time_ms: float) -> int:
    if time_ms < frames[0]["time_ms"] or time_ms > frames[-1]["time_ms"]: raise ValueError("query time is outside the keyed range")
    if time_ms == frames[-1]["time_ms"]: return len(frames)-2
    for i,(left,right) in enumerate(zip(frames,frames[1:])):
        if left["time_ms"] <= time_ms < right["time_ms"]: return i
    raise ValueError("could not locate query interval")

def value_at(frames: list[dict[str,Any]], time_ms: float) -> dict[str,Any]:
    i=locate(frames,time_ms); left,right=frames[i],frames[i+1]
    span=right["time_ms"]-left["time_ms"]
    local=(time_ms-left["time_ms"])/span
    ep=eased(local,left["controls"])
    value=left["value"]+(right["value"]-left["value"])*ep
    return {"time_ms":time_ms,"segment":i,"local_progress":local,"eased_progress":ep,"value":value}


def one_sided_velocity(left: dict[str,Any], right: dict[str,Any], side: str) -> float:
    span=right["time_ms"]-left["time_ms"]
    eps=min(1e-5,max(1e-8,1.0/(span*1000.0)))
    if side=="start": a,b=0.0,eps
    else: a,b=1.0-eps,1.0
    va=eased(a,left["controls"]); vb=eased(b,left["controls"])
    normalized=(vb-va)/(b-a)
    return normalized*(right["value"]-left["value"])/span


def analyze(spec: dict[str,Any]) -> dict[str,Any]:
    frames=normalize_frames(spec)
    raw_count=spec.get("sample_count",21)
    if isinstance(raw_count,bool): raise ValueError("sample_count must be an integer from 2 through 10001")
    count=int(raw_count)
    if float(raw_count)!=count or count<2 or count>10001: raise ValueError("sample_count must be an integer from 2 through 10001")
    start,end=frames[0]["time_ms"],frames[-1]["time_ms"]
    samples=[value_at(frames,start+(end-start)*i/(count-1)) for i in range(count)]
    boundaries=[]
    for i in range(1,len(frames)-1):
        incoming=one_sided_velocity(frames[i-1],frames[i],"end")
        outgoing=one_sided_velocity(frames[i],frames[i+1],"start")
        boundaries.append({"keyframe":i,"time_ms":frames[i]["time_ms"],"incoming_velocity_per_ms":incoming,"outgoing_velocity_per_ms":outgoing,"velocity_jump_per_ms":outgoing-incoming})
    queries=[]
    for value in spec.get("queries_ms",[]): queries.append(value_at(frames,finite(value,"query time")))
    clean=[{k:v for k,v in row.items() if k!="controls"} for row in frames]
    return {"tool":TOOL,"status":"PASS","keyframes":clean,"samples":samples,"queries":queries,"boundaries":boundaries,
            "interpretation_boundary":"This evaluates scalar piecewise timing with strict increasing key times. It does not define how a target host represents discontinuous duplicate-time keys or multidimensional path geometry."}

def load(path: str) -> dict[str,Any]:
    value=json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value,dict): raise ValueError("input root must be an object")
    return value


def emit(report: dict[str,Any], output: str|None, force: bool) -> None:
    payload=json.dumps(report,indent=2,ensure_ascii=False,sort_keys=True)+"\n"
    if output:
        target=Path(output).expanduser().resolve()
        if target.exists() and not force: raise ValueError(f"output exists; pass --force to replace it: {target}")
        target.parent.mkdir(parents=True,exist_ok=True); target.write_text(payload,encoding="utf-8")
    else: sys.stdout.write(payload)


def self_test() -> dict[str,Any]:
    report=analyze({"keyframes":[
        {"time_ms":0,"value":0,"easing":"ease-out"},
        {"time_ms":400,"value":1,"easing":"linear"},
        {"time_ms":700,"value":1,"easing":"ease-in"},
        {"time_ms":1000,"value":0}],"queries_ms":[400,850],"sample_count":9})
    checks={"segments":len(report["boundaries"])==2,"hold":report["queries"][0]["value"]==1.0,"return":0<report["queries"][1]["value"]<1,"boundary":len(report["boundaries"])==2}
    return {"tool":TOOL,"status":"PASS" if all(checks.values()) else "FAIL","checks":checks}


def main() -> int:
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("spec",nargs="?"); p.add_argument("--output"); p.add_argument("--force",action="store_true"); p.add_argument("--self-test",action="store_true"); a=p.parse_args()
    try:
        report=self_test() if a.self_test else analyze(load(a.spec)) if a.spec else None
        if report is None: p.error("spec is required unless --self-test is used")
        emit(report,a.output,a.force); return 0 if report.get("status")=="PASS" else 1
    except (ValueError,OSError,TypeError,KeyError,json.JSONDecodeError) as exc:
        print(f"error: {exc}",file=sys.stderr); return 2


if __name__=="__main__": raise SystemExit(main())

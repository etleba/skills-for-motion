#!/usr/bin/env python3
"""Analyse explicit timed trajectories and authored rhythm durations."""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

TOOL="kinematics_lab"


def finite(value: Any,label: str) -> float:
    if isinstance(value,bool): raise ValueError(f"{label} must be numeric, not boolean")
    try: out=float(value)
    except (TypeError,ValueError) as exc: raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out): raise ValueError(f"{label} must be finite")
    return out


def vec(value: Any,label: str,dimension: int|None=None) -> list[float]:
    if not isinstance(value,list) or not value: raise ValueError(f"{label} must be a non-empty array")
    out=[finite(x,f"{label}[{i}]") for i,x in enumerate(value)]
    if dimension is not None and len(out)!=dimension: raise ValueError(f"{label} dimension mismatch; expected {dimension}")
    return out


def sub(a,b):
    if len(a)!=len(b): raise ValueError("vector dimensions differ")
    return [x-y for x,y in zip(a,b)]

def norm(a): return math.sqrt(sum(x*x for x in a))
def dist(a,b): return norm(sub(a,b))

def trajectory(samples: Any) -> dict[str,Any]:
    if not isinstance(samples,list) or len(samples)<3: raise ValueError("samples must contain at least three objects")
    times=[]; points=[]; dimension=None
    for i,row in enumerate(samples):
        if not isinstance(row,dict): raise ValueError(f"samples[{i}] must be an object")
        times.append(finite(row.get("t"),f"samples[{i}].t"))
        point=vec(row.get("p"),f"samples[{i}].p",dimension)
        dimension=len(point) if dimension is None else dimension; points.append(point)
    if any(b<=a for a,b in zip(times,times[1:])): raise ValueError("timestamps must increase strictly")
    velocity=[]; speed=[]
    for i in range(1,len(points)):
        dt=times[i]-times[i-1]; value=[x/dt for x in sub(points[i],points[i-1])]; velocity.append(value); speed.append(norm(value))
    acceleration=[]; accel_mag=[]
    for i in range(1,len(velocity)):
        dt=(times[i+1]-times[i-1])/2; value=[x/dt for x in sub(velocity[i],velocity[i-1])]; acceleration.append(value); accel_mag.append(norm(value))
    jerk=[]
    for i in range(1,len(acceleration)):
        dt=(times[i+2]-times[i])/2; jerk.append(norm([x/dt for x in sub(acceleration[i],acceleration[i-1])]))
    curvature=[]
    if dimension and dimension>=2:
        for i in range(1,len(points)-1):
            a,b,c=points[i-1],points[i],points[i+1]; ab=dist(a,b); bc=dist(b,c); ac=dist(a,c)
            area2=abs((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])); curvature.append(0.0 if ab*bc*ac==0 else 2*area2/(ab*bc*ac))
    def stats(values): return {"samples":values,"mean":statistics.fmean(values),"peak":max(values)} if values else {}
    return {"tool":TOOL,"mode":"trajectory","status":"PASS","dimension":dimension,"duration":times[-1]-times[0],"distance":sum(dist(a,b) for a,b in zip(points,points[1:])),"speed_per_second":stats(speed),"acceleration_per_second2":stats(accel_mag),"jerk_per_second3":stats(jerk),"curvature":stats(curvature),"interpretation_boundary":"Finite differences describe the supplied timed samples; they do not reconstruct an unsampled path or establish perceptual quality."}


def rhythm(durations: Any) -> dict[str,Any]:
    if not isinstance(durations,list) or not durations: raise ValueError("durations must be a non-empty array")
    values=[finite(x,f"durations[{i}]") for i,x in enumerate(durations)]
    if any(x<=0 for x in values): raise ValueError("durations must be positive")
    mean=statistics.fmean(values)
    return {"tool":TOOL,"mode":"rhythm","status":"PASS","count":len(values),"total":sum(values),"mean":mean,"median":statistics.median(values),"coefficient_of_variation":statistics.pstdev(values)/mean if len(values)>1 else 0.0,"ratios_to_mean":[x/mean for x in values],"interpretation_boundary":"These statistics describe authored interval variation. They do not decide whether the rhythm is expressive, readable or appropriate."}


def load(path: str|None) -> dict[str,Any]:
    value=json.loads(Path(path).read_text(encoding="utf-8")) if path else json.load(sys.stdin)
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
    path=trajectory([{"t":0,"p":[0,0]},{"t":.5,"p":[.25,0]},{"t":1,"p":[1,0]},{"t":1.5,"p":[1.5,.5]}])
    pulse=rhythm([.2,.4,.2,.6])
    checks={"trajectory":path["distance"]>1 and path["speed_per_second"]["peak"]>0,"rhythm":pulse["count"]==4 and pulse["coefficient_of_variation"]>0,"boundary":"do not reconstruct" in path["interpretation_boundary"]}
    return {"tool":TOOL,"status":"PASS" if all(checks.values()) else "FAIL","checks":checks}


def main() -> int:
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input",help="JSON file; stdin when omitted")
    ap.add_argument("--mode",choices=("trajectory","rhythm"),default="trajectory")
    ap.add_argument("--output"); ap.add_argument("--force",action="store_true")
    ap.add_argument("--self-test",action="store_true")
    a=ap.parse_args()
    try:
        if a.self_test: report=self_test()
        else:
            data=load(a.input); report=trajectory(data.get("samples")) if a.mode=="trajectory" else rhythm(data.get("durations"))
        emit(report,a.output,a.force); return 0 if report.get("status")=="PASS" else 1
    except (ValueError,OSError,TypeError,KeyError,json.JSONDecodeError) as exc:
        print(f"error: {exc}",file=sys.stderr); return 2


if __name__=="__main__": raise SystemExit(main())

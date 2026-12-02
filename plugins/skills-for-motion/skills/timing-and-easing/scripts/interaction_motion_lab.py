#!/usr/bin/env python3
"""Project discrete inertial decay and inspect bounded or power-law drag resistance."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

TOOL="interaction_motion_lab"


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


def load(path: str) -> dict[str,Any]:
    value=json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value,dict): raise ValueError("input root must be an object")
    return value

def inertia(spec: dict[str,Any]) -> dict[str,Any]:
    position=finite(spec.get("position"),"position")
    velocity=finite(spec.get("velocity_per_second"),"velocity_per_second")
    decay=finite(spec.get("decay_per_step"),"decay_per_step")
    if not 0<decay<1: raise ValueError("decay_per_step must be between 0 and 1")
    step_ms=positive(spec.get("step_ms"),"step_ms"); step_s=step_ms/1000.0
    tolerance=positive(spec.get("velocity_tolerance_per_second",1.0),"velocity_tolerance_per_second")
    raw_steps=spec.get("max_steps",100000)
    if isinstance(raw_steps,bool): raise ValueError("max_steps must be an integer from 1 through 1000000")
    max_steps=int(raw_steps)
    if float(raw_steps)!=max_steps or max_steps<1 or max_steps>1000000: raise ValueError("max_steps must be an integer from 1 through 1000000")
    projected=position + velocity*step_s*decay/(1-decay)
    samples=[{"step":0,"time_ms":0.0,"position":position,"velocity_per_second":velocity}]
    x=position; v=velocity
    for i in range(1,max_steps+1):
        v*=decay; x+=v*step_s
        if i<=5000 or i==max_steps: samples.append({"step":i,"time_ms":i*step_ms,"position":x,"velocity_per_second":v})
        if abs(v)<=tolerance: break
    else: i=max_steps
    snap=None
    points=spec.get("snap_points")
    if points is not None:
        if not isinstance(points,list) or not points: raise ValueError("snap_points must be a non-empty array")
        values=[finite(p,f"snap_points[{j}]") for j,p in enumerate(points)]
        snap=min(values,key=lambda p:(abs(p-projected),p))
    bounds=spec.get("bounds")
    if bounds is not None:
        if not isinstance(bounds,list) or len(bounds)!=2: raise ValueError("bounds must be [min,max]")
        lo,hi=finite(bounds[0],"bounds[0]"),finite(bounds[1],"bounds[1]")
        if lo>hi: raise ValueError("bounds must be ordered")
        projected=max(lo,min(hi,projected)); snap=max(lo,min(hi,snap)) if snap is not None else None
    return {"tool":TOOL,"mode":"inertia","status":"PASS","projected_rest":projected,"snap_target":snap,"snap_correction":None if snap is None else snap-projected,"steps":i,"samples":samples,
            "model":"discrete geometric velocity decay; decay is applied before each position step",
            "interpretation_boundary":"Velocity is supplied per second and converted using step_ms. The decay constant is convention-specific, not a universal friction law or native-platform guarantee."}

def resistance(spec: dict[str,Any]) -> dict[str,Any]:
    raw=finite(spec.get("excess"),"excess"); magnitude=abs(raw); sign=-1.0 if raw<0 else 1.0
    model=str(spec.get("model"))
    if model=="rational":
        dimension=positive(spec.get("dimension"),"dimension")
        constant=positive(spec.get("constant"),"constant")
        limit=dimension*constant
        offset=0.0 if magnitude==0 else magnitude*limit/(magnitude+limit)
        params={"dimension":dimension,"constant":constant,"asymptotic_limit":limit}
    elif model=="power":
        exponent=finite(spec.get("exponent"),"exponent")
        if not 0<exponent<1: raise ValueError("power exponent must be between 0 and 1")
        scale=positive(spec.get("reference_scale"),"reference_scale")
        offset=0.0 if magnitude==0 else scale*((magnitude/scale)**exponent)
        params={"exponent":exponent,"reference_scale":scale}
    else: raise ValueError("model must be rational or power")
    signed=sign*offset
    gain=None if magnitude==0 else offset/magnitude
    return {"tool":TOOL,"mode":"resistance","status":"PASS","model":model,"raw_excess":raw,"displayed_offset":signed,"gain":gain,"parameters":params,
            "interpretation_boundary":"These are displacement mappings. They do not establish physical energy absorption, native-platform equivalence, or the correct release controller. Inspect the join to normal tracking and the release handoff."}


def emit(report: dict[str,Any],output: str|None,force: bool) -> None:
    payload=json.dumps(report,indent=2,ensure_ascii=False,sort_keys=True)+"\n"
    if output:
        target=Path(output).expanduser().resolve()
        if target.exists() and not force: raise ValueError(f"output exists; pass --force to replace it: {target}")
        target.parent.mkdir(parents=True,exist_ok=True); target.write_text(payload,encoding="utf-8")
    else: sys.stdout.write(payload)

def self_test() -> dict[str,Any]:
    i=inertia({"position":0,"velocity_per_second":1500,"decay_per_step":0.998,"step_ms":1,"velocity_tolerance_per_second":1})
    r=resistance({"model":"rational","excess":300,"dimension":800,"constant":0.55})
    p=resistance({"model":"power","excess":300,"reference_scale":100,"exponent":0.7})
    checks={"source_projection":math.isclose(i["projected_rest"],748.5,rel_tol=1e-12),"rational_bounded":0<r["displayed_offset"]<440,"power_positive":0<p["displayed_offset"]<300}
    return {"tool":TOOL,"status":"PASS" if all(checks.values()) else "FAIL","checks":checks}


def main() -> int:
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("mode",nargs="?",choices=("inertia","resistance")); ap.add_argument("spec",nargs="?"); ap.add_argument("--output"); ap.add_argument("--force",action="store_true"); ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    try:
        report=self_test() if a.self_test else None
        if report is None:
            if not a.mode or not a.spec: ap.error("mode and spec are required unless --self-test is used")
            data=load(a.spec); report=inertia(data) if a.mode=="inertia" else resistance(data)
        emit(report,a.output,a.force); return 0 if report.get("status")=="PASS" else 1
    except (ValueError,OSError,TypeError,KeyError,json.JSONDecodeError) as exc:
        print(f"error: {exc}",file=sys.stderr); return 2


if __name__=="__main__": raise SystemExit(main())

#!/usr/bin/env python3
"""Export directional squash/stretch transform samples with explicit conservation policy."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

TOOL="deformation_sequence"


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


def vector(value: Any,dim: int,label: str) -> list[float]:
    if not isinstance(value,list) or len(value)!=dim: raise ValueError(f"{label} must contain {dim} numbers")
    return [finite(x,f"{label}[{i}]") for i,x in enumerate(value)]


def normalize(v: list[float]) -> list[float]:
    length=math.sqrt(sum(x*x for x in v))
    if length<=1e-12: raise ValueError("direction must be non-zero")
    return [x/length for x in v]

def build(spec: dict[str,Any]) -> dict[str,Any]:
    raw_dim=spec.get("dimension",2)
    if isinstance(raw_dim,bool): raise ValueError("dimension must be the integer 2 or 3")
    dim=int(raw_dim)
    if float(raw_dim)!=dim or dim not in (2,3): raise ValueError("dimension must be the integer 2 or 3")
    direction=normalize(vector(spec.get("direction"),dim,"direction"))
    anchor=vector(spec.get("anchor"),dim,"anchor")
    policy=str(spec.get("conservation","none"))
    if policy not in {"none","area-2d","volume-3d"}: raise ValueError("conservation must be none, area-2d or volume-3d")
    if policy=="area-2d" and dim!=2: raise ValueError("area-2d requires dimension=2")
    if policy=="volume-3d" and dim!=3: raise ValueError("volume-3d requires dimension=3")
    raw=spec.get("samples")
    if not isinstance(raw,list) or not raw: raise ValueError("samples must be a non-empty array")
    rows=[]; last_time=None
    for i,item in enumerate(raw):
        if not isinstance(item,dict): raise ValueError(f"samples[{i}] must be an object")
        time=finite(item.get("time_ms"),f"samples[{i}].time_ms")
        if last_time is not None and time<=last_time: raise ValueError("sample times must increase strictly")
        last_time=time
        longitudinal=positive(item.get("longitudinal_scale"),f"samples[{i}].longitudinal_scale")
        influence=finite(item.get("influence",1.0),f"samples[{i}].influence")
        if not 0<=influence<=1: raise ValueError(f"samples[{i}].influence must be in [0,1]")
        if policy=="area-2d":
            scales=[longitudinal,1.0/longitudinal]
        elif policy=="volume-3d":
            secondary=positive(item.get("secondary_scale"),f"samples[{i}].secondary_scale")
            scales=[longitudinal,secondary,1.0/(longitudinal*secondary)]
        else:
            authored=item.get("scales")
            scales=vector(authored,dim,f"samples[{i}].scales") if authored is not None else [longitudinal]+[1.0]*(dim-1)
            if any(x<=0 for x in scales): raise ValueError(f"samples[{i}].scales must be positive")
        product=math.prod(scales)
        rows.append({"time_ms":time,"scales":scales,"scale_product":product,"influence":influence})
    return {"tool":TOOL,"status":"PASS","dimension":dim,"direction":direction,"anchor":anchor,"conservation":policy,"samples":rows,
            "interpretation_boundary":"The output is a local transform sequence aligned to the authored direction/anchor. It does not deform artwork, solve contacts, or prove physical material behaviour."}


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
    a=build({"dimension":2,"direction":[1,0],"anchor":[0,0],"conservation":"area-2d","samples":[{"time_ms":0,"longitudinal_scale":0.5},{"time_ms":100,"longitudinal_scale":1}]})
    v=build({"dimension":3,"direction":[0,1,0],"anchor":[0,0,0],"conservation":"volume-3d","samples":[{"time_ms":0,"longitudinal_scale":2,"secondary_scale":0.5}]})
    checks={"area":math.isclose(a["samples"][0]["scale_product"],1.0),"volume":math.isclose(v["samples"][0]["scale_product"],1.0),"direction":a["direction"]==[1.0,0.0]}
    return {"tool":TOOL,"status":"PASS" if all(checks.values()) else "FAIL","checks":checks}

def main() -> int:
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("spec",nargs="?"); p.add_argument("--output"); p.add_argument("--force",action="store_true"); p.add_argument("--self-test",action="store_true"); a=p.parse_args()
    try:
        report=self_test() if a.self_test else build(load(a.spec)) if a.spec else None
        if report is None: p.error("spec is required unless --self-test is used")
        emit(report,a.output,a.force); return 0 if report.get("status")=="PASS" else 1
    except (ValueError,OSError,TypeError,KeyError,json.JSONDecodeError) as exc:
        print(f"error: {exc}",file=sys.stderr); return 2


if __name__=="__main__": raise SystemExit(main())

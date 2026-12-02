#!/usr/bin/env python3
"""Compute a CFL-style travel-per-cell ratio and substep budget for a declared target."""
from __future__ import annotations
import argparse, json, math
from pathlib import Path


def finite(value, label):
    try: number=float(value)
    except (TypeError,ValueError) as exc: raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(number): raise ValueError(f"{label} must be finite")
    return number


def calculate(spec):
    cell=finite(spec.get("cell_size"),"cell_size"); dt=finite(spec.get("dt"),"dt")
    velocity=finite(spec.get("max_velocity"),"max_velocity"); target=finite(spec.get("target_cfl",1),"target_cfl")
    if cell<=0 or dt<=0 or velocity<0 or target<=0: raise ValueError("cell_size/dt/target_cfl must be positive; velocity non-negative")
    cfl=velocity*dt/cell; ratio=cfl/target
    substeps=max(1,math.ceil(ratio-1e-12*max(1.0,abs(ratio))))
    return {"cfl":cfl,"target_cfl":target,"minimum_substeps_for_target":substeps,
            "substep_dt":dt/substeps,"travel_per_substep_cells":cfl/substeps,
            "interpretation_boundary":"A CFL target is method- and accuracy-dependent. Semi-Lagrangian advection may remain numerically bounded above this value while becoming too dissipative; this is not universal stability proof."}


def self_test():
    result=calculate({"cell_size":.1,"dt":.1,"max_velocity":3,"target_cfl":1})
    assert result["minimum_substeps_for_target"]==3
    return {"status":"PASS"}


def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("json",nargs="?"); parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args(); result=self_test() if args.self_test else calculate(json.loads(Path(args.json).read_text(encoding="utf-8"))) if args.json else parser.error("json required unless --self-test")
    print(json.dumps(result,indent=2,sort_keys=True))


if __name__=="__main__": main()

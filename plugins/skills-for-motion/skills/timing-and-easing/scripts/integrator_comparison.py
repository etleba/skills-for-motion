#!/usr/bin/env python3
"""Compare simple oscillator integrators and timestep convergence transparently."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

TOOL="integrator_comparison"
METHODS={"explicit_euler","semi_implicit_euler","velocity_verlet","rk4"}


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


def deriv(x: float,v: float,k: float,m: float,c: float) -> tuple[float,float]:
    return v,(-k*x-c*v)/m

def step(method: str,x: float,v: float,dt: float,k: float,m: float,c: float) -> tuple[float,float]:
    if method=="explicit_euler":
        _,a=deriv(x,v,k,m,c); return x+dt*v,v+dt*a
    if method=="semi_implicit_euler":
        _,a=deriv(x,v,k,m,c); v2=v+dt*a; return x+dt*v2,v2
    if method=="velocity_verlet":
        if c!=0: raise ValueError("basic velocity_verlet probe requires damping=0; velocity-dependent forces need an adapted scheme")
        a=-k*x/m; x2=x+dt*v+0.5*dt*dt*a; a2=-k*x2/m; return x2,v+0.5*dt*(a+a2)
    if method=="rk4":
        k1x,k1v=deriv(x,v,k,m,c)
        k2x,k2v=deriv(x+0.5*dt*k1x,v+0.5*dt*k1v,k,m,c)
        k3x,k3v=deriv(x+0.5*dt*k2x,v+0.5*dt*k2v,k,m,c)
        k4x,k4v=deriv(x+dt*k3x,v+dt*k3v,k,m,c)
        return x+dt*(k1x+2*k2x+2*k3x+k4x)/6, v+dt*(k1v+2*k2v+2*k3v+k4v)/6
    raise ValueError(f"unknown method: {method}")


def simulate(method: str,dt: float,duration: float,k: float,m: float,c: float,x0: float,v0: float) -> dict[str,Any]:
    steps=round(duration/dt)
    if steps<1 or not math.isclose(steps*dt,duration,rel_tol=0,abs_tol=1e-9): raise ValueError("duration must be an integer multiple of dt for this probe")
    x,v=x0,v0; e0=0.5*m*v*v+0.5*k*x*x; samples=[{"time":0.0,"x":x,"v":v,"energy":e0}]
    for i in range(steps):
        x,v=step(method,x,v,dt,k,m,c); e=0.5*m*v*v+0.5*k*x*x
        samples.append({"time":(i+1)*dt,"x":x,"v":v,"energy":e})
    errors=[abs(row["energy"]-e0)/max(abs(e0),1e-12) for row in samples]
    return {"method":method,"dt":dt,"steps":steps,"final_x":x,"final_v":v,"energy_initial":e0,"energy_final":samples[-1]["energy"],"max_relative_energy_change":max(errors),"samples":samples}

def run(spec: dict[str,Any]) -> dict[str,Any]:
    dt=positive(spec.get("dt"),"dt"); duration=positive(spec.get("duration"),"duration"); k=positive(spec.get("stiffness",1),"stiffness"); m=positive(spec.get("mass",1),"mass"); c=finite(spec.get("damping",0),"damping")
    if c<0: raise ValueError("damping must be non-negative")
    x0=finite(spec.get("x0",1),"x0"); v0=finite(spec.get("v0",0),"v0")
    methods=spec.get("methods",sorted(METHODS))
    if not isinstance(methods,list) or not methods: raise ValueError("methods must be a non-empty array")
    if any(str(x) not in METHODS for x in methods): raise ValueError("methods contain an unsupported integrator")
    results=[simulate(str(method),dt,duration,k,m,c,x0,v0) for method in methods]
    convergence=[]
    if spec.get("compare_half_dt",True):
        for row in results:
            fine=simulate(row["method"],dt/2,duration,k,m,c,x0,v0)
            convergence.append({"method":row["method"],"coarse_dt":dt,"fine_dt":dt/2,"final_position_difference":abs(row["final_x"]-fine["final_x"]),"final_velocity_difference":abs(row["final_v"]-fine["final_v"])})
    return {"tool":TOOL,"status":"PASS","model":{"mass":m,"stiffness":k,"damping":c,"x0":x0,"v0":v0},"results":results,"convergence":convergence,
            "interpretation_boundary":"This is a one-dimensional linear oscillator probe. Energy change is a conservation diagnostic only when damping is zero. Production solvers, contacts, constraints and velocity-dependent Verlet variants require their own implementation tests."}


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
    report=run({"dt":0.01,"duration":2.0,"methods":["explicit_euler","semi_implicit_euler","velocity_verlet","rk4"],"compare_half_dt":True})
    by={row["method"]:row for row in report["results"]}
    conv={row["method"]:row for row in report["convergence"]}
    checks={
        "methods":set(by)==METHODS,
        "verlet_energy":by["velocity_verlet"]["max_relative_energy_change"]<0.001,
        "rk4_converges":conv["rk4"]["final_position_difference"]<conv["explicit_euler"]["final_position_difference"],
        "boundary":"require their own implementation tests" in report["interpretation_boundary"],
    }
    return {"tool":TOOL,"status":"PASS" if all(checks.values()) else "FAIL","checks":checks}


def main() -> int:
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("spec",nargs="?"); ap.add_argument("--output"); ap.add_argument("--force",action="store_true"); ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    try:
        report=self_test() if a.self_test else run(load(a.spec)) if a.spec else None
        if report is None: ap.error("spec is required unless --self-test is used")
        emit(report,a.output,a.force); return 0 if report.get("status")=="PASS" else 1
    except (ValueError,OSError,TypeError,KeyError,json.JSONDecodeError) as exc:
        print(f"error: {exc}",file=sys.stderr); return 2


if __name__=="__main__": raise SystemExit(main())

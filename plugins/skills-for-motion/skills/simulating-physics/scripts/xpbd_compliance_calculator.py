#!/usr/bin/env python3
"""Compute XPBD time-scaled compliance and, when supplied, one multiplier correction."""
from __future__ import annotations
import argparse, json, math
from pathlib import Path


def finite(value,label):
    try: number=float(value)
    except (TypeError,ValueError) as exc: raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(number): raise ValueError(f"{label} must be finite")
    return number


def calculate(spec):
    compliance=finite(spec.get("compliance"),"compliance"); dt=finite(spec.get("dt"),"dt")
    if compliance<0 or dt<=0: raise ValueError("compliance must be non-negative and dt positive")
    alpha_tilde=compliance/(dt*dt)
    result={"compliance":compliance,"dt":dt,"alpha_tilde":alpha_tilde,
            "interpretation_boundary":"alpha_tilde is one XPBD term, not a complete material stiffness or per-iteration rescaling rule. Constraint gradients, inverse masses, multiplier state and solver coupling still determine the correction."}
    optional=["constraint_value","weighted_gradient_norm_sq","accumulated_lambda"]
    if any(name in spec for name in optional):
        if not all(name in spec for name in optional): raise ValueError("constraint_value, weighted_gradient_norm_sq and accumulated_lambda must be supplied together")
        value=finite(spec["constraint_value"],"constraint_value"); weight=finite(spec["weighted_gradient_norm_sq"],"weighted_gradient_norm_sq"); lam=finite(spec["accumulated_lambda"],"accumulated_lambda")
        if weight<0 or weight+alpha_tilde<=0: raise ValueError("weighted_gradient_norm_sq must be non-negative and denominator positive")
        delta=(-value-alpha_tilde*lam)/(weight+alpha_tilde)
        result.update({"constraint_value":value,"weighted_gradient_norm_sq":weight,"accumulated_lambda":lam,"delta_lambda":delta,"updated_lambda":lam+delta})
    return result


def self_test():
    a=calculate({"compliance":1e-4,"dt":1/60}); b=calculate({"compliance":1e-4,"dt":1/120})
    assert abs(b["alpha_tilde"]/a["alpha_tilde"]-4)<1e-9
    c=calculate({"compliance":0,"dt":1/60,"constraint_value":1,"weighted_gradient_norm_sq":2,"accumulated_lambda":0})
    assert c["delta_lambda"]==-0.5; return {"status":"PASS"}


def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("json",nargs="?"); parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args(); result=self_test() if args.self_test else calculate(json.loads(Path(args.json).read_text(encoding="utf-8"))) if args.json else parser.error("json required unless --self-test")
    print(json.dumps(result,indent=2,sort_keys=True))


if __name__=="__main__": main()

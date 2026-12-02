#!/usr/bin/env python3
"""Interpolate and lint variable-font axis animation specs.

This is a deterministic, non-interactive helper for animating-text work.
It computes inspectable mechanics only. It MUST NOT be interpreted as an
aesthetic score, a claim that motion is good, or proof that a perceptual review was
performed. Thresholds are caller-authored unless the report explicitly labels a
formula as intrinsic.

Input is JSON unless the tool description says it inspects a file path named inside
that JSON. Standard output is one JSON document. Use --output to persist the same
document. Exit 0 means the computation completed without FAIL findings; exit 1 means
the authored contract produced at least one FAIL; exit 2 means the input or execution
was invalid.
"""
from __future__ import annotations
import argparse, json, math, os, re, struct, sys, hashlib, itertools, statistics
from pathlib import Path
from typing import Any, Iterable

TOOL = 'variable_axis_sequence'
PURPOSE = 'Interpolate and lint variable-font axis animation specs.'

def load_json(path: str) -> dict[str, Any]:
    p = Path(path)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ValueError(f"input does not exist: {p}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ValueError("input root must be a JSON object")
    return data

def number(value: Any, label: str) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out

def numbers(values: Any, label: str) -> list[float]:
    if not isinstance(values, list):
        raise ValueError(f"{label} must be an array")
    return [number(v, f"{label}[{i}]") for i, v in enumerate(values)]

def finding(level: str, code: str, message: str, **context: Any) -> dict[str, Any]:
    item = {"level": level, "code": code, "message": message}
    if context:
        item["context"] = context
    return item

def result_status(findings: list[dict[str, Any]]) -> str:
    levels = {f.get("level") for f in findings}
    return "FAIL" if "FAIL" in levels else ("WARN" if "WARN" in levels else "PASS")

def emit(obj: dict[str, Any], output: str | None, force: bool = False) -> None:
    payload = json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if output:
        p = Path(output).expanduser().resolve()
        if p.exists() and not force:
            raise ValueError(f"output exists; pass --force to replace it: {p}")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(payload, encoding="utf-8")
    else:
        sys.stdout.write(payload)


def vector_distance(a: Iterable[float], b: Iterable[float]) -> float:
    aa=list(a); bb=list(b)
    if len(aa)!=len(bb):
        raise ValueError("vector dimensions differ")
    return math.sqrt(sum((x-y)**2 for x,y in zip(aa,bb)))


SELF_TEST={"frames":5,"axes":{"wght":{"start":300,"end":700,"min":100,"max":900},"wdth":{"start":100,"end":85,"min":75,"max":125}}}
def analyze(spec):
    frames=int(spec.get("frames",0));axes=spec.get("axes",{})
    if frames<2: raise ValueError("frames must be >= 2")
    if not isinstance(axes,dict) or not axes: raise ValueError("axes must be a non-empty object")
    rows=[];findings=[]
    for i in range(frames):
        t=i/(frames-1);row={"frame":i,"t":t,"axes":{}}
        for tag,a in axes.items():
            start=number(a.get("start"),f"{tag}.start");end=number(a.get("end"),f"{tag}.end");lo=number(a.get("min",-math.inf),f"{tag}.min");hi=number(a.get("max",math.inf),f"{tag}.max")
            val=start+(end-start)*t;row["axes"][tag]=val
            if val<lo or val>hi: findings.append(finding("FAIL","axis-range",f"{tag} leaves declared range",frame=i,value=val))
        rows.append(row)
    return {"tool":TOOL,"status":result_status(findings),"sequence":rows,"findings":findings,
            "interpretation_boundary":"Axis interpolation is numeric. Font-specific shape quality, hinting and legibility require rendering and review."}

CONTRACT_NOTES = """
Purpose
-------
Interpolate and lint variable-font axis animation specs.

Operating contract
------------------
- Input is explicit; the script never prompts for missing values.
- Use --self-test to exercise the algorithm on an embedded, deterministic fixture.
- Use --output only when a persisted JSON result is useful to the surrounding workflow.
- PASS/WARN/FAIL refer to the encoded mechanical contract, not taste, beauty, emotional
  fit, accessibility success, or perceptual quality unless such a claim was measured
  separately under representative conditions.
- Caller-supplied thresholds are echoed in the result whenever practical. A warning
  does not automatically mean the design is wrong; it means the authored threshold
  was crossed and the responsible workflow should interpret the consequence.
- The tool does not install dependencies, open applications, contact networks, modify
  source media, or overwrite arbitrary inputs. It uses Python's standard library.
- For production work, persist the exact input spec and result beside the candidate
  being reviewed so a later reviewer can reproduce the computation.

Verification
------------
Run this file with --help to see its options and with --self-test to check that it runs. A successful
self-test proves only that the bundled deterministic example executed. It is not a
substitute for using the tool on the user's real motion specification.

Interpretation boundary
-----------------------
Motion design combines measurable temporal/structural facts with perceptual and
creative judgement. This helper intentionally owns the former and leaves the latter
to the Skill's references and a review of representative playback.
"""

def main() -> int:
    parser=argparse.ArgumentParser(
        description=PURPOSE,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=CONTRACT_NOTES,
    )
    parser.add_argument("spec", nargs="?", help="Path to the JSON input specification.")
    parser.add_argument("--output", help="Optional path for the JSON result.")
    parser.add_argument("--force", action="store_true", help="replace an existing output path")
    parser.add_argument("--self-test", action="store_true", help="Run the embedded deterministic fixture.")
    args=parser.parse_args()
    try:
        spec=SELF_TEST if args.self_test else load_json(args.spec) if args.spec else None
        if spec is None:
            parser.error("spec is required unless --self-test is used")
        report=analyze(spec)
        emit(report, args.output, args.force)
        return 1 if report.get("status")=="FAIL" else 0
    except (ValueError,OSError,KeyError,TypeError) as exc:
        print(f"error: {exc}",file=sys.stderr)
        return 2

if __name__=="__main__":
    raise SystemExit(main())

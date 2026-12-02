#!/usr/bin/env python3
"""Check animated text boxes against frame and safe-region bounds.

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

TOOL = 'type_box_audit'
PURPOSE = 'Check animated text boxes against frame and safe-region bounds.'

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


SELF_TEST={"frame":{"width":1920,"height":1080},"safe":{"left":96,"top":54,"right":1824,"bottom":1026},"boxes":[{"id":"title","x":200,"y":100,"width":500,"height":120}]}
def analyze(spec):
    frame=spec.get("frame") or {}; fw=number(frame.get("width"),"frame.width");fh=number(frame.get("height"),"frame.height")
    if fw <= 0 or fh <= 0: raise ValueError("frame dimensions must be positive")
    safe=spec.get("safe") or {"left":0,"top":0,"right":fw,"bottom":fh}
    sl=number(safe.get("left",0),"safe.left");st=number(safe.get("top",0),"safe.top");sr=number(safe.get("right",fw),"safe.right");sb=number(safe.get("bottom",fh),"safe.bottom")
    if not (0 <= sl < sr <= fw and 0 <= st < sb <= fh): raise ValueError("safe region must be an ordered rectangle inside the frame")
    boxes=spec.get("boxes",[]);findings=[];rows=[]
    if not isinstance(boxes,list): raise ValueError("boxes must be an array")
    for i,b in enumerate(boxes):
        x=number(b.get("x"),f"boxes[{i}].x");y=number(b.get("y"),f"boxes[{i}].y");w=number(b.get("width"),f"boxes[{i}].width");h=number(b.get("height"),f"boxes[{i}].height")
        if w <= 0 or h <= 0: raise ValueError(f"boxes[{i}] width and height must be positive")
        inside_frame=x>=0 and y>=0 and x+w<=fw and y+h<=fh
        inside_safe=x>=sl and y>=st and x+w<=sr and y+h<=sb
        rows.append({"id":str(b.get("id",i)),"inside_frame":inside_frame,"inside_safe":inside_safe,"bounds":[x,y,x+w,y+h]})
        if not inside_frame: findings.append(finding("FAIL","outside-frame",f"box {b.get('id',i)} exceeds frame"))
        elif not inside_safe: findings.append(finding("WARN","outside-safe",f"box {b.get('id',i)} exceeds safe region"))
    return {"tool":TOOL,"status":result_status(findings),"frame":[fw,fh],"safe":[sl,st,sr,sb],"boxes":rows,"findings":findings,
            "interpretation_boundary":"Geometric containment is deterministic; optical balance and legibility require visual review."}

CONTRACT_NOTES = """
Purpose
-------
Check animated text boxes against frame and safe-region bounds.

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

#!/usr/bin/env python3
"""Analyse event gaps, overlaps, concurrency and stagger.

This is a deterministic, non-interactive helper for timing-and-easing work.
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

TOOL = 'choreography_timeline'
PURPOSE = 'Analyse event gaps, overlaps, concurrency and stagger.'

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
    if isinstance(value, bool):
        raise ValueError(f"{label} must be numeric, not boolean")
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

def emit(result: dict[str, Any], output: str | None) -> None:
    payload = json.dumps(result, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if output:
        p = Path(output)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(payload, encoding="utf-8")
    else:
        sys.stdout.write(payload)

def vector_distance(a: Iterable[float], b: Iterable[float]) -> float:
    aa=list(a); bb=list(b)
    if len(aa)!=len(bb):
        raise ValueError("vector dimensions differ")
    return math.sqrt(sum((x-y)**2 for x,y in zip(aa,bb)))


SELF_TEST = {"events":[{"id":"a","start":0,"end":0.4},{"id":"b","start":0.3,"end":0.8},{"id":"c","start":1.0,"end":1.4}],"max_concurrency":3}

def analyze(spec: dict[str, Any]) -> dict[str, Any]:
    raw = spec.get("events")
    if not isinstance(raw, list) or not raw:
        raise ValueError("events must be a non-empty array")
    findings=[]; items=[]; ids=set()
    for i,item in enumerate(raw):
        if not isinstance(item,dict):
            raise ValueError(f"events[{i}] must be an object")
        ident=str(item.get("id",i))
        if ident in ids: raise ValueError(f"duplicate event id: {ident}")
        ids.add(ident)
        start=number(item.get("start"),f"events[{i}].start")
        end=number(item.get("end"),f"events[{i}].end")
        if end <= start: raise ValueError(f"events[{i}] must end after it starts")
        items.append({"id":ident,"start":start,"end":end,"duration":end-start,
                       "purpose":str(item.get("purpose","")),"group":str(item.get("group",""))})
    items.sort(key=lambda x:(x["start"],x["end"],x["id"]))
    points=sorted({x["start"] for x in items} | {x["end"] for x in items})
    spans=[]; peak=0
    for a,b in zip(points,points[1:]):
        mid=(a+b)/2
        active=[x["id"] for x in items if x["start"] <= mid < x["end"]]
        peak=max(peak,len(active))
        if active: spans.append({"start":a,"end":b,"active":active,"count":len(active)})
    gaps=[]
    for a,b in zip(points,points[1:]):
        mid=(a+b)/2
        if not any(x["start"]<=mid<x["end"] for x in items):
            gaps.append({"start":a,"end":b,"duration":b-a})
    overlaps=[]
    for index,left in enumerate(items):
        for right in items[index+1:]:
            start=max(left["start"],right["start"]); end=min(left["end"],right["end"])
            if end>start: overlaps.append({"a":left["id"],"b":right["id"],"start":start,"end":end,"duration":end-start})
    stagger=[{"from":a["id"],"to":b["id"],"start_offset":b["start"]-a["start"]} for a,b in zip(items,items[1:])]
    limit=spec.get("max_concurrency")
    if limit is not None:
        numeric=number(limit,"max_concurrency")
        if isinstance(limit,bool) or numeric<1 or not numeric.is_integer(): raise ValueError("max_concurrency must be an integer >= 1")
        limit=int(numeric)
        if peak > limit:
            findings.append(finding("WARN","concurrency-budget","peak concurrency exceeds caller-authored budget",peak=peak,limit=limit))
    if any(not x["purpose"] for x in items):
        findings.append(finding("WARN","missing-purpose","one or more timed items has no recorded purpose"))
    return {"tool":TOOL,"status":result_status(findings),"item_type":"events","items":items,
            "duration":max(x["end"] for x in items)-min(x["start"] for x in items),
            "peak_concurrency":peak,"spans":spans,"gaps":gaps,"overlaps":overlaps,"stagger_start_offsets":stagger,"findings":findings,
            "interpretation_boundary":"Timing, overlap and concurrency are measured facts. Their desirability depends on the authored motion intention and perceptual review."}

CONTRACT_NOTES = """
Purpose
-------
Analyse event gaps, overlaps, concurrency and stagger.

Operating contract
------------------
- Input is explicit; the script never prompts for missing values.
- Use --self-test to exercise the algorithm on an embedded, deterministic fixture.
- Use --output only when a persisted JSON result is useful for later review or comparison.
- PASS/WARN/FAIL refer to the encoded mechanical contract, not taste, beauty, emotional
  fit, accessibility success, or perceptual quality unless such a claim was measured
  separately under representative conditions.
- Caller-supplied thresholds are echoed in the result whenever practical. A warning
  does not automatically mean the design is wrong; it means the authored threshold
  was crossed and the person using the result should interpret the consequence.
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
    parser.add_argument("--force", action="store_true", help="Replace an existing output path.")
    parser.add_argument("--self-test", action="store_true", help="Run the embedded deterministic fixture.")
    args=parser.parse_args()
    try:
        spec=SELF_TEST if args.self_test else load_json(args.spec) if args.spec else None
        if spec is None:
            parser.error("spec is required unless --self-test is used")
        report=analyze(spec)
        if args.output and Path(args.output).exists() and not args.force: raise ValueError(f"output exists; pass --force to replace it: {Path(args.output).resolve()}")
        emit(report,args.output)
        return 1 if report.get("status")=="FAIL" else 0
    except (ValueError,OSError,KeyError,TypeError) as exc:
        print(f"error: {exc}",file=sys.stderr)
        return 2

if __name__=="__main__":
    raise SystemExit(main())

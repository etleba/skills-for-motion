#!/usr/bin/env python3
"""Measure caller-authored concurrent-motion load without claiming human attention."""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

TOOL="attention_budget"


def finite(value: Any,label: str) -> float:
    if isinstance(value,bool): raise ValueError(f"{label} must be numeric, not boolean")
    try: out=float(value)
    except (TypeError,ValueError) as exc: raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out): raise ValueError(f"{label} must be finite")
    return out


def load(path: str) -> dict[str,Any]:
    value=json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value,dict): raise ValueError("input root must be an object")
    return value


def analyze(spec: dict[str,Any]) -> dict[str,Any]:
    raw=spec.get("events")
    if not isinstance(raw,list) or not raw: raise ValueError("events must be a non-empty array")
    budget=finite(spec.get("budget"),"budget")
    if budget<0: raise ValueError("budget must be non-negative")
    events=[]; ids=set()
    for i,item in enumerate(raw):
        if not isinstance(item,dict): raise ValueError(f"events[{i}] must be an object")
        ident=str(item.get("id",i))
        if ident in ids: raise ValueError(f"duplicate event id: {ident}")
        ids.add(ident)
        start=finite(item.get("start"),f"events[{i}].start"); end=finite(item.get("end"),f"events[{i}].end")
        if end<=start: raise ValueError(f"events[{i}] must end after it starts")
        weight=finite(item.get("weight",1),f"events[{i}].weight")
        if weight<0: raise ValueError(f"events[{i}].weight must be non-negative")
        events.append({"id":ident,"start":start,"end":end,"weight":weight})
    points=sorted({e["start"] for e in events}|{e["end"] for e in events})
    spans=[]; findings=[]; peak=0.0
    for left,right in zip(points,points[1:]):
        mid=(left+right)/2
        active=[e for e in events if e["start"]<=mid<e["end"]]
        if not active: continue
        value=sum(e["weight"] for e in active); peak=max(peak,value)
        spans.append({"start":left,"end":right,"load":value,"active":[e["id"] for e in active]})
        if value>budget:
            findings.append({"level":"WARN","code":"budget-exceeded","message":"authored concurrent-motion load exceeds caller budget","context":{"start":left,"end":right,"load":value,"budget":budget}})
    return {"tool":TOOL,"status":"WARN" if findings else "PASS","budget":budget,"peak_load":peak,"spans":spans,"findings":findings,
            "interpretation_boundary":"Event weights and the budget are caller-authored concurrency proxies. This tool does not measure salience, comprehension, fatigue or human attention."}


def emit(report: dict[str,Any],output: str|None,force: bool) -> None:
    payload=json.dumps(report,indent=2,ensure_ascii=False,sort_keys=True)+"\n"
    if output:
        target=Path(output).expanduser().resolve()
        if target.exists() and not force: raise ValueError(f"output exists; pass --force to replace it: {target}")
        target.parent.mkdir(parents=True,exist_ok=True); target.write_text(payload,encoding="utf-8")
    else: sys.stdout.write(payload)

def self_test() -> dict[str,Any]:
    report=analyze({"events":[{"id":"hero","start":0,"end":1,"weight":2},{"id":"support","start":0.2,"end":0.7,"weight":1}],"budget":2.5})
    checks={"warn":report["status"]=="WARN","peak":report["peak_load"]==3,"spans":len(report["spans"])==3}
    return {"tool":TOOL,"status":"PASS" if all(checks.values()) else "FAIL","checks":checks}


def main() -> int:
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("spec",nargs="?"); ap.add_argument("--output"); ap.add_argument("--force",action="store_true"); ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    try:
        report=self_test() if a.self_test else analyze(load(a.spec)) if a.spec else None
        if report is None: ap.error("spec is required unless --self-test is used")
        emit(report,a.output,a.force); return 1 if report.get("status")=="FAIL" else 0
    except (ValueError,OSError,TypeError,KeyError,json.JSONDecodeError) as exc:
        print(f"error: {exc}",file=sys.stderr); return 2


if __name__=="__main__": raise SystemExit(main())

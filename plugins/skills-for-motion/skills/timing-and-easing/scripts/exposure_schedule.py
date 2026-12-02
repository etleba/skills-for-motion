#!/usr/bin/env python3
"""Build exposure schedules, quantise presentation time and inspect frame pacing."""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

TOOL="exposure_schedule"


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

def build_schedule(spec: dict[str,Any]) -> dict[str,Any]:
    raw=spec.get("exposures")
    if not isinstance(raw,list) or not raw: raise ValueError("exposures must be a non-empty array")
    holds=spec.get("impact_holds",[])
    if not isinstance(holds,list): raise ValueError("impact_holds must be an array")
    hold_map: dict[str,float]={}
    hold_meta: dict[str,list[dict[str,Any]]]={}
    for i,h in enumerate(holds):
        if not isinstance(h,dict) or h.get("state_id") is None: raise ValueError(f"impact_holds[{i}] requires state_id")
        key=str(h["state_id"]); extra=positive(h.get("extra_ms"),f"impact_holds[{i}].extra_ms")
        hold_map[key]=hold_map.get(key,0.0)+extra; hold_meta.setdefault(key,[]).append({"extra_ms":extra,"pause_scope":h.get("pause_scope",[])})
    rows=[]
    for i,item in enumerate(raw):
        if not isinstance(item,dict): raise ValueError(f"exposures[{i}] must be an object")
        ident=str(item.get("state_id",i)); duration=positive(item.get("duration_ms"),f"exposures[{i}].duration_ms")+hold_map.get(ident,0.0)
        rows.append({"state_id":ident,"state_key":str(item.get("state_key",ident)),"duration_ms":duration,"boundary":bool(item.get("boundary",False)),"holds":hold_meta.get(ident,[])})
    if spec.get("merge_adjacent",False):
        merged=[]
        for row in rows:
            if merged and merged[-1]["state_key"]==row["state_key"] and not merged[-1]["boundary"] and not row["boundary"]:
                merged[-1]["duration_ms"]+=row["duration_ms"]; merged[-1]["merged_state_ids"].append(row["state_id"]); merged[-1]["holds"].extend(row["holds"])
            else:
                row=dict(row); row["merged_state_ids"]=[row["state_id"]]; merged.append(row)
        rows=merged
    cursor=finite(spec.get("start_ms",0.0),"start_ms")
    for row in rows:
        row["start_ms"]=cursor; cursor+=row["duration_ms"]; row["end_ms"]=cursor
    return {"tool":TOOL,"mode":"schedule","status":"PASS","exposures":rows,"total_duration_ms":cursor-finite(spec.get("start_ms",0.0),"start_ms"),
            "interpretation_boundary":"Exposure time belongs to rendered states. Impact holds here extend selected visual exposures only; realtime simulation, input, audio and effect clocks require explicit host ownership."}

def quantize(spec: dict[str,Any]) -> dict[str,Any]:
    durations=spec.get("durations_ms")
    if not isinstance(durations,list) or not durations: raise ValueError("durations_ms must be a non-empty array")
    requested=[positive(x,f"durations_ms[{i}]") for i,x in enumerate(durations)]
    quantum=positive(spec.get("quantum_ms"),"quantum_ms")
    min_ms=positive(spec.get("min_ms"),"min_ms") if spec.get("min_ms") is not None else None
    max_ms=positive(spec.get("max_ms"),"max_ms") if spec.get("max_ms") is not None else None
    if min_ms is not None and max_ms is not None and min_ms>max_ms: raise ValueError("min_ms must not exceed max_ms")
    rows=[]; cumulative=0.0; assigned_units=0
    for i,duration in enumerate(requested):
        cumulative+=duration/quantum
        target_units=round(cumulative)
        units=max(1,target_units-assigned_units)
        assigned_units+=units
        q=units*quantum
        if min_ms is not None: q=max(q,min_ms)
        if max_ms is not None: q=min(q,max_ms)
        rows.append({"index":i,"requested_ms":duration,"quantized_ms":q,"error_ms":q-duration})
    requested_total=sum(requested); quantized_total=sum(row["quantized_ms"] for row in rows)
    return {"tool":TOOL,"mode":"quantize","status":"PASS","quantum_ms":quantum,"durations":rows,"requested_total_ms":requested_total,"quantized_total_ms":quantized_total,"total_error_ms":quantized_total-requested_total,
            "interpretation_boundary":"Cumulative rounding distributes timebase error across the sequence. Per-item min/max bounds can make exact total preservation impossible; inspect important boundaries and the decoded target format."}


def pacing(spec: dict[str,Any]) -> dict[str,Any]:
    times=spec.get("presentation_times_ms")
    if not isinstance(times,list) or len(times)<2: raise ValueError("presentation_times_ms must contain at least two timestamps")
    values=[finite(x,f"presentation_times_ms[{i}]") for i,x in enumerate(times)]
    if any(b<=a for a,b in zip(values,values[1:])): raise ValueError("presentation times must increase strictly")
    intervals=[b-a for a,b in zip(values,values[1:])]
    median=statistics.median(intervals)
    threshold=positive(spec.get("long_gap_factor",1.5),"long_gap_factor")*median
    long=[{"after_index":i,"interval_ms":v} for i,v in enumerate(intervals) if v>threshold]
    keys=spec.get("state_keys")
    repeats=[]
    if keys is not None:
        if not isinstance(keys,list) or len(keys)!=len(values): raise ValueError("state_keys must match presentation_times_ms length")
        repeats=[i for i,(a,b) in enumerate(zip(keys,keys[1:])) if a==b]
    latency=None
    if spec.get("input_time_ms") is not None or spec.get("feedback_time_ms") is not None:
        start=finite(spec.get("input_time_ms"),"input_time_ms"); feedback=finite(spec.get("feedback_time_ms"),"feedback_time_ms")
        if feedback<start: raise ValueError("feedback_time_ms must not precede input_time_ms")
        latency=feedback-start
    return {"tool":TOOL,"mode":"pacing","status":"PASS","intervals_ms":intervals,"median_interval_ms":median,"long_gap_threshold_ms":threshold,"long_gaps":long,"repeated_state_boundaries":repeats,"input_to_feedback_ms":latency,
            "interpretation_boundary":"Presentation intervals and input-to-feedback latency are measured timing facts. They do not identify which renderer, simulation or workload caused an observed stall."}

def emit(report: dict[str,Any],output: str|None,force: bool) -> None:
    payload=json.dumps(report,indent=2,ensure_ascii=False,sort_keys=True)+"\n"
    if output:
        target=Path(output).expanduser().resolve()
        if target.exists() and not force: raise ValueError(f"output exists; pass --force to replace it: {target}")
        target.parent.mkdir(parents=True,exist_ok=True); target.write_text(payload,encoding="utf-8")
    else: sys.stdout.write(payload)


def self_test() -> dict[str,Any]:
    schedule=build_schedule({"merge_adjacent":True,"exposures":[{"state_id":"a","state_key":"same","duration_ms":40},{"state_id":"b","state_key":"same","duration_ms":60},{"state_id":"c","duration_ms":100}],"impact_holds":[{"state_id":"c","extra_ms":50,"pause_scope":["subject"]}]})
    q=quantize({"durations_ms":[17,17,17],"quantum_ms":10})
    p=pacing({"presentation_times_ms":[0,16,32,80],"state_keys":["a","b","b","c"]})
    checks={"merge":len(schedule["exposures"])==2,"hold":schedule["exposures"][-1]["duration_ms"]==150,"quantize":q["quantized_total_ms"]==50,"gap":len(p["long_gaps"])==1,"repeat":p["repeated_state_boundaries"]==[1]}
    return {"tool":TOOL,"status":"PASS" if all(checks.values()) else "FAIL","checks":checks}


def main() -> int:
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("mode",nargs="?",choices=("schedule","quantize","pacing")); ap.add_argument("spec",nargs="?"); ap.add_argument("--output"); ap.add_argument("--force",action="store_true"); ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    try:
        if a.self_test: report=self_test()
        else:
            if not a.mode or not a.spec: ap.error("mode and spec are required unless --self-test is used")
            data=load(a.spec); report=build_schedule(data) if a.mode=="schedule" else quantize(data) if a.mode=="quantize" else pacing(data)
        emit(report,a.output,a.force); return 0 if report.get("status")=="PASS" else 1
    except (ValueError,OSError,TypeError,KeyError,json.JSONDecodeError) as exc:
        print(f"error: {exc}",file=sys.stderr); return 2


if __name__=="__main__": raise SystemExit(main())

#!/usr/bin/env python3
"""Evolve a breakable fragment-constraint graph through timed loads and release thresholds."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from _safe_output import emit_json_text


def finite(value,label):
    try: number=float(value)
    except (TypeError,ValueError) as exc: raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(number): raise ValueError(f"{label} must be finite")
    return number


def parse(spec):
    fragments=spec.get("fragments"); constraints=spec.get("constraints"); events=spec.get("events")
    if not isinstance(fragments,list) or not fragments: raise ValueError("fragments must be a non-empty array")
    fragments=[str(value).strip() for value in fragments]
    if any(not value for value in fragments) or len(fragments)!=len(set(fragments)): raise ValueError("fragment IDs must be unique non-empty strings")
    if not isinstance(constraints,list) or not constraints: raise ValueError("constraints must be a non-empty array")
    known=set(fragments); rows=[]; ids=set()
    for index,item in enumerate(constraints):
        if not isinstance(item,dict): raise ValueError(f"constraints[{index}] must be an object")
        ident=str(item.get("id","")).strip(); a=str(item.get("a","")).strip(); b=str(item.get("b","")).strip()
        threshold=finite(item.get("break_threshold"),f"{ident}.break_threshold")
        if not ident or ident in ids or a not in known or b not in known or a==b or threshold<0: raise ValueError(f"constraints[{index}] is invalid")
        ids.add(ident); rows.append({"id":ident,"a":a,"b":b,"break_threshold":threshold})
    if not isinstance(events,list): raise ValueError("events must be an array")
    return fragments,rows,events


def components(fragments,constraints,broken):
    graph={fragment:set() for fragment in fragments}
    for constraint in constraints:
        if constraint["id"] in broken: continue
        graph[constraint["a"]].add(constraint["b"]); graph[constraint["b"]].add(constraint["a"])
    remaining=set(fragments); groups=[]
    while remaining:
        start=remaining.pop(); group={start}; stack=[start]
        while stack:
            current=stack.pop(); neighbours=graph[current]&remaining
            remaining-=neighbours; group|=neighbours; stack.extend(neighbours)
        groups.append(sorted(group))
    return sorted(groups,key=lambda group:(-len(group),group))


def simulate(spec):
    fragments,constraints,events=parse(spec); known={row["id"]:row for row in constraints}
    parsed=[]
    for index,event in enumerate(events):
        if not isinstance(event,dict): raise ValueError(f"events[{index}] must be an object")
        time=finite(event.get("time"),f"events[{index}].time"); loads=event.get("loads",{})
        if not isinstance(loads,dict): raise ValueError("event loads must be an object")
        unknown=set(loads)-set(known)
        if unknown: raise ValueError(f"event references unknown constraints {sorted(unknown)}")
        parsed.append((time,{ident:finite(value,f"load.{ident}") for ident,value in loads.items()}))
    parsed.sort(key=lambda row:row[0])
    if any(b[0]<=a[0] for a,b in zip(parsed,parsed[1:])): raise ValueError("event times must be unique")
    broken=set(); timeline=[]
    for time,loads in parsed:
        newly=[]
        for ident,load in loads.items():
            if ident not in broken and abs(load)>=known[ident]["break_threshold"]:
                broken.add(ident); newly.append(ident)
        timeline.append({"time":time,"newly_broken":sorted(newly),"broken_constraints":sorted(broken),
                         "connected_fragment_groups":components(fragments,constraints,broken)})
    return {"timeline":timeline,"final_broken_constraints":sorted(broken),
            "final_fragment_groups":components(fragments,constraints,broken),
            "interpretation_boundary":"This evolves declared structural connectivity, not fracture geometry or rigid-body impulse state. Fragment shapes, initial overlap, stored strain and post-release collision must be validated in the actual simulation backend."}


def self_test():
    result=simulate({"fragments":["a","b","c"],"constraints":[
        {"id":"ab","a":"a","b":"b","break_threshold":5},
        {"id":"bc","a":"b","b":"c","break_threshold":3}],
        "events":[{"time":1,"loads":{"bc":4}},{"time":2,"loads":{"ab":6}}]})
    assert result["timeline"][0]["connected_fragment_groups"]==[["a","b"],["c"]]
    assert len(result["final_fragment_groups"])==3
    return {"status":"PASS","broken":result["final_broken_constraints"]}


def main():
    parser=argparse.ArgumentParser(description=__doc__); parser.add_argument("input",nargs="?"); parser.add_argument("--output"); parser.add_argument("--force",action="store_true"); parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args(); result=self_test() if args.self_test else simulate(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    emit_json_text(json.dumps(result,indent=2,sort_keys=True)+"\n",args.output,args.input,args.force)


if __name__=="__main__": main()

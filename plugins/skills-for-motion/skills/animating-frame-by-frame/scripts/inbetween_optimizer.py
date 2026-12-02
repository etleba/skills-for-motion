#!/usr/bin/env python3
"""Optimise frame allocation across key-pose segments under an exact frame budget.

The objective is deliberately mechanical: allocate more frames where distance,
importance, curvature, or authored hold preference make coarse spacing more
expensive. It does not decide acting, appeal, or the semantic location of keys.
"""
from __future__ import annotations
import argparse, json, math
from pathlib import Path
from typing import Any

from _schema_check import require_valid

def _segment_spec(index:int, raw:dict[str,Any])->dict[str,Any]:
    distance=max(0.0,float(raw.get("distance",1.0)))
    importance=max(0.0,float(raw.get("importance",1.0)))
    curvature=max(0.0,float(raw.get("curvature",0.0)))
    smear=max(0.0,min(1.0,float(raw.get("smear_tolerance",0.0))))
    hold_bias=float(raw.get("hold_bias",0.0))
    minimum=int(raw.get("min_frames",1))
    maximum=int(raw.get("max_frames",10_000))
    if minimum<1 or maximum<minimum:
        raise ValueError(f"segment {raw.get('id',index)} has invalid min/max frames")
    demand=max(1e-6,distance*max(0.05,importance)*(1.0+curvature)*(1.0-0.55*smear))
    return {"index":index,"id":str(raw.get("id",index)),"distance":distance,"importance":importance,
            "curvature":curvature,"smear_tolerance":smear,"hold_bias":hold_bias,
            "min_frames":minimum,"max_frames":maximum,"demand":demand}

def _cost(seg:dict[str,Any], frames:int)->float:
    # Lower is better. demand/frames approximates residual spacing burden.
    # Positive hold_bias rewards more dwell; negative hold_bias discourages it.
    spacing=seg["demand"]/frames
    hold_term=-seg["hold_bias"]*math.log1p(frames)
    return spacing+hold_term

def solve(data:dict[str,Any])->dict[str,Any]:
    fps=float(data.get("fps",24))
    budget=int(data["frame_budget"])
    if fps<=0 or budget<=0:
        raise ValueError("fps and frame_budget must be positive")
    raw=data.get("segments")
    if not isinstance(raw,list) or not raw:
        raise ValueError("segments must be a non-empty list")
    segs=[_segment_spec(i,s) for i,s in enumerate(raw)]
    min_total=sum(s["min_frames"] for s in segs)
    max_total=sum(min(s["max_frames"],budget) for s in segs)
    if budget<min_total or budget>max_total:
        raise ValueError(f"frame_budget {budget} outside feasible range [{min_total}, {max_total}]")

    # Exact dynamic program. dp[b] = (cost, allocation prefix).
    dp={0:(0.0,[])}
    for seg in segs:
        nxt={}
        maxf=min(seg["max_frames"],budget)
        for used,(cost,alloc) in dp.items():
            upper=min(maxf,budget-used)
            for f in range(seg["min_frames"],upper+1):
                total=used+f
                cand=(cost+_cost(seg,f),alloc+[f])
                if total not in nxt or cand[0]<nxt[total][0]-1e-12:
                    nxt[total]=cand
        dp=nxt
        if not dp:
            raise ValueError("no feasible allocation")
    if budget not in dp:
        raise ValueError("no exact allocation for requested frame budget")
    objective,alloc=dp[budget]

    rows=[]; cursor=0
    for seg,f in zip(segs,alloc):
        duration=1000.0*f/fps
        spacing=seg["distance"]/max(1,f)
        rows.append({
            **seg,
            "frames":f,
            "start_frame":cursor,
            "end_frame_exclusive":cursor+f,
            "duration_ms":round(duration,3),
            "distance_per_frame_proxy":round(spacing,6),
            "objective_contribution":round(_cost(seg,f),9),
        })
        cursor+=f

    # Sensitivity: cost of moving one frame between any two segments.
    swaps=[]
    for i,a in enumerate(segs):
        for j,b in enumerate(segs):
            if i==j: continue
            fa,fb=alloc[i],alloc[j]
            if fa<=a["min_frames"] or fb>=b["max_frames"]: continue
            delta=(_cost(a,fa-1)+_cost(b,fb+1))-(_cost(a,fa)+_cost(b,fb))
            swaps.append({"remove_from":a["id"],"add_to":b["id"],"objective_delta":round(delta,9)})
    swaps.sort(key=lambda x:x["objective_delta"])

    return {
        "contract":"motion.inbetween-allocation/v2",
        "fps":fps,
        "frame_budget":budget,
        "total_frames":cursor,
        "objective":round(objective,9),
        "segments":rows,
        "nearest_frame_swap_sensitivities":swaps[:10],
        "advisory_only":True,
    }

def main()->None:
    ap=argparse.ArgumentParser(description="Exact frame-budget allocation for keys/breakdowns/inbetweens.")
    ap.add_argument("input",nargs="?",type=Path)
    ap.add_argument("--output",type=Path,help="also write the result here; an existing file is kept unless --force")
    ap.add_argument("--force",action="store_true",help="replace an existing --output")
    ap.add_argument("--self-test",action="store_true")
    args=ap.parse_args()
    if args.self_test:
        result=solve({"frame_budget":12,"fps":24,"segments":[
            {"id":"large_arc","distance":12,"importance":1.2,"curvature":0.4,"min_frames":2},
            {"id":"small_settle","distance":2,"importance":0.8,"hold_bias":0.2,"min_frames":1},
            {"id":"smear","distance":8,"importance":1.0,"smear_tolerance":0.8,"min_frames":1},
        ]})
        assert result["total_frames"]==12
        alloc={x["id"]:x["frames"] for x in result["segments"]}
        assert alloc["large_arc"]>alloc["small_settle"]
        for bad in ({"frame_budget":12},{"frame_budget":12,"segments":[{"id":"a","min_frames":0}]}):
            try:
                require_valid(bad,"inbetween-budget.schema.json")
                raise AssertionError("an input outside the schema must be refused")
            except ValueError:
                pass
        print(json.dumps({"PASS":True,"result":result},indent=2)); return
    if not args.input:
        ap.error("input is required unless --self-test")
    spec=json.loads(args.input.read_text(encoding="utf-8"))
    require_valid(spec,"inbetween-budget.schema.json")
    result=solve(spec)
    payload=json.dumps(result,indent=2)
    if args.output:
        if args.output.resolve()==args.input.resolve():
            raise SystemExit("--output would overwrite the input")
        if args.output.exists() and not args.force:
            raise SystemExit(f"output exists: {args.output}; pass --force to replace it")
        args.output.parent.mkdir(parents=True,exist_ok=True)
        args.output.write_text(payload+"\n",encoding="utf-8")
    print(payload)

if __name__=="__main__":
    main()

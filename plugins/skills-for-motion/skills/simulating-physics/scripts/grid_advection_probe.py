#!/usr/bin/env python3
"""Advect a 2D scalar grid through a supplied velocity field with a semi-Lagrangian step."""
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


def scalar_grid(value,label,shape=None):
    if not isinstance(value,list) or not value or not all(isinstance(row,list) and row for row in value): raise ValueError(f"{label} must be a non-empty 2D array")
    width=len(value[0])
    if any(len(row)!=width for row in value): raise ValueError(f"{label} must be rectangular")
    out=[[finite(cell,f"{label}[{r}][{c}]") for c,cell in enumerate(row)] for r,row in enumerate(value)]
    if shape is not None and (len(out),width)!=shape: raise ValueError(f"{label} shape mismatch")
    return out


def velocity_grid(value,shape):
    if not isinstance(value,list) or len(value)!=shape[0] or any(not isinstance(row,list) or len(row)!=shape[1] for row in value): raise ValueError("velocity shape mismatch")
    return [[[finite(cell[0],"velocity.x"),finite(cell[1],"velocity.y")] if isinstance(cell,list) and len(cell)==2 else (_ for _ in ()).throw(ValueError("velocity cells must be [vx,vy]")) for cell in row] for row in value]


def sample(grid,row,column,boundary):
    height,width=len(grid),len(grid[0])
    if boundary=="clamp":
        row=max(0.0,min(height-1.0,row)); column=max(0.0,min(width-1.0,column))
    elif boundary!="zero": raise ValueError("boundary must be zero or clamp")
    r0=math.floor(row); c0=math.floor(column); r1=r0+1; c1=c0+1
    fr=row-r0; fc=column-c0
    def at(r,c):
        if 0<=r<height and 0<=c<width: return grid[r][c]
        return 0.0
    a=at(r0,c0)*(1-fc)+at(r0,c1)*fc
    b=at(r1,c0)*(1-fc)+at(r1,c1)*fc
    return a*(1-fr)+b*fr


def total(grid): return sum(sum(row) for row in grid)

def advect(spec):
    scalar=scalar_grid(spec.get("scalar"),"scalar")
    shape=(len(scalar),len(scalar[0])); velocity=velocity_grid(spec.get("velocity"),shape)
    dt=finite(spec.get("dt"),"dt"); cell=finite(spec.get("cell_size"),"cell_size")
    if dt<=0 or cell<=0: raise ValueError("dt and cell_size must be positive")
    boundary=str(spec.get("boundary","zero")); dissipation=finite(spec.get("dissipation",0),"dissipation")
    if dissipation<0: raise ValueError("dissipation must be non-negative")
    source=scalar_grid(spec.get("source",[[0.0]*shape[1] for _ in range(shape[0])]),"source",shape)
    maximum_speed=max(math.hypot(v[0],v[1]) for row in velocity for v in row)
    travel_cells=maximum_speed*dt/cell; decay=math.exp(-dissipation*dt)
    output=[]
    for row in range(shape[0]):
        out_row=[]
        for column in range(shape[1]):
            vx,vy=velocity[row][column]
            source_column=column-vx*dt/cell
            source_row=row-vy*dt/cell
            value=sample(scalar,source_row,source_column,boundary)*decay+source[row][column]*dt
            out_row.append(value)
        output.append(out_row)
    return {
        "scalar":output,
        "input_total":total(scalar),
        "output_total":total(output),
        "max_velocity":maximum_speed,
        "max_backtrace_cells":travel_cells,
        "boundary":boundary,
        "dt":dt,
        "cell_size":cell,
        "interpretation_boundary":"This is a semi-Lagrangian scalar advection/source probe. It does not solve pressure, incompressibility, momentum, combustion or conservative finite-volume transport; numerical diffusion and boundary loss are expected properties of this bounded model."
    }


def self_test():
    scalar=[[0.0]*5 for _ in range(5)]; scalar[2][2]=1.0
    velocity=[[[1.0,0.0] for _ in range(5)] for _ in range(5)]
    result=advect({"scalar":scalar,"velocity":velocity,"dt":1.0,"cell_size":1.0,"boundary":"zero"})
    assert abs(result["scalar"][2][3]-1.0)<1e-12
    assert abs(result["scalar"][2][2])<1e-12
    assert abs(result["max_backtrace_cells"]-1.0)<1e-12
    return {"status":"PASS","advected_peak":result["scalar"][2][3]}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",nargs="?",help="JSON scalar-advection specification")
    parser.add_argument("--output")
    parser.add_argument("--force",action="store_true",help="replace an existing output file")
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    result=self_test() if args.self_test else advect(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    text=json.dumps(result,indent=2,sort_keys=True)+"\n"
    emit_json_text(text,args.output,args.input,args.force)


if __name__=="__main__":
    main()

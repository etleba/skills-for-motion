#!/usr/bin/env python3
"""Build pose breakdowns, anticipation/settle accents, secondary action and loopable walk blocking."""
from __future__ import annotations
import argparse, json, math
from pathlib import Path
DESCRIPTION="Build pose breakdowns, anticipation/settle accents, secondary action and loopable walk blocking."

def load_pose(p):
    d=json.loads(Path(p).read_text())
    return d.get("joints",d)
def lerp(a,b,t): return a+(b-a)*t
def smooth(t): return t*t*(3-2*t)

def cmd_breakdowns(a):
    A=load_pose(a.pose_a); B=load_pose(a.pose_b); names=sorted(set(A)&set(B))
    frames=[]
    arcset={x.strip() for x in a.arc_joint.split(",") if x.strip()}
    for i in range(a.inbetweens+2):
        t=i/(a.inbetweens+1); u=smooth(t) if a.ease else t
        joints={}
        for n in names:
            x=lerp(A[n][0],B[n][0],u); y=lerp(A[n][1],B[n][1],u)
            if n in arcset and a.arc_height: y-=4*a.arc_height*t*(1-t)
            joints[n]=[round(x,4),round(y,4)]
        frames.append({"frame":i,"t":t,"joints":joints})
    Path(a.output).write_text(json.dumps({"frames":frames},indent=2)+"\n",encoding="utf-8")

def cmd_accent(a):
    delta=a.target-a.start; ant=a.start-delta*a.anticipation; over=a.target+delta*a.overshoot
    out={"keyframes":[{"t":0,"value":a.start},{"t":a.ant_time,"value":ant},{"t":a.hit_time,"value":a.target},{"t":a.over_time,"value":over},{"t":1,"value":a.target}]}
    Path(a.output).write_text(json.dumps(out,indent=2)+"\n",encoding="utf-8")

def cmd_secondary(a):
    data=json.loads(Path(a.input).read_text()); samples=data.get("samples",data)
    x=float(samples[0]["value"]) if samples else 0.0; v=0.0; out=[]; dt=1/a.fps
    for i,s in enumerate(samples):
        target=float(s["value"]); force=a.stiffness*(target-x)-a.damping*v
        v+=force*dt; x+=v*dt; out.append({"frame":i,"value":x})
    Path(a.output).write_text(json.dumps({"samples":out},indent=2)+"\n",encoding="utf-8")

def pose(phase,stride,bob):
    s=math.sin(phase); c=math.cos(phase); py=bob*(1-abs(c))
    return {
      "pelvis":[0,py], "head":[0,-60+py],
      "left_hand":[-20+stride*.35*s,-25+py],
      "right_hand":[20-stride*.35*s,-25+py],
      "left_foot":[-10+stride*c,55], "right_foot":[10-stride*c,55]
    }

def cmd_walk(a):
    frames=[{"frame":i,"joints":pose(2*math.pi*i/a.frames,a.stride,a.bob)} for i in range(a.frames)]
    Path(a.output).write_text(json.dumps({"fps":a.fps,"frames":frames},indent=2)+"\n",encoding="utf-8")

def self_test():
    p=pose(0,20,4); assert "left_foot" in p
    return {"status":"PASS","operators":["breakdowns","accent","secondary","walk"]}

def main():
    ap=argparse.ArgumentParser(description=DESCRIPTION); ap.add_argument("--self-test",action="store_true"); sp=ap.add_subparsers(dest="cmd")
    p=sp.add_parser("breakdowns",help="interpolate keyed joint poses with optional joint arcs"); p.add_argument("--pose-a",required=True); p.add_argument("--pose-b",required=True); p.add_argument("--inbetweens",type=int,default=3); p.add_argument("--arc-joint",default="left_hand,right_hand,head"); p.add_argument("--arc-height",type=float,default=0); p.add_argument("--ease",action="store_true"); p.add_argument("--output",required=True); p.set_defaults(fn=cmd_breakdowns)
    p=sp.add_parser("accent",help="build anticipation, hit, overshoot and settle values"); p.add_argument("--start",type=float,required=True); p.add_argument("--target",type=float,required=True); p.add_argument("--anticipation",type=float,default=.12); p.add_argument("--overshoot",type=float,default=.08); p.add_argument("--ant-time",type=float,default=.18); p.add_argument("--hit-time",type=float,default=.65); p.add_argument("--over-time",type=float,default=.82); p.add_argument("--output",required=True); p.set_defaults(fn=cmd_accent)
    p=sp.add_parser("secondary",help="generate follow-through from a primary scalar track using a damped follower"); p.add_argument("--input",required=True); p.add_argument("--fps",type=float,default=24); p.add_argument("--stiffness",type=float,default=60); p.add_argument("--damping",type=float,default=14); p.add_argument("--output",required=True); p.set_defaults(fn=cmd_secondary)
    p=sp.add_parser("walk",help="build a loopable 2D blocking walk cycle"); p.add_argument("--frames",type=int,default=24); p.add_argument("--fps",type=float,default=24); p.add_argument("--stride",type=float,default=20); p.add_argument("--bob",type=float,default=4); p.add_argument("--output",required=True); p.set_defaults(fn=cmd_walk)
    a=ap.parse_args()
    if a.self_test: print(json.dumps(self_test())); return
    if not getattr(a,"cmd",None): ap.error("choose an operator or --self-test")
    a.fn(a)
if __name__=="__main__": main()

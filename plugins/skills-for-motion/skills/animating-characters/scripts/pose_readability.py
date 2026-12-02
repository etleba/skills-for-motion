#!/usr/bin/env python3
"""Quantify pose spread, limb-angle separation and left/right twinning from keyed joints."""
from __future__ import annotations
import argparse,json,math,sys
def load(p): return json.load(open(p,encoding="utf-8")) if p else json.load(sys.stdin)
def angle(a,b):
    return math.degrees(math.atan2(float(b[1])-float(a[1]),float(b[0])-float(a[0])))
def adiff(a,b):
    d=abs((a-b+180)%360-180); return d
def analyse(pose):
    j=pose["joints"]; xs=[v[0] for v in j.values()]; ys=[v[1] for v in j.values()]
    limbs={}
    for l in pose.get("limbs",[]):
        limbs[l["id"]]=angle(j[l["a"]],j[l["b"]])
    twin=[]
    for pair in pose.get("twin_pairs",[]):
        if pair[0] in limbs and pair[1] in limbs:
            twin.append({"pair":pair,"angle_difference":adiff(limbs[pair[0]],limbs[pair[1]])})
    separations=[]
    vals=list(limbs.items())
    for i,(ka,aa) in enumerate(vals):
        for kb,bb in vals[i+1:]: separations.append({"a":ka,"b":kb,"difference":adiff(aa,bb)})
    return {"bounds":[min(xs),min(ys),max(xs),max(ys)],"pose_span":[max(xs)-min(xs),max(ys)-min(ys)],
            "limb_angles":limbs,"twinning":twin,
            "near_parallel_pairs":[x for x in separations if x["difference"]<12]}
def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("--input"); ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    if a.self_test:
        d={"joints":{"s":[0,0],"l":[-1,0],"r":[1,0]},"limbs":[{"id":"L","a":"s","b":"l"},{"id":"R","a":"s","b":"r"}],"twin_pairs":[["L","R"]]}
        print(json.dumps({"ok":analyse(d)["pose_span"][0]==2})); return
    print(json.dumps(analyse(load(a.input)),indent=2))
if __name__=="__main__": main()

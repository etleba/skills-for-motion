#!/usr/bin/env python3
"""Analyse centre of mass, support, balance margin and foot sliding from 2D character tracks."""
from __future__ import annotations
import argparse,json,math,sys
def load(p): return json.load(open(p,encoding="utf-8")) if p else json.load(sys.stdin)
def com(joints,masses):
    total=sum(float(masses.get(k,1)) for k in joints)
    if total<=0: raise ValueError("mass total must be positive")
    x=sum(float(v[0])*float(masses.get(k,1)) for k,v in joints.items())/total
    y=sum(float(v[1])*float(masses.get(k,1)) for k,v in joints.items())/total
    return [x,y]
def support_margin(x,contacts):
    xs=sorted(float(c[0]) for c in contacts)
    if not xs: return None
    lo,hi=xs[0],xs[-1]
    return {"inside":lo<=x<=hi,"left":x-lo,"right":hi-x,"interval":[lo,hi],
            "minimum_margin":min(x-lo,hi-x)}
def frames(data):
    masses=data.get("masses",{})
    out=[]; prev_contacts={}
    for i,f in enumerate(data["frames"]):
        c=com(f["joints"],masses); sup=support_margin(c[0],f.get("contacts",[]))
        slide={}
        for foot,pos in f.get("contact_points",{}).items():
            if foot in prev_contacts: slide[foot]=math.hypot(pos[0]-prev_contacts[foot][0],pos[1]-prev_contacts[foot][1])
            prev_contacts[foot]=pos
        out.append({"frame":f.get("frame",i),"com":c,"support":sup,"contact_slide":slide})
    return {"frames":out,"unstable_frames":[x["frame"] for x in out if x["support"] and not x["support"]["inside"]],
            "max_contact_slide":max((v for x in out for v in x["contact_slide"].values()),default=0)}
def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("--input"); ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    if a.self_test:
        d={"masses":{"hip":2,"head":1},"frames":[{"joints":{"hip":[0,1],"head":[0,2]},"contacts":[[-1,0],[1,0]],"contact_points":{"L":[-1,0]}}]}
        print(json.dumps({"ok":frames(d)["unstable_frames"]==[]})); return
    print(json.dumps(frames(load(a.input)),indent=2))
if __name__=="__main__": main()

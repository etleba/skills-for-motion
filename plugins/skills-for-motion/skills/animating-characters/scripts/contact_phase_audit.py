#!/usr/bin/env python3
"""Audit contact phases and foot/hand sliding from sampled contact-point trajectories."""
from __future__ import annotations
import argparse,json,math,statistics
from pathlib import Path

from _schema_check import require_valid
def audit(d):
    fps=float(d.get("fps",24)); threshold=float(d.get("contact_height_threshold",0.03))
    tracks=d["tracks"]; report=[]
    for tr in tracks:
        pts=tr["points"]; phases=[]; current=None; start=0
        for i,p in enumerate(pts):
            in_contact=float(p[2])<=threshold
            if current is None: current=in_contact; start=i
            elif in_contact!=current:
                phases.append((current,start,i-1)); current=in_contact; start=i
        phases.append((current,start,len(pts)-1))
        contact_rows=[]
        for flag,a,b in phases:
            if not flag: continue
            drift=0.; steps=[]
            for i in range(a+1,b+1):
                dx=float(pts[i][0])-float(pts[i-1][0]); dy=float(pts[i][1])-float(pts[i-1][1])
                ds=math.hypot(dx,dy); drift+=ds; steps.append(ds)
            contact_rows.append({"start_frame":a,"end_frame":b,"duration_ms":round((b-a+1)*1000/fps,3),
                                 "planar_drift":drift,"max_step_drift":max(steps,default=0)})
        report.append({"id":tr["id"],"contact_phases":contact_rows,
                       "total_contact_drift":sum(x["planar_drift"] for x in contact_rows)})
    return {"fps":fps,"tracks":report}
def main():
    ap=argparse.ArgumentParser();ap.add_argument("input",nargs="?");ap.add_argument("--self-test",action="store_true");a=ap.parse_args()
    if a.self_test:
        r=audit({"tracks":[{"id":"foot","points":[[0,0,0],[.1,0,0],[.2,0,.1]]}]});assert r["tracks"][0]["total_contact_drift"]>0;print(json.dumps({"PASS":True,"result":r},indent=2));return
    spec=json.loads(Path(a.input).read_text())
    require_valid(spec,"contact-tracks.schema.json")
    print(json.dumps(audit(spec),indent=2))
if __name__=="__main__":main()

#!/usr/bin/env python3
"""Measure kinematics/contact stability in sampled character pose data.

Input:
{"fps":24,"frames":[{"joints":{"root":[0,0,0],"left_foot":[...]},"contacts":["left_foot"]},...],
 "joint_weights":{"root":2.0,"left_foot":1.0},"contact_joints":["left_foot","right_foot"]}
Reports per-joint velocity/acceleration/jerk, contact sliding, and weighted motion energy proxy.
"""
import argparse,json,math
def n(v): return math.sqrt(sum(x*x for x in v))
def sub(a,b): return [x-y for x,y in zip(a,b)]
def run(s):
    fps=float(s.get("fps",24)); fr=s["frames"]; dt=1/fps
    if len(fr)<4: raise ValueError("at least 4 frames required")
    names=sorted(set.intersection(*(set(f["joints"]) for f in fr)))
    out={}; total_energy=0.0
    weights=s.get("joint_weights",{})
    for jn in names:
        pts=[list(map(float,f["joints"][jn])) for f in fr]
        if any(len(p)!=3 for p in pts): raise ValueError(f"{jn} must be xyz")
        v=[[x/dt for x in sub(pts[i+1],pts[i])] for i in range(len(pts)-1)]
        a=[[x/dt for x in sub(v[i+1],v[i])] for i in range(len(v)-1)]
        jerk=[[x/dt for x in sub(a[i+1],a[i])] for i in range(len(a)-1)]
        speeds=list(map(n,v))
        e=sum(x*x for x in speeds)*dt*float(weights.get(jn,1.0))
        total_energy+=e
        out[jn]={"path_length":sum(n(sub(pts[i+1],pts[i])) for i in range(len(pts)-1)),
                 "max_speed":max(speeds,default=0),"max_acceleration":max(map(n,a),default=0),
                 "max_jerk":max(map(n,jerk),default=0),"energy_proxy":e}
    sliding={}
    for jn in s.get("contact_joints",[]):
        if jn not in names: continue
        ds=[]
        for i in range(len(fr)-1):
            if jn in fr[i].get("contacts",[]) and jn in fr[i+1].get("contacts",[]):
                ds.append(n(sub(fr[i+1]["joints"][jn],fr[i]["joints"][jn])))
        sliding[jn]={"contact_steps":len(ds),"total_slide":sum(ds),"max_step_slide":max(ds,default=0)}
    return {"joints":out,"contact_sliding":sliding,"weighted_motion_energy_proxy":total_energy,
            "note":"Kinematic diagnostics are not acting-quality scores; contact flags and joint weights are caller-authored."}
def self_test():
    fr=[]
    for i in range(5):
        fr.append({"joints":{"root":[i*.1,0,0],"left_foot":[0,0,0]},"contacts":["left_foot"]})
    r=run({"fps":10,"frames":fr,"contact_joints":["left_foot"]})
    assert r["contact_sliding"]["left_foot"]["total_slide"]==0
    return {"status":"PASS","root_speed":r["joints"]["root"]["max_speed"]}
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("input",nargs="?"); ap.add_argument("--output"); ap.add_argument("--self-test",action="store_true"); a=ap.parse_args()
    obj=self_test() if a.self_test else run(json.load(open(a.input,encoding="utf8"))) if a.input else ap.error("input required")
    t=json.dumps(obj,indent=2,sort_keys=True); open(a.output,"w",encoding="utf8").write(t+"\n") if a.output else print(t)
if __name__=="__main__":main()

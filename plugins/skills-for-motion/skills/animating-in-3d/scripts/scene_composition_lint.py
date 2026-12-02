#!/usr/bin/env python3
"""Lint a renderer-agnostic layered scene composition manifest for cycles and unresolved dependencies."""
from __future__ import annotations
import argparse,json
from pathlib import Path

def lint(d):
    layers=d.get("layers",[])
    ids=[x.get("id") for x in layers]
    errors=[]; warnings=[]
    if any(not isinstance(x,str) or not x for x in ids): errors.append("every layer requires non-empty id")
    dup=sorted({x for x in ids if ids.count(x)>1})
    if dup: errors.append(f"duplicate layer ids: {dup}")
    known=set(ids); graph={x:[] for x in ids if isinstance(x,str)}
    for layer in layers:
        lid=layer.get("id")
        for dep in layer.get("depends_on",[]):
            if dep not in known: errors.append(f"{lid}: unresolved dependency {dep}")
            elif lid in graph: graph[lid].append(dep)
    visiting=set(); done=set(); cycles=[]
    def dfs(n,path):
        if n in visiting:
            i=path.index(n); cycles.append(path[i:]+[n]); return
        if n in done:return
        visiting.add(n)
        for m in graph.get(n,[]): dfs(m,path+[m])
        visiting.remove(n);done.add(n)
    for n in graph: dfs(n,[n])
    if cycles: errors.append(f"dependency cycles: {cycles}")
    for layer in layers:
        if layer.get("kind")=="payload" and layer.get("required_for_review") and not layer.get("loaded_by_default",False):
            warnings.append(f"{layer.get('id')}: review-critical payload not loaded by default")
    return {"errors":errors,"warnings":warnings,"pass":not errors}
def self_test():
    good={"layers":[{"id":"asset","depends_on":[]},{"id":"shot","depends_on":["asset"]}]}
    assert lint(good)["pass"]
    bad={"layers":[{"id":"a","depends_on":["b"]},{"id":"b","depends_on":["a"]}]}
    assert not lint(bad)["pass"]
    print("PASS")
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("json",nargs="?");ap.add_argument("--self-test",action="store_true");a=ap.parse_args()
    if a.self_test:return self_test()
    if not a.json:ap.error("json required")
    result=lint(json.loads(Path(a.json).read_text(encoding="utf-8")))
    print(json.dumps(result,indent=2))
    return 0 if result.get("pass") else 1
if __name__=="__main__":raise SystemExit(main())

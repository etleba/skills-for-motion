#!/usr/bin/env python3
"""Mutate a motion concept, render every mutant as frames, and say which mutations changed the motion.

A concept is a JSON record. With a `scene` (sketch, phase, poke, transform-study) it is also renderable, so a
mutation produces pictures that can be measured and sheeted rather than a changed number nobody has seen.
A mutation changes a means and leaves the brief's invariants alone: fields named in `keep` cannot be touched,
and a field with a declared domain cannot leave it. Which mutations mattered is read from the rendered frames:
the structure distance (timing, speed, path and size profiles) from the parent and from the nearest other
mutant, and a cosmetic flag where only colour, texture or edge statistics moved.

Subcommands:
  mutate   apply listed mutations in order (multiply, add, toggle, choice, set, swap, invert, extreme) with a
           seed; report each change. A missing field, a leaving of its domain or a touch of a kept field is an
           error (the earlier tool created a field called "None" and allowed all three). With --render the
           mutant is drawn to frames, a GIF and a sheet.
  series   grow a lineage: `depth` generations of `branches` children, each child one mutation from a pool,
           never the same field twice in a row on one lineage. Renders every node, measures it against its
           parent, and lays the lineage out as a sheet. Use it for independent territories: give each as
           its own concept file and run the series on each, then move the strongest fragment across by hand.
  novelty  distance between candidates described by authored `features` (numbers, or words compared as same or
           different), with optional weights; reports each candidate's nearest neighbour and the most isolated.
           --normalise divides each numeric feature by its range so a large unit cannot dominate. This is a
           spread of authored descriptions; for rendered work use variant_sheet.py compare.
  invert   list the opposite of each stated constraint (boolean, numeric range, direction, other), as prompts for
           a visible alternative; it does not change a concept.
  phases   table of the phase relation between two oscillators over one cycle, from their multipliers and offset.

Usage:
  mutation_series.py mutate --input concept.json [--seed 7] [--render --frames-dir f/ --gif m.gif --sheet m.png]
  mutation_series.py series --input concept.json [--seed 7] --out-dir lineage/ [--sheet lineage.png]
  mutation_series.py novelty --input candidates.json [--normalise] [--output n.json]
  mutation_series.py invert --input constraints.json
  mutation_series.py phases --input oscillators.json
  mutation_series.py --self-test
`concept.json` follows assets/mutation-concept.schema.json. Needs numpy and Pillow for rendering.
"""
from __future__ import annotations

import argparse
import copy
import itertools
import json
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _exp_io import (clean, contact_sheet, emit_json, finding, finite, integer, load_json, missing, not_run, overall,  # noqa: E402
                     pick_indices, sequence_digest, stream, write_frames, write_gif, write_png, write_text)
from _schema_check import require_valid  # noqa: E402

TOOL = "mutation_series"
OPS = ("multiply", "add", "toggle", "choice", "set", "swap", "invert", "extreme")
OPPOSITE = {"left": "right", "right": "left", "up": "down", "down": "up", "forward": "reverse", "reverse": "forward",
            "in": "out", "out": "in", "cw": "ccw", "ccw": "cw", "open": "closed", "closed": "open"}


# ---------------------------------------------------------------- record paths
def get_path(record, path):
    node = record
    for key in path.split("."):
        if not isinstance(node, dict) or key not in node:
            raise ValueError(f"the concept has no field {path!r}")
        node = node[key]
    return node


def set_path(record, path, value):
    keys = path.split(".")
    node = record
    for key in keys[:-1]:
        node = node[key]
    node[keys[-1]] = value


def in_domain(value, domain):
    if domain is None:
        return True
    if "values" in domain and value not in domain["values"]:
        return False
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "min" in domain and value < domain["min"]:
            return False
        if "max" in domain and value > domain["max"]:
            return False
    return True


def apply_mutation(concept, m, rng, domains, keep):
    """Apply one mutation to a copy of the concept; return (new concept, change record)."""
    field, op = m["field"], m["op"]
    if op not in OPS:
        raise ValueError(f"unsupported mutation op {op!r}; use one of {', '.join(OPS)}")
    touched = [field] + ([m["other"]] if op == "swap" else [])
    for t in touched:
        if any(t == k or t.startswith(k + ".") or k.startswith(t + ".") for k in keep):
            raise ValueError(f"{t!r} is a kept invariant and cannot be mutated")
    out = copy.deepcopy(concept)
    before = get_path(out, field)
    if op == "multiply":
        after = finite(before, field) * finite(m.get("value"), "value")
    elif op == "add":
        after = finite(before, field) + finite(m.get("value"), "value")
    elif op == "toggle":
        if not isinstance(before, bool):
            raise ValueError(f"toggle needs a boolean field; {field!r} holds {before!r}")
        after = not before
    elif op == "choice":
        vals = m.get("values") or []
        if not vals:
            raise ValueError("choice mutation requires values")
        others = [v for v in vals if v != before] or vals
        after = others[rng.below(len(others))]
    elif op == "set":
        if "value" not in m:
            raise ValueError("set mutation requires value")
        after = m["value"]
    elif op == "swap":
        if "other" not in m:
            raise ValueError("swap mutation requires other")
        other_before = get_path(out, m["other"])
        set_path(out, m["other"], before)
        after = other_before
    elif op == "invert":
        if isinstance(before, bool):
            after = not before
        elif isinstance(before, (int, float)):
            after = -before
        elif isinstance(before, str) and before in OPPOSITE:
            after = OPPOSITE[before]
        else:
            raise ValueError(f"invert needs a boolean, a number or a direction word; {field!r} holds {before!r}")
    else:  # extreme
        dom = domains.get(field)
        if not dom or ("min" not in dom and "max" not in dom):
            raise ValueError(f"extreme needs a declared numeric domain for {field!r}")
        after = dom["min"] if m.get("to", "max") == "min" else dom["max"]
    for t, v in ((field, after),) + (((m["other"], before),) if op == "swap" else ()):
        if not in_domain(v, domains.get(t)):
            raise ValueError(f"{t!r} would become {v!r}, outside its declared domain {domains.get(t)}")
    set_path(out, field, after)
    return out, {"field": field, "op": op, "before": before, "after": after, **({"other": m["other"]} if op == "swap" else {})}


# ---------------------------------------------------------------- rendering
def colourise(params):
    out = {}
    for k, v in params.items():
        out[k] = tuple(v) if isinstance(v, list) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v) and k in (
            "stroke", "dot_fill", "fill", "bg") else v
    return out


def render_concept(concept):
    from _exp_ops import render_scene
    size = tuple(concept["size"]) if concept.get("size") else (160, 90)
    kind = concept["scene"]
    if kind == "poke" and not concept.get("size"):
        size = (96, 96)
    if kind == "transform-study" and not concept.get("size"):
        size = (280, 65)
    return render_scene(kind, int(concept.get("frames", 24)), size, **colourise(concept.get("params", {})))


def measure_pair(parent, child):
    from _exp_measure import appearance_distance, signature, structure_distance
    s = structure_distance(parent["sig"], child["sig"])
    a = appearance_distance(parent["frames"], parent["sig"], child["frames"], child["sig"])
    return s, a


def describe(frames, fps):
    from _exp_measure import signature
    return {"frames": frames, "sig": signature(frames, fps)}


def verdict(structure, appearance, tol, atol):
    if structure["distance"] > tol:
        return "changes-the-motion"
    return "cosmetic" if appearance > atol else "no-visible-change"


# ---------------------------------------------------------------- commands
def cmd_mutate(a):
    spec = load_json(a.input)
    require_valid(spec, "mutation-concept.schema.json")
    seed = a.seed if a.seed is not None else spec.get("seed", 0)
    rng = stream(seed, "mutate")
    domains, keep = spec.get("domains", {}), spec.get("keep", [])
    concept, changes = spec["concept"], []
    for m in spec.get("mutations", []):
        concept, change = apply_mutation(concept, m, rng, domains, keep)
        changes.append(change)
    report = {"tool": TOOL, "operation": "mutate", "seed": seed, "mutated": concept, "changes": changes, "findings": [],
              "interpretation_boundary": "a mutation is a defixation device: the result is a prompt to make and review, "
                                         "not an automatically better idea"}
    if a.render:
        if "scene" not in concept:
            raise ValueError("--render needs a `scene` in the concept")
        base_frames = render_concept(spec["concept"]) if "scene" in spec["concept"] else None
        frames = render_concept(concept)
        fps = a.fps
        parent, child = describe(base_frames, fps), describe(frames, fps)
        s, ap = measure_pair(parent, child)
        report["rendered"] = {"structure_distance_from_original": s["distance"], "parts": s["parts"],
                              "appearance_distance_from_original": ap,
                              "verdict": verdict(s, ap, a.structure_tolerance, a.appearance_tolerance),
                              "sequence_sha256": sequence_digest(frames)}
        if report["rendered"]["verdict"] != "changes-the-motion":
            report["findings"].append(finding("WARN", report["rendered"]["verdict"], "the mutated concept does not change the "
                                              "rendered motion's structure; mutate a mechanism, not a surface"))
        if a.frames_dir:
            report["frames_written"] = len(write_frames(a.frames_dir, frames, "mutant_", a.force))
        if a.gif:
            report["gif"] = write_gif(a.gif, frames, [1000.0 / fps] * len(frames), 0, a.force)
        if a.sheet:
            idx = pick_indices(len(frames), 8)
            rows = [[base_frames[i] for i in idx], [frames[i] for i in idx]]
            report["sheet"] = write_png(a.sheet, contact_sheet(rows, ["original", "mutant"], [f"{i / fps:.2f}s" for i in idx],
                                                               cell=(120, 80)), a.force)
    report["status"] = overall(report["findings"])
    return report


def cmd_series(a):
    spec = load_json(a.input)
    require_valid(spec, "mutation-concept.schema.json")
    if "series" not in spec:
        raise ValueError("the concept file needs a `series` section (depth, branches, pool)")
    if "scene" not in spec["concept"]:
        raise ValueError("series renders every node, so the concept needs a `scene`")
    seed = a.seed if a.seed is not None else spec.get("seed", 0)
    sc = spec["series"]
    depth, branches, pool = sc.get("depth", 2), sc.get("branches", 3), sc["pool"]
    domains, keep = spec.get("domains", {}), spec.get("keep", [])
    fps = a.fps
    root = {"id": "n0", "parent": None, "generation": 0, "concept": spec["concept"], "change": None, "lineage": ["n0"],
            "last_field": None}
    nodes, frontier, findings = [root], [root], []
    counter = 0
    for g in range(1, depth + 1):
        nxt = []
        for parent in frontier:
            options = [i for i, m in enumerate(pool) if m["field"] != parent["last_field"]]
            rng = stream(seed, "series", parent["id"])
            order = rng.shuffle(options)
            made = 0
            for i in order:
                if made >= branches:
                    break
                try:
                    child_concept, change = apply_mutation(parent["concept"], pool[i], rng, domains, keep)
                except ValueError as exc:
                    findings.append(finding("WARN", "mutation-refused", f"{parent['id']}: {exc}"))
                    continue
                counter += 1
                node = {"id": f"n{counter}", "parent": parent["id"], "generation": g, "concept": child_concept, "change": change,
                        "lineage": parent["lineage"] + [f"n{counter}"], "last_field": pool[i]["field"]}
                nodes.append(node)
                nxt.append(node)
                made += 1
        frontier = nxt
    for n in nodes:
        n.update(describe(render_concept(n["concept"]), fps))
    by = {n["id"]: n for n in nodes}
    from _exp_measure import structure_distance
    rows = []
    for n in nodes:
        if n["parent"] is None:
            continue
        s, ap = measure_pair(by[n["parent"]], n)
        nearest = min((structure_distance(n["sig"], o["sig"])["distance"] for o in nodes if o is not n), default=None)
        v = verdict(s, ap, a.structure_tolerance, a.appearance_tolerance)
        rows.append({"id": n["id"], "parent": n["parent"], "generation": n["generation"], "lineage": n["lineage"],
                     "change": n["change"], "structure_distance_from_parent": s["distance"], "parts": s["parts"],
                     "appearance_distance_from_parent": ap, "nearest_other_structure_distance": nearest, "verdict": v,
                     "sequence_sha256": sequence_digest(n["frames"])})
        if v != "changes-the-motion":
            findings.append(finding("WARN", v, f"{n['id']} ({n['change']['field']} {n['change']['op']}) did not change the "
                                    "motion's structure from its parent; it spends a node on a surface"))
    changed = [r for r in rows if r["verdict"] == "changes-the-motion"]
    report = {"tool": TOOL, "operation": "series", "seed": seed, "depth": depth, "branches": branches, "nodes": len(nodes),
              "rows": rows, "share_changing_the_motion": (len(changed) / len(rows)) if rows else None,
              "thresholds": {"structure_tolerance": a.structure_tolerance, "appearance_tolerance": a.appearance_tolerance},
              "findings": findings}
    if a.out_dir:
        written = {}
        for n in nodes:
            written[n["id"]] = len(write_frames(Path(a.out_dir) / n["id"], n["frames"], "f_", a.force))
        write_text(Path(a.out_dir) / "lineage.json", json.dumps(clean({"seed": seed, "nodes": [
            {"id": n["id"], "parent": n["parent"], "generation": n["generation"], "change": n["change"], "concept": n["concept"]}
            for n in nodes]}), indent=2, sort_keys=True) + "\n", a.force)
        report["out_dir"] = str(Path(a.out_dir).resolve())
    if a.sheet:
        idx = pick_indices(len(root["frames"]), 6)
        sheet_rows, labels = [], []
        for n in nodes[:30]:
            sheet_rows.append([n["frames"][i] for i in idx])
            what = "original" if n["change"] is None else f"{n['change']['field']} {n['change']['op']} -> {n['change']['after']}"
            labels.append(f"{n['id']} g{n['generation']} {what}")
        report["sheet"] = write_png(a.sheet, contact_sheet(sheet_rows, labels, [f"{i / fps:.2f}s" for i in idx], cell=(110, 70), left_w=190), a.force)
    report["status"] = overall(findings)
    return report


def cmd_novelty(a):
    spec = load_json(a.input)
    cands = spec.get("candidates")
    if not isinstance(cands, list) or len(cands) < 2:
        raise ValueError("candidates must be a list of at least two {id, features}")
    weights = spec.get("weights", {})
    ranges = {}
    if a.normalise:
        keys = {k for c in cands for k in c.get("features", {})}
        for k in keys:
            vals = [c["features"][k] for c in cands if isinstance(c.get("features", {}).get(k), (int, float)) and not isinstance(c["features"][k], bool)]
            ranges[k] = (max(vals) - min(vals)) if len(vals) >= 2 and max(vals) > min(vals) else 1.0
    rows = []
    for x, y in itertools.combinations(cands, 2):
        keys = set(x.get("features", {})) | set(y.get("features", {}))
        ds = []
        for k in sorted(keys):
            av, bv = x.get("features", {}).get(k), y.get("features", {}).get(k)
            w = float(weights.get(k, 1))
            if isinstance(av, (int, float)) and isinstance(bv, (int, float)) and not isinstance(av, bool) and not isinstance(bv, bool):
                ds.append(w * abs(float(av) - float(bv)) / (ranges.get(k, 1.0) if a.normalise else 1.0))
            else:
                ds.append(w * (0.0 if av == bv else 1.0))
        rows.append({"a": x["id"], "b": y["id"], "distance": math.sqrt(sum(d * d for d in ds))})
    nearest = {c["id"]: min(r["distance"] for r in rows if c["id"] in (r["a"], r["b"])) for c in cands}
    return {"tool": TOOL, "operation": "novelty", "normalised": a.normalise, "pairs": rows, "nearest_distance": nearest,
            "most_isolated": max(nearest, key=nearest.get), "findings": [], "status": "PASS",
            "note": "a spread of authored descriptions; use variant_sheet.py compare on rendered work"}


def cmd_invert(a):
    spec = load_json(a.input)
    out = []
    for c in spec.get("constraints", []):
        typ = c.get("type", "boolean")
        if typ == "boolean":
            inv = not bool(c["value"])
        elif typ == "range":
            inv = {"outside": [c["min"], c["max"]]}
        elif typ == "direction":
            inv = OPPOSITE.get(c["value"], "reverse")
        else:
            inv = f"NOT({c['value']})"
        out.append({"name": c["name"], "original": c["value"], "inversion": inv})
    return {"tool": TOOL, "operation": "invert", "inversions": out, "findings": [], "status": "PASS",
            "note": "each inversion is a prompt for a visible alternative, not a decision"}


def cmd_phases(a):
    spec = load_json(a.input)
    osc_a, osc_b = spec.get("a", {}), spec.get("b", {})
    steps = integer(spec.get("steps", 8), "steps", 2, 720)
    rows = []
    for i in range(steps):
        ph = 360.0 * i / steps
        rows.append({"i": i, "a_phase_deg": ph, "b_phase_deg": (ph + float(osc_b.get("offset_deg", 0))) % 360,
                     "relation": math.cos(math.radians(float(osc_a.get("multiplier", 1)) * ph - float(osc_b.get("multiplier", 1)) * ph))})
    return {"tool": TOOL, "operation": "phases", "samples": rows, "findings": [], "status": "PASS",
            "note": "relation is the cosine of the phase difference between the two oscillators: 1 in step, -1 in opposition"}


# ---------------------------------------------------------------- self-test
def self_test():
    gone = missing("numpy", "PIL")
    if gone:
        return not_run(TOOL, gone)
    ap = build_parser()
    checks = []
    with tempfile.TemporaryDirectory(prefix="exp_mut_") as td:
        root = Path(td)
        base = {"scene": "sketch", "frames": 16, "size": [120, 68], "params": {"fx": 1.0, "fy": 2.0, "ax": 220.0}, "loop": False,
                "direction": "left", "duration": 1.0}

        def spec_file(name, **extra):
            p = root / name
            p.write_text(json.dumps({"concept": base, **extra}), encoding="utf-8")
            return str(p)
        # the earlier tool's operators and its errors
        f = spec_file("m.json", mutations=[{"field": "duration", "op": "multiply", "value": 1.5},
                                           {"field": "direction", "op": "choice", "values": ["left", "right"]},
                                           {"field": "loop", "op": "toggle"}], seed=7)
        r = cmd_mutate(ap.parse_args(["mutate", "--input", f]))
        m = r["mutated"]
        assert m["duration"] == 1.5 and m["direction"] == "right" and m["loop"] is True, m
        assert cmd_mutate(ap.parse_args(["mutate", "--input", f, "--seed", "7"]))["mutated"] == m
        checks.append("multiply, choice and toggle work and are repeatable for a seed; choice moves off the current value")
        for bad, why in (({"field": "nonesuch", "op": "set", "value": 1}, "missing field"),
                         ({"field": "duration", "op": "toggle"}, "toggle on a number")):
            try:
                cmd_mutate(ap.parse_args(["mutate", "--input", spec_file("bad.json", mutations=[bad])]))
            except ValueError:
                pass
            else:
                raise AssertionError(why + " was accepted")
        try:
            cmd_mutate(ap.parse_args(["mutate", "--input", spec_file("keep.json", keep=["frames"], mutations=[{"field": "frames", "op": "set", "value": 8}])]))
        except ValueError:
            pass
        else:
            raise AssertionError("a kept invariant was mutated")
        try:
            cmd_mutate(ap.parse_args(["mutate", "--input", spec_file("dom.json", domains={"params.fx": {"min": 0, "max": 3}},
                                                                    mutations=[{"field": "params.fx", "op": "multiply", "value": 5}])]))
        except ValueError:
            checks.append("a missing field, a wrong-type toggle, a kept invariant and a domain breach are all refused")
        else:
            raise AssertionError("a domain breach was accepted")
        # rendering: a mechanism change vs a surface change
        f = spec_file("r.json", mutations=[{"field": "params.fx", "op": "set", "value": 3.0}])
        r = cmd_mutate(ap.parse_args(["mutate", "--input", f, "--render", "--sheet", str(root / "m.png")]))
        assert r["rendered"]["verdict"] == "changes-the-motion", r["rendered"]
        f = spec_file("c.json", mutations=[{"field": "params.dot_fill", "op": "set", "value": [0.8, 0.1, 0.1]}])
        base["params"]["dot_fill"] = [0.07, 0.07, 0.07]
        f = spec_file("c.json", mutations=[{"field": "params.dot_fill", "op": "set", "value": [0.8, 0.1, 0.1]}])
        r = cmd_mutate(ap.parse_args(["mutate", "--input", f, "--render"]))
        assert r["rendered"]["verdict"] in ("cosmetic", "no-visible-change"), r["rendered"]
        checks.append("a frequency change is read as changing the motion; a dot colour change is read as cosmetic")
        # swap, invert, extreme
        f = spec_file("s.json", domains={"params.ax": {"min": 20, "max": 300}},
                      mutations=[{"field": "params.fx", "op": "swap", "other": "params.fy"}, {"field": "direction", "op": "invert"},
                                 {"field": "params.ax", "op": "extreme", "to": "min"}])
        m = cmd_mutate(ap.parse_args(["mutate", "--input", f]))["mutated"]
        assert m["params"]["fx"] == 2.0 and m["params"]["fy"] == 1.0 and m["direction"] == "right" and m["params"]["ax"] == 20
        checks.append("swap, invert and extreme (to a declared domain end) work")
        # series
        pool = [{"field": "params.fx", "op": "choice", "values": [1.0, 2.0, 3.0]}, {"field": "params.fy", "op": "choice", "values": [1.0, 2.0, 3.0, 4.0]},
                {"field": "params.ax", "op": "multiply", "value": 0.5}, {"field": "params.dot_fill", "op": "set", "value": [0.9, 0.2, 0.2]}]
        f = spec_file("series.json", series={"depth": 2, "branches": 2, "pool": pool}, seed=3)
        r = cmd_series(ap.parse_args(["series", "--input", f, "--out-dir", str(root / "lineage"), "--sheet", str(root / "lineage.png")]))
        assert r["nodes"] == 1 + 2 + 4 and (root / "lineage" / "lineage.json").exists() and (root / "lineage.png").exists(), r["nodes"]
        for row in r["rows"]:
            lin = row["lineage"]
            assert len(lin) == row["generation"] + 1
        again = cmd_series(ap.parse_args(["series", "--input", f, "--out-dir", str(root / "lineage2")]))
        assert [x["sequence_sha256"] for x in again["rows"]] == [x["sequence_sha256"] for x in r["rows"]]
        # no field is mutated twice in a row on one lineage
        by = {x["id"]: x for x in r["rows"]}
        for x in r["rows"]:
            p = by.get(x["parent"])
            if p:
                assert p["change"]["field"] != x["change"]["field"], (p["change"], x["change"])
        checks.append(f"series grows {r['nodes']} nodes, renders each, repeats exactly for a seed, and never repeats a field on a lineage")
        # novelty, invert and phases keep the earlier tools' behaviour
        nf = root / "n.json"
        nf.write_text(json.dumps({"candidates": [{"id": "a", "features": {"x": 0}}, {"id": "b", "features": {"x": 1}},
                                                 {"id": "c", "features": {"x": 5, "kind": "z"}}]}), encoding="utf-8")
        assert cmd_novelty(ap.parse_args(["novelty", "--input", str(nf)]))["most_isolated"] == "c"
        inv = root / "i.json"
        inv.write_text(json.dumps({"constraints": [{"name": "loop", "value": True}, {"name": "range", "type": "range", "value": 1, "min": 0, "max": 2},
                                                   {"name": "dir", "type": "direction", "value": "left"}]}), encoding="utf-8")
        got = cmd_invert(ap.parse_args(["invert", "--input", str(inv)]))["inversions"]
        assert got[0]["inversion"] is False and got[1]["inversion"] == {"outside": [0, 2]} and got[2]["inversion"] == "right"
        ph = root / "p.json"
        ph.write_text(json.dumps({"a": {"multiplier": 1}, "b": {"multiplier": 2, "offset_deg": 90}, "steps": 4}), encoding="utf-8")
        rows = cmd_phases(ap.parse_args(["phases", "--input", str(ph)]))["samples"]
        assert rows[0]["relation"] == 1.0 and abs(rows[2]["relation"] + 1.0) < 1e-9 and rows[1]["b_phase_deg"] == 180.0
        checks.append("novelty, invert and phases give the earlier tools' results")
    return {"tool": TOOL, "status": "PASS", "checks": checks}


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true")
    sp = ap.add_subparsers(dest="cmd")
    for name in ("mutate", "series", "novelty", "invert", "phases"):
        p = sp.add_parser(name)
        p.add_argument("--input", required=True)
        p.add_argument("--output")
        p.add_argument("--force", action="store_true")
        if name in ("mutate", "series"):
            p.add_argument("--seed", type=int)
            p.add_argument("--fps", type=float, default=24.0)
            p.add_argument("--structure-tolerance", type=float, default=0.08)
            p.add_argument("--appearance-tolerance", type=float, default=0.03)
            p.add_argument("--sheet")
        if name == "mutate":
            p.add_argument("--render", action="store_true")
            p.add_argument("--frames-dir")
            p.add_argument("--gif")
        if name == "series":
            p.add_argument("--out-dir")
        if name == "novelty":
            p.add_argument("--normalise", action="store_true")
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.self_test:
        r = self_test()
        emit_json(r)
        return 0 if r["status"] in ("PASS", "NOT RUN") else 1
    if not a.cmd:
        ap.error("choose mutate, series, novelty, invert or phases, or --self-test")
    try:
        if a.cmd in ("mutate", "series"):
            gone = missing("numpy", "PIL")
            if gone and (a.cmd == "series" or a.render):
                emit_json(not_run(TOOL, gone, a.cmd))
                return 0
        report = {"mutate": cmd_mutate, "series": cmd_series, "novelty": cmd_novelty, "invert": cmd_invert, "phases": cmd_phases}[a.cmd](a)
    except (ValueError, FileExistsError, OSError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        emit_json(report, a.output, a.force, sources=[a.input])
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())

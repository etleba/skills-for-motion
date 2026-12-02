#!/usr/bin/env python3
"""Generate forms from rules and choreograph many elements from spatial groups and time phrases.

Subcommands:
  expand       a shape grammar (assets/variation-grammar.schema.json): symbols are rewritten by weighted
               rules whose conditions read depth, size and named context zones (joints, faces, ground,
               background tiers); operations split, repeat, scale, translate and rotate boxes; stopping rules are
               a depth limit, a minimum size and a shape budget. Each shape's random draws come from a stream
               keyed by its path in the derivation, so editing one branch does not reshuffle the others. With
               --family N it expands N consecutive seeds and audits the family: which rule alternatives never
               fired, near-duplicate variants, budget overruns. Writes shapes as JSON and an SVG preview.
  choreograph  elements (scatter output, or a generated grid) are tagged into spatial groups (rows, columns,
               rings, bands by an attribute) and time is cut into phrases; a table assigns a transform to each
               group x phrase pair, with a stagger order inside the group and seeded variation of amplitude and
               offset. Samples every element's track, then checks pairs that come closer than a gap, peak
               concurrency (how many elements move at once, by sweeping starts and ends) and frames where too
               many motions peak together (emergent synchrony).

Usage:
  variation_grammar.py expand --input grammar.json --output shapes.json [--svg preview.svg] [--family 8] [--force]
  variation_grammar.py choreograph --input chor.json --output tracks.json [--force]
  variation_grammar.py --self-test
Pure Python.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _proc_io import emit_json, finding, finite, integer, load_json, overall, stream, write_text  # noqa: E402
from _schema_check import require_valid  # noqa: E402

TOOL = "variation_grammar"


# ---------------------------------------------------------------- grammar expansion
def _range(rng, value, name):
    if isinstance(value, list):
        return rng.uniform(finite(value[0], name), finite(value[1], name))
    return finite(value, name)


def _in_zone(shape, zone):
    zx, zy, zw, zh = zone["rect"]
    cx, cy = shape["x"] + shape["w"] / 2, shape["y"] + shape["h"] / 2
    return zx <= cx <= zx + zw and zy <= cy <= zy + zh


def _allowed(shape, when, zones):
    if not when:
        return True
    if "depth_lt" in when and not shape["depth"] < when["depth_lt"]:
        return False
    if "min_size" in when and min(shape["w"], shape["h"]) < when["min_size"]:
        return False
    if "max_size" in when and max(shape["w"], shape["h"]) > when["max_size"]:
        return False
    for z in when.get("in_zone", []):
        if not _in_zone(shape, zones[z]):
            return False
    for z in when.get("not_in_zone", []):
        if _in_zone(shape, zones[z]):
            return False
    return True


def _apply(op, shape, rng):
    kids = []
    if "split" in op:
        axis, sizes, into = op["split"], [finite(s, "split size", 0) for s in op["sizes"]], op["into"]
        if len(into) != len(sizes) or sum(sizes) <= 0:
            raise ValueError("split needs one symbol per size and a positive total")
        total, offset = sum(sizes), 0.0
        for s, sym in zip(sizes, into):
            part = dict(shape, symbol=sym)
            if axis == "x":
                part["x"], part["w"] = shape["x"] + shape["w"] * offset / total, shape["w"] * s / total
            else:
                part["y"], part["h"] = shape["y"] + shape["h"] * offset / total, shape["h"] * s / total
            offset += s
            if sym:
                kids.append(part)
    elif "repeat" in op:
        axis, size = op["repeat"], finite(op["size"], "repeat size", 1e-9)
        length = shape["w"] if axis == "x" else shape["h"]
        n = max(1, int(round(length / size)))
        for i in range(n):
            part = dict(shape, symbol=op["into"])
            if axis == "x":
                part["x"], part["w"] = shape["x"] + shape["w"] * i / n, shape["w"] / n
            else:
                part["y"], part["h"] = shape["y"] + shape["h"] * i / n, shape["h"] / n
            kids.append(part)
    else:
        part = dict(shape, symbol=op.get("into", shape["symbol"]))
        if "scale" in op:
            sx, sy = _range(rng, op["scale"][0], "scale"), _range(rng, op["scale"][1], "scale")
            cx, cy = shape["x"] + shape["w"] / 2, shape["y"] + shape["h"] / 2
            part["w"], part["h"] = shape["w"] * sx, shape["h"] * sy
            part["x"], part["y"] = cx - part["w"] / 2, cy - part["h"] / 2
        if "translate" in op:
            part["x"] += _range(rng, op["translate"][0], "translate")
            part["y"] += _range(rng, op["translate"][1], "translate")
        if "rotate" in op:
            part["rot"] = shape.get("rot", 0.0) + _range(rng, op["rotate"], "rotate")
        kids.append(part)
    return kids


def expand(spec, seed=None):
    require_valid(spec, "variation-grammar.schema.json")
    seed = integer(spec.get("seed", 0) if seed is None else seed, "seed", 0)
    max_depth = integer(spec.get("max_depth", 6), "max_depth", 1, 64)
    budget = integer(spec.get("max_shapes", 5000), "max_shapes", 1, 1_000_000)
    min_size = finite(spec.get("min_size", 1.0), "min_size", 0)
    zones = {z["name"]: z for z in spec.get("zones", [])}
    rules = spec["rules"]
    fired = {sym: [0] * len(alts) for sym, alts in rules.items()}
    queue = []
    for i, a in enumerate(spec["axiom"]):
        queue.append(dict({"x": 0.0, "y": 0.0, "w": 1.0, "h": 1.0, "rot": 0.0}, **a, depth=0, path=str(i)))
    out, overran, blocked = [], False, 0
    while queue:
        shape = queue.pop(0)
        alts = rules.get(shape["symbol"])
        terminal = (alts is None or shape["depth"] >= max_depth or min(shape["w"], shape["h"]) < min_size)
        if not terminal:
            rng = stream(seed, "shape", shape["path"])
            ok = [(k, alt) for k, alt in enumerate(alts) if _allowed(shape, alt.get("when"), zones)]
            if not ok:
                blocked += 1
                terminal = True
            else:
                total = sum(finite(alt.get("weight", 1), "weight", 0) for _, alt in ok)
                u, acc, choice = rng.random() * total, 0.0, ok[-1]
                for k, alt in ok:
                    acc += finite(alt.get("weight", 1), "weight", 0)
                    if u < acc:
                        choice = (k, alt)
                        break
                fired[shape["symbol"]][choice[0]] += 1
                kids = [shape]
                for op in choice[1]["ops"]:
                    nxt = []
                    for kid in kids:
                        nxt.extend(_apply(op, kid, rng))
                    kids = nxt
                for j, kid in enumerate(kids):
                    kid.update(depth=shape["depth"] + 1, path=f"{shape['path']}/{j}")
                    queue.append(kid)
                if len(out) + len(queue) > budget:
                    overran = True
                    queue = queue[:max(0, budget - len(out))]
                continue
        if terminal and shape["symbol"] != "":
            out.append({"id": shape["path"], "symbol": shape["symbol"], "x": shape["x"], "y": shape["y"],
                        "w": shape["w"], "h": shape["h"], "rot": shape.get("rot", 0.0), "depth": shape["depth"]})
    counts = {}
    for s in out:
        counts[s["symbol"]] = counts.get(s["symbol"], 0) + 1
    findings = []
    if overran:
        findings.append(finding("WARN", "budget-reached", "the grammar hit max_shapes: growth is unbounded for this "
                                "seed; add a depth or size stop", max_shapes=budget))
    if blocked:
        findings.append(finding("WARN", "no-rule-allowed", "some shapes had rules but none allowed in their context, "
                                "so they stopped where they were; add a fallback alternative", shapes=blocked))
    return {"seed": seed, "shapes": out, "counts": counts, "fired": fired, "findings": findings}


def svg_preview(shapes, width, height):
    palette = ["#f2c14e", "#5eb0e6", "#e66e78", "#96d28c", "#be96e6", "#e6a05e", "#9aa3ad"]
    symbols = sorted({s["symbol"] for s in shapes})
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
             f'height="{height}"><rect width="100%" height="100%" fill="#16181d"/>']
    for s in shapes:
        cx, cy = s["x"] + s["w"] / 2, s["y"] + s["h"] / 2
        colour = palette[symbols.index(s["symbol"]) % len(palette)]
        parts.append(f'<rect x="{s["x"]:.2f}" y="{s["y"]:.2f}" width="{s["w"]:.2f}" height="{s["h"]:.2f}" '
                     f'fill="{colour}" fill-opacity="0.75" stroke="#000" stroke-width="0.5" '
                     f'transform="rotate({s["rot"]:.2f} {cx:.2f} {cy:.2f})"><title>{s["id"]} {s["symbol"]}</title></rect>')
    parts.append("</svg>\n")
    return "".join(parts)


def family_audit(spec, base_seed, n):
    variants = [expand(spec, base_seed + k) for k in range(n)]
    never = []
    for sym, alts in spec["rules"].items():
        for k in range(len(alts)):
            if not any(v["fired"][sym][k] for v in variants):
                never.append(f"{sym}[{k}]")
    sigs = []
    for v in variants:
        sigs.append(sorted((s["symbol"], round(s["x"], 1), round(s["y"], 1), round(s["w"], 1), round(s["h"], 1))
                           for s in v["shapes"]))
    dupes = [[base_seed + i, base_seed + j] for i in range(n) for j in range(i + 1, n) if sigs[i] == sigs[j]]
    counts = [len(v["shapes"]) for v in variants]
    findings = []
    if never:
        findings.append(finding("WARN", "unused-alternatives", "these rule alternatives never fired across the "
                                "family; their conditions may never hold", alternatives=never))
    if dupes:
        findings.append(finding("WARN", "duplicate-variants", "different seeds produced identical results: the "
                                "grammar has too few real choices", pairs=dupes[:20]))
    return {"seeds": [base_seed, base_seed + n - 1], "shape_counts": counts, "never_fired": never,
            "identical_pairs": dupes, "findings": findings}


def cmd_expand(args):
    spec = load_json(args.input)
    result = expand(spec)
    findings = list(result["findings"])
    report = {"tool": TOOL, "operation": "expand", "seed": result["seed"], "shapes": result["shapes"],
              "counts": result["counts"], "rule_alternatives_fired": result["fired"]}
    if args.family:
        audit = family_audit(spec, result["seed"], integer(args.family, "family", 2, 512))
        findings += audit.pop("findings")
        report["family"] = audit
    if args.svg:
        xs = [s["x"] + s["w"] for s in result["shapes"]] or [1]
        ys = [s["y"] + s["h"] for s in result["shapes"]] or [1]
        report["svg"] = write_text(args.svg, svg_preview(result["shapes"], math.ceil(max(xs)), math.ceil(max(ys))),
                                   args.force, [args.input])
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- choreography
def tag_groups(elements, rule):
    by = rule.get("by", "column")
    count = integer(rule.get("count", 4), "groups.count", 1, 1000)
    if by in ("column", "row", "attribute"):
        key = {"column": "x", "row": "y"}.get(by, rule.get("attribute"))
        vals = [finite(e[key], key) for e in elements]
    elif by == "ring":
        cx, cy = finite(rule["centre"][0], "centre"), finite(rule["centre"][1], "centre")
        vals = [math.hypot(e["x"] - cx, e["y"] - cy) for e in elements]
    else:
        raise ValueError("groups.by must be column, row, ring or attribute")
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1.0
    return [min(count - 1, int((v - lo) / span * count)) for v in vals]


def ease_value(u, ease):
    from curve_sampler import css_value
    u = min(max(u, 0.0), 1.0)
    if ease == "linear":
        return u
    return css_value(u, *ease)


def choreograph(spec):
    elements = spec.get("elements")
    if not elements and "grid" in spec:
        cols = integer(spec["grid"]["cols"], "cols", 1, 1000)
        rows = integer(spec["grid"]["rows"], "rows", 1, 1000)
        gap = finite(spec["grid"].get("gap", 40), "gap", 1e-6)
        elements = [{"id": f"g{r}_{c}", "x": c * gap, "y": r * gap} for r in range(rows) for c in range(cols)]
    if not isinstance(elements, list) or not elements:
        raise ValueError("give elements [{id, x, y}] or a grid {cols, rows, gap}")
    elements = [e for e in elements if not e.get("removed")]
    groups = tag_groups(elements, spec.get("groups", {}))
    phrases = spec.get("phrases")
    if not isinstance(phrases, list) or not phrases:
        raise ValueError("phrases must list {name, start, duration}")
    pmap = {p["name"]: (finite(p["start"], "phrase start", 0), finite(p["duration"], "phrase duration", 1e-9)) for p in phrases}
    seed = integer(spec.get("seed", 0), "seed", 0)
    fps = finite(spec.get("fps", 30), "fps", 1, 1000)
    events = []                                           # (element index, prop, t0, t1, from, to, ease)
    for a in spec.get("assign", []):
        if a["phrase"] not in pmap:
            raise ValueError(f"unknown phrase {a['phrase']}")
        t0, dur = pmap[a["phrase"]]
        members = [i for i, g in enumerate(groups) if g in a.get("groups", list(set(groups)))]
        order = a.get("order", "x")
        if order == "x":
            members.sort(key=lambda i: (elements[i]["x"], elements[i]["y"]))
        elif order == "y":
            members.sort(key=lambda i: (elements[i]["y"], elements[i]["x"]))
        elif isinstance(order, list):
            members.sort(key=lambda i: math.hypot(elements[i]["x"] - order[0], elements[i]["y"] - order[1]))
        step = finite(a.get("stagger", 0.0), "stagger", 0)
        cap = finite(a.get("max_total_stagger", dur), "max_total_stagger", 0)
        if step * max(0, len(members) - 1) > cap and len(members) > 1:
            step = cap / (len(members) - 1)
        ease = a.get("ease", "linear")
        for rank, i in enumerate(members):
            rng = stream(seed, "assign", a["phrase"], a["prop"], elements[i].get("id", i))
            amp_j = finite(a.get("amplitude_jitter", 0.0), "amplitude_jitter", 0)
            off_j = finite(a.get("offset_jitter", 0.0), "offset_jitter", 0)
            to = finite(a["to"], "to") * (1 + rng.uniform(-amp_j, amp_j))
            start = t0 + rank * step + rng.uniform(0, off_j)
            events.append((i, a["prop"], start, start + finite(a.get("duration", dur), "duration", 1e-9),
                           finite(a.get("from", 0.0), "from"), to, ease))
    if not events:
        raise ValueError("assign produced no events")
    end = max(e[3] for e in events)
    frames = int(math.ceil(end * fps)) + 1
    tracks = [{"id": e.get("id", str(k)), "group": g, "dx": [0.0] * frames, "dy": [0.0] * frames,
               "rot": [0.0] * frames, "scale": [1.0] * frames, "opacity": [1.0] * frames}
              for k, (e, g) in enumerate(zip(elements, groups))]
    speed_peaks = [0] * frames
    for (i, prop, s, f, v0, v1, ease) in events:
        if prop not in ("dx", "dy", "rot", "scale", "opacity"):
            raise ValueError("prop must be dx, dy, rot, scale or opacity")
        prev = None
        best, best_frame = -1.0, None
        for k in range(frames):
            t = k / fps
            u = (t - s) / (f - s)
            if u < 0:
                continue
            val = v0 + (v1 - v0) * ease_value(u, ease)
            base = 1.0 if prop in ("scale", "opacity") else 0.0
            tracks[i][prop][k] = tracks[i][prop][k] - base + val if prop not in ("scale", "opacity") else val
            if prev is not None and u <= 1:
                sp = abs(val - prev)
                if sp > best:
                    best, best_frame = sp, k
            prev = val
        if best_frame is not None:
            speed_peaks[best_frame] += 1
    findings = []
    gap = finite(spec.get("min_gap", 0), "min_gap", 0)
    clashes = []
    if gap > 0:
        for k in range(0, frames, max(1, frames // 120)):
            pos = [(e["x"] + t["dx"][k], e["y"] + t["dy"][k]) for e, t in zip(elements, tracks)]
            for a in range(len(pos)):
                for b in range(a + 1, len(pos)):
                    if math.hypot(pos[a][0] - pos[b][0], pos[a][1] - pos[b][1]) < gap:
                        clashes.append([tracks[a]["id"], tracks[b]["id"], round(k / fps, 4)])
        if clashes:
            findings.append(finding("WARN", "collisions", "elements come closer than min_gap", count=len(clashes),
                                    first=clashes[:10]))
    sweep = sorted([(e[2], 1) for e in events] + [(e[3], -1) for e in events], key=lambda r: (r[0], r[1]))
    active, peak, peak_t = 0, 0, 0.0
    for t, d in sweep:
        active += d
        if active > peak:
            peak, peak_t = active, t
    limit = integer(spec.get("synchrony_limit", max(3, len(elements) // 3)), "synchrony_limit", 1)
    sync_frames = [round(k / fps, 4) for k, c in enumerate(speed_peaks) if c > limit]
    if sync_frames:
        findings.append(finding("WARN", "emergent-synchrony", "many elements reach their fastest moment on the same "
                                "frame; the group will read as one pulse; add offset jitter or change the stagger "
                                "order", frames=sync_frames[:20], limit=limit))
    return {"tool": TOOL, "operation": "choreograph", "fps": fps, "frames": frames, "elements": len(elements),
            "groups": sorted(set(groups)), "events": len(events), "peak_concurrent_motions": peak,
            "peak_at_s": peak_t, "tracks": tracks, "findings": findings, "status": overall(findings)}


def self_test():
    grammar = {"seed": 4, "max_depth": 4, "min_size": 4,
               "axiom": [{"symbol": "Facade", "x": 0, "y": 0, "w": 200, "h": 300}],
               "zones": [{"name": "ground", "rect": [0, 240, 200, 60]}],
               "rules": {
                   "Facade": [{"ops": [{"split": "y", "sizes": [1, 4, 1], "into": ["Cap", "Floors", "Ground"]}]}],
                   "Floors": [{"ops": [{"repeat": "y", "size": 50, "into": "Floor"}]}],
                   "Floor": [{"weight": 3, "ops": [{"repeat": "x", "size": 40, "into": "Window"}]},
                             {"weight": 1, "when": {"in_zone": ["ground"]}, "ops": [{"split": "x", "sizes": [1], "into": ["Door"]}]}],
                   "Window": [{"ops": [{"scale": [[0.5, 0.7], [0.5, 0.8]], "into": "Pane"}]}],
                   "Ground": [{"when": {"in_zone": ["ground"]}, "ops": [{"split": "x", "sizes": [2, 1, 2], "into": ["Wall", "Door", "Wall"]}]}]}}
    a = expand(grammar)
    b = expand(grammar)
    assert a["shapes"] == b["shapes"] and a["counts"]["Pane"] == 20 and a["counts"]["Door"] == 1
    fam = family_audit(grammar, 4, 4)
    assert "Floor[1]" in fam["never_fired"]               # the ground-only alternative never sees the ground zone
    runaway = {"max_shapes": 50, "axiom": [{"symbol": "A", "w": 1000, "h": 1000}],
               "rules": {"A": [{"ops": [{"split": "x", "sizes": [1, 1], "into": ["A", "A"]}]}]}, "max_depth": 30}
    assert any(f["code"] == "budget-reached" for f in expand(runaway)["findings"])
    chor = choreograph({"grid": {"cols": 6, "rows": 4, "gap": 30}, "fps": 30, "seed": 1,
                        "groups": {"by": "column", "count": 3},
                        "phrases": [{"name": "rise", "start": 0, "duration": 0.6}, {"name": "fall", "start": 0.8, "duration": 0.6}],
                        "assign": [{"phrase": "rise", "groups": [0, 2], "prop": "dy", "to": -20, "stagger": 0.05,
                                    "ease": [0.3, 0, 0.2, 1]},
                                   {"phrase": "fall", "prop": "dy", "from": 0, "to": 12}],
                        "min_gap": 12, "synchrony_limit": 6})
    codes = {f["code"] for f in chor["findings"]}
    # the staggered rise (16 elements, step capped to 0.04 s) still overlaps the fall phrase: 10 + 24 at 0.8 s
    assert "emergent-synchrony" in codes and chor["peak_concurrent_motions"] == 34 and chor["peak_at_s"] == 0.8
    return {"tool": TOOL, "status": "PASS", "checks": {"panes": a["counts"]["Pane"],
                                                       "peak_concurrent": chor["peak_concurrent_motions"]}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in checks")
    sub = parser.add_subparsers(dest="command")
    p = sub.add_parser("expand")
    p.add_argument("--input", required=True)
    p.add_argument("--output")
    p.add_argument("--svg", help="SVG preview path")
    p.add_argument("--family", type=int, help="also expand this many consecutive seeds and audit the family")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("choreograph")
    p.add_argument("--input", required=True)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.self_test:
            emit_json(self_test())
            return 0
        if not args.command:
            parser.error("choose expand or choreograph, or --self-test")
        report = cmd_expand(args) if args.command == "expand" else choreograph(load_json(args.input))
        emit_json(report, args.output, args.force, [args.input])
        return 1 if report.get("status") == "FAIL" else 0
    except (ValueError, OSError, KeyError, AssertionError) as exc:
        emit_json({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

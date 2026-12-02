#!/usr/bin/env python3
"""Place, classify and switch instances reproducibly: derived seeds, density-driven scatter with stable
identities, background classes checked around a focal subject, and level-of-detail switching with
hysteresis.

Subcommands:
  seeds     per-variant seeds from a master seed: SHA-256 of "master::id", first 32 bits as seed32 (the same
            derivation the earlier seed manifest used, so old seeds still reproduce). Rejects empty and
            duplicate ids.
  scatter   instances over a canvas from a JSON spec (assets/scatter-spec.schema.json): density from a constant
            or a grey mask, clustering bumps, exclusion shapes and masks, an allow mask with a value range
            (height, slope, wetness), a minimum spacing, focal areas kept clear or sparse, scale and rotation
            ranges, weighted prototypes, and local overrides by id. Each grid cell draws from its own seeded
            stream, so editing one region leaves instances elsewhere where they were. Writes instance JSON,
            a preview PNG, and the nested sparse subset for comparison.
  classes   give scattered instances a few silhouette or motion classes with per-class phase rhythm, report
            how many of the focal subject's nearest neighbours share its class (and reassign them if asked),
            and measure phase synchrony per class (mean resultant length: 0 spread, 1 in step).
  lod       per-instance projected size over frames to levels, with separate switch-in and switch-out
            thresholds and a minimum dwell; reports switches and pops with and without hysteresis.

Usage:
  seeded_instancing.py seeds --input variants.json            {"master_seed": 42, "variants": ["a", "b"]}
  seeded_instancing.py scatter --input spec.json --output instances.json [--preview p.png] [--force]
  seeded_instancing.py classes --input classes.json --output classed.json [--preview p.png] [--force]
  seeded_instancing.py lod --input lod.json [--output r.json]
  seeded_instancing.py --self-test
Scatter and previews need numpy and Pillow; seeds and lod need only Python.
"""
from __future__ import annotations

import argparse
import hashlib
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _proc_io import (Rng, emit_json, finding, finite, hash_u64, integer, load_json, missing, not_run,  # noqa: E402
                      overall, read_image, grey_of, stream, write_bytes)
from _schema_check import require_valid  # noqa: E402

TOOL = "seeded_instancing"


# ---------------------------------------------------------------- seeds
def derive_seeds(spec):
    master = str(spec.get("master_seed", 0))
    variants = spec.get("variants", [])
    if not isinstance(variants, list) or not variants:
        raise ValueError("variants must be a non-empty list")
    rows, seen, findings = [], set(), []
    for v in variants:
        ident = str(v.get("id") if isinstance(v, dict) else v).strip()
        if not ident:
            raise ValueError("variant ids must not be empty")
        if ident in seen:
            raise ValueError(f"duplicate variant id {ident!r}: two variants would share a seed")
        seen.add(ident)
        digest = hashlib.sha256((master + "::" + ident).encode()).hexdigest()
        rows.append({"id": ident, "seed32": int(digest[:8], 16), "sha256": digest})
    return {"tool": TOOL, "operation": "seeds", "status": overall(findings), "master_seed": master, "variants": rows,
            "findings": findings,
            "note": "a seed reproduces a variant only with the same generator and the same order of draws; "
                    "record the tool and version beside it"}


# ---------------------------------------------------------------- scatter
def _mask(path, size):
    arr, _ = read_image(path)
    grey = grey_of(arr)
    if grey.shape != (size[1], size[0]):
        raise ValueError(f"{path} is {grey.shape[1]}x{grey.shape[0]}, the canvas is {size[0]}x{size[1]}")
    return grey


def _sample(grid, x, y):
    if grid is None:
        return 1.0
    h, w = grid.shape
    return float(grid[min(h - 1, max(0, int(y))), min(w - 1, max(0, int(x)))])


def _inside(shape, x, y):
    if "circle" in shape:
        cx, cy, r = shape["circle"]
        return (x - cx) ** 2 + (y - cy) ** 2 <= r * r
    if "rect" in shape:
        rx, ry, rw, rh = shape["rect"]
        return rx <= x <= rx + rw and ry <= y <= ry + rh
    if "polygon" in shape:
        pts, inside = shape["polygon"], False
        for (ax, ay), (bx, by) in zip(pts, pts[1:] + pts[:1]):
            if (ay > y) != (by > y) and x < (bx - ax) * (y - ay) / (by - ay) + ax:
                inside = not inside
        return inside
    raise ValueError("exclusion shapes are circle [x,y,r], rect [x,y,w,h] or polygon [[x,y],...]")


def _draw(rng, spec_range, name):
    if spec_range is None:
        return None
    lo, hi = finite(spec_range[0], name), finite(spec_range[1], name)
    return rng.uniform(lo, hi)


def scatter(spec, base_dir="."):
    require_valid(spec, "scatter-spec.schema.json")
    import numpy as np
    w, h = integer(spec["canvas"][0], "canvas width", 1), integer(spec["canvas"][1], "canvas height", 1)
    seed = integer(spec.get("seed", 0), "seed", 0)
    count = integer(spec["count"], "count", 1, 1_000_000)
    min_d = finite(spec.get("min_distance", 0), "min_distance", 0)
    base = Path(base_dir)
    density = None
    if "density_mask" in spec:
        density = _mask(base / spec["density_mask"], (w, h)) ** finite(spec.get("density_gamma", 1.0), "density_gamma", 0.01)
    else:
        density = np.ones((h, w))
    for i, cl in enumerate(spec.get("clusters", [])):
        rng = stream(seed, "clusters", i)
        yy, xx = np.mgrid[0:h, 0:w]
        bumps = np.zeros((h, w))
        for _ in range(integer(cl.get("count", 3), "clusters.count", 1, 1000)):
            cx, cy = rng.uniform(0, w), rng.uniform(0, h)
            r = finite(cl.get("radius", min(w, h) / 8), "clusters.radius", 1e-6)
            bumps += np.exp(-((xx - cx) ** 2 + (yy - cy) ** 2) / (2 * r * r))
        density = density * (1 + finite(cl.get("strength", 2.0), "clusters.strength", 0) * bumps)
    excl_mask = _mask(base / spec["exclusion_mask"], (w, h)) if "exclusion_mask" in spec else None
    allow = None
    if "allow" in spec:
        allow = _mask(base / spec["allow"]["mask"], (w, h))
        lo, hi = finite(spec["allow"].get("min", 0), "allow.min"), finite(spec["allow"].get("max", 1), "allow.max")
        density = density * ((allow >= lo) & (allow <= hi))
    for f in spec.get("focal", []):
        yy, xx = np.mgrid[0:h, 0:w]
        inside = (xx - f["x"]) ** 2 + (yy - f["y"]) ** 2 <= f["radius"] ** 2
        density = np.where(inside, density * (0.0 if f.get("keep", "clear") == "clear" else
                                              finite(f.get("factor", 0.25), "focal.factor", 0, 1)), density)
    total = float(density.sum())
    if total <= 0:
        raise ValueError("density is zero everywhere after exclusions and allow ranges")
    cell = max(16.0, 2 * min_d)
    nx, ny = int(math.ceil(w / cell)), int(math.ceil(h / cell))
    accepted, grid_index = [], {}
    shapes = spec.get("exclusions", [])
    protos = spec.get("prototypes", [{"name": "default", "weight": 1}])
    weights = [finite(p.get("weight", 1), "prototype weight", 0) for p in protos]
    rejected = {"exclusion": 0, "spacing": 0, "density": 0}
    for cy in range(ny):
        for cx in range(nx):
            x0, y0, x1, y1 = cx * cell, cy * cell, min(w, (cx + 1) * cell), min(h, (cy + 1) * cell)
            sub = density[int(y0):int(math.ceil(y1)), int(x0):int(math.ceil(x1))]
            peak = float(sub.max()) if sub.size else 0.0
            expected = count * float(sub.sum()) / total
            rng = stream(seed, "cell", cx, cy)
            quota = int(expected) + (1 if rng.random() < expected - int(expected) else 0)
            made, attempts = 0, 0
            while made < quota and attempts < 30 * max(1, quota):
                attempts += 1
                x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
                accept_p = _sample(density, x, y) / peak if peak > 0 else 0
                u = rng.random()
                if u >= accept_p:
                    rejected["density"] += 1
                    continue
                if any(_inside(s, x, y) for s in shapes) or (excl_mask is not None and _sample(excl_mask, x, y) >= 0.5):
                    rejected["exclusion"] += 1
                    continue
                if min_d > 0:
                    gx, gy = int(x // cell), int(y // cell)
                    clash = False
                    for j in grid_index.get((gx, gy), []) + [k for ox in (-1, 0, 1) for oy in (-1, 0, 1)
                                                            if (ox, oy) != (0, 0) for k in grid_index.get((gx + ox, gy + oy), [])]:
                        if (accepted[j]["x"] - x) ** 2 + (accepted[j]["y"] - y) ** 2 < min_d * min_d:
                            clash = True
                            break
                    if clash:
                        rejected["spacing"] += 1
                        continue
                ident = f"c{cx}_{cy}_{made}"
                pick = rng.random() * sum(weights)
                proto = next(p["name"] for p, wt in zip(protos, [sum(weights[:i + 1]) for i in range(len(weights))])
                             if pick < wt)
                inst = {"id": ident, "x": x, "y": y, "prototype": proto,
                        "scale": _draw(rng, spec.get("scale_range", [1, 1]), "scale_range"),
                        "rotation_deg": _draw(rng, spec.get("rotation_range", [0, 0]), "rotation_range"),
                        "variant_seed": hash_u64(seed, ident) & 0xFFFFFFFF}
                grid_index.setdefault((int(x // cell), int(y // cell)), []).append(len(accepted))
                accepted.append(inst)
                made += 1
    by_id = {inst["id"]: inst for inst in accepted}
    findings, unknown = [], []
    for o in spec.get("overrides", []):
        target = by_id.get(o["id"])
        if target is None:
            unknown.append(o["id"])
            continue
        if o.get("remove"):
            target["removed"] = True
        for key in ("x", "y", "scale", "rotation_deg", "prototype"):
            if key in o:
                target[key] = o[key]
        target["overridden"] = True
    if unknown:
        findings.append(finding("WARN", "override-unknown-id", "overrides name ids that the scatter did not make; "
                                "the scatter changed under them (seed, count, density or spacing)", ids=unknown[:20]))
    live = [i for i in accepted if not i.get("removed")]
    fraction = finite(spec.get("sparse_fraction", 0.35), "sparse_fraction", 0, 1)
    sparse = [i["id"] for i in live if (hash_u64("sparse", seed, i["id"]) >> 11) / 2 ** 53 < fraction]
    if len(live) < 0.9 * count:
        findings.append(finding("WARN", "under-filled", "fewer instances than asked: the spacing, exclusions or "
                                "density leave too little room", asked=count, placed=len(live)))
    nn = []
    if len(live) > 1:
        pts = np.array([[i["x"], i["y"]] for i in live])
        for k, p in enumerate(pts):
            d = np.hypot(*(pts - p).T)
            d[k] = np.inf
            nn.append(float(d.min()))
    report = {"tool": TOOL, "operation": "scatter", "canvas": [w, h], "seed": seed, "asked": count,
              "placed": len(live), "rejected": rejected, "instances": accepted, "sparse_subset": sparse,
              "nearest_neighbour": {"min": min(nn), "mean": sum(nn) / len(nn)} if nn else None,
              "cell_size": cell, "findings": findings, "status": overall(findings),
              "note": "ids are cell_row_index; an edit in one region leaves other cells' instances unchanged "
                      "unless spacing pushes across a cell edge"}
    return report, density


def preview(instances, size, path, force, density=None, classes=None, focal=(), sources=()):
    import io
    import numpy as np
    from PIL import Image, ImageDraw
    w, h = size
    if density is not None:
        d = density / max(float(density.max()), 1e-12)
        bg = (np.stack([d, d, d], -1) * 60 + 20).astype(np.uint8)
        image = Image.fromarray(bg)
    else:
        image = Image.new("RGB", (w, h), (20, 20, 24))
    draw = ImageDraw.Draw(image)
    palette = [(242, 193, 78), (94, 176, 230), (230, 110, 120), (150, 210, 140), (190, 150, 230)]
    names = sorted({i.get("class", "") for i in instances})
    for inst in instances:
        if inst.get("removed"):
            continue
        r = 2.5 * (inst.get("scale") or 1)
        colour = palette[names.index(inst.get("class", "")) % len(palette)] if classes else (242, 193, 78)
        draw.ellipse([inst["x"] - r, inst["y"] - r, inst["x"] + r, inst["y"] + r], fill=colour)
    for f in focal:
        draw.ellipse([f["x"] - f["radius"], f["y"] - f["radius"], f["x"] + f["radius"], f["y"] + f["radius"]],
                     outline=(255, 255, 255))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return write_bytes(path, buffer.getvalue(), force, sources)


# ---------------------------------------------------------------- classes
def classify(spec):
    instances = spec.get("instances")
    classes = spec.get("classes")
    if not isinstance(instances, list) or not instances:
        raise ValueError("instances must be a non-empty list (the scatter output)")
    if not isinstance(classes, list) or not 2 <= len(classes) <= 8:
        raise ValueError("give between two and eight classes; a background needs few, readable classes")
    seed = integer(spec.get("seed", 0), "seed", 0)
    weights = [finite(c.get("weight", 1), "class weight", 0) for c in classes]
    live = [i for i in instances if not i.get("removed")]
    for inst in live:
        u = (hash_u64("class", seed, inst["id"]) >> 11) / 2 ** 53 * sum(weights)
        acc = 0.0
        for c, wt in zip(classes, weights):
            acc += wt
            if u < acc:
                inst["class"] = c["name"]
                break
        cls = next(c for c in classes if c["name"] == inst["class"])
        rhythm = cls.get("phase_rhythm", "spread")
        if rhythm == "spread":
            inst["phase_cycles"] = (hash_u64("phase", seed, inst["id"]) >> 11) / 2 ** 53
        elif rhythm == "wave":
            k = finite(cls.get("wave_cycles_per_px", 0.004), "wave_cycles_per_px")
            inst["phase_cycles"] = (inst["x"] * k) % 1.0
        elif rhythm == "unison":
            inst["phase_cycles"] = 0.0
        else:
            raise ValueError("phase_rhythm must be spread, wave or unison")
        inst["frequency_hz"] = cls.get("frequency_hz")
    findings = []
    sync = {}
    for c in classes:
        phases = [i["phase_cycles"] for i in live if i["class"] == c["name"]]
        if phases:
            sx = sum(math.cos(2 * math.pi * p) for p in phases) / len(phases)
            sy = sum(math.sin(2 * math.pi * p) for p in phases) / len(phases)
            r = math.hypot(sx, sy)
            sync[c["name"]] = {"members": len(phases), "phase_synchrony": r}
            if r > 0.6 and len(phases) > 4 and c.get("phase_rhythm", "spread") != "unison":
                findings.append(finding("WARN", "emergent-synchrony", f"class {c['name']} moves nearly in step; "
                                        "background members will pulse together", synchrony=r))
    report = {"tool": TOOL, "operation": "classes", "classes": sync, "instances": instances}
    focal = spec.get("focal_subject")
    if focal:
        k = integer(focal.get("neighbours", 6), "neighbours", 1, 64)
        fx, fy, fclass = finite(focal["x"], "focal.x"), finite(focal["y"], "focal.y"), focal.get("class")
        near = sorted(live, key=lambda i: (i["x"] - fx) ** 2 + (i["y"] - fy) ** 2)[:k]
        same = [i["id"] for i in near if i["class"] == fclass]
        report["focal"] = {"class": fclass, "nearest": [i["id"] for i in near], "same_class_flankers": same,
                           "share": len(same) / len(near) if near else 0.0}
        limit = finite(focal.get("max_same_share", 0.34), "max_same_share", 0, 1)
        if near and len(same) / len(near) > limit:
            if focal.get("reassign"):
                others = [c["name"] for c in classes if c["name"] != fclass]
                for j, ident in enumerate(same):
                    inst = next(i for i in live if i["id"] == ident)
                    inst["class"] = others[j % len(others)]
                    inst["reassigned"] = True
                report["focal"]["reassigned"] = same
                findings.append(finding("PASS", "flankers-reassigned", "flankers sharing the focal subject's class "
                                        "were moved to other classes", count=len(same)))
            else:
                findings.append(finding("WARN", "similar-flankers", "the focal subject is surrounded by its own "
                                        "class and will not separate; change the flankers' class or spacing, or "
                                        "pass reassign", share=len(same) / len(near)))
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- lod
def lod_switch(spec):
    levels = spec.get("levels")
    if not isinstance(levels, list) or len(levels) < 2:
        raise ValueError("levels must list at least two levels, finest first, each with enter_px and exit_px")
    rows = []
    for i, lv in enumerate(levels[:-1]):
        enter, exit_ = finite(lv["enter_px"], "enter_px", 0), finite(lv["exit_px"], "exit_px", 0)
        if exit_ > enter:
            raise ValueError(f"level {i}: exit_px must not exceed enter_px (the gap is the hysteresis band)")
        rows.append((enter, exit_))
    dwell = integer(spec.get("min_dwell_frames", 0), "min_dwell_frames", 0)
    series = spec.get("series")
    if not isinstance(series, dict) or not series:
        raise ValueError("series must map instance ids to per-frame projected sizes in pixels")

    def run(values, hysteresis):
        level = len(levels) - 1
        for i, (enter, exit_) in enumerate(rows):
            if values[0] >= enter:
                level = i
                break
        out, held, switches = [level], 0, 0
        for v in values[1:]:
            new = level
            if hysteresis:
                if level > 0 and v >= rows[level - 1][0]:
                    new = level - 1                         # finer only above its enter size
                elif level < len(rows) and v < rows[level][1]:
                    new = level + 1                         # coarser only below this level's exit size
            else:
                new = next((i for i, (enter, _) in enumerate(rows) if v >= enter), len(levels) - 1)
            held += 1
            if new != level and (not hysteresis or held >= dwell):
                level, held, switches = new, 0, switches + 1
            out.append(level)
        pops = sum(1 for a, b, c in zip(out, out[1:], out[2:]) if a != b and b != c)
        return out, switches, pops

    report_rows, findings = {}, []
    for ident, values in series.items():
        vals = [finite(v, f"series.{ident}") for v in values]
        lv, sw, pops = run(vals, True)
        plain, sw0, pops0 = run(vals, False)
        report_rows[ident] = {"levels": lv, "switches": sw, "flip_backs": pops, "without_hysteresis":
                              {"switches": sw0, "flip_backs": pops0}}
        if pops:
            findings.append(finding("WARN", "lod-flip-back", f"{ident}: the level flips and returns within two "
                                    "frames; widen the band or raise min_dwell_frames", flips=pops))
    return {"tool": TOOL, "operation": "lod", "min_dwell_frames": dwell, "instances": report_rows,
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- self-test
def self_test():
    seeds = derive_seeds({"master_seed": 42, "variants": ["a", "b", "c"]})
    assert seeds["variants"][0]["seed32"] == int(hashlib.sha256(b"42::a").hexdigest()[:8], 16)
    try:
        derive_seeds({"master_seed": 1, "variants": ["a", "a"]})
        raise AssertionError("duplicate ids accepted")
    except ValueError:
        pass
    assert [Rng(5).next_u64() for _ in range(1)] == [Rng(5).next_u64()]
    checks = {"seed_a": seeds["variants"][0]["seed32"]}
    lod = lod_switch({"levels": [{"enter_px": 64, "exit_px": 48}, {"enter_px": 16, "exit_px": 12}, {}],
                      "min_dwell_frames": 2, "series": {"rock": [70, 62, 66, 60, 63, 59, 65, 40, 30, 20]}})
    row = lod["instances"]["rock"]
    assert row["without_hysteresis"]["flip_backs"] > row["flip_backs"] == 0
    checks["lod_switches"] = [row["switches"], row["without_hysteresis"]["switches"]]
    gone = missing("numpy", "PIL")
    if gone:
        return {"tool": TOOL, "status": "PASS", "checks": checks, "not_run": gone}
    spec = {"canvas": [320, 200], "seed": 9, "count": 120, "min_distance": 9, "scale_range": [0.6, 1.4],
            "rotation_range": [-30, 30], "exclusions": [{"rect": [0, 0, 60, 60]}],
            "focal": [{"x": 200, "y": 100, "radius": 30, "keep": "clear"}],
            "prototypes": [{"name": "rock", "weight": 3}, {"name": "tuft", "weight": 1}],
            "overrides": [{"id": "nonexistent", "remove": True}]}
    rep, _ = scatter(spec)
    pts = [i for i in rep["instances"] if not i.get("removed")]
    assert rep["nearest_neighbour"]["min"] >= 9 - 1e-9
    assert not any(i["x"] <= 60 and i["y"] <= 60 for i in pts)
    assert not any((i["x"] - 200) ** 2 + (i["y"] - 100) ** 2 <= 900 for i in pts)
    assert any(f["code"] == "override-unknown-id" for f in rep["findings"])
    edited = dict(spec, exclusions=[{"rect": [0, 0, 60, 60]}, {"circle": [300, 180, 25]}])
    rep2, _ = scatter(edited)
    far = {i["id"]: (i["x"], i["y"]) for i in rep["instances"] if i["x"] < 220 and i["y"] < 120}
    same = sum(1 for i in rep2["instances"] if far.get(i["id"]) == (i["x"], i["y"]))
    assert same >= 0.9 * len(far)                       # editing one corner leaves the rest in place
    checks["stable_after_edit"] = f"{same}/{len(far)}"
    rep3, _ = scatter(spec)
    assert [(i["x"], i["y"]) for i in rep3["instances"]] == [(i["x"], i["y"]) for i in rep["instances"]]
    cl = classify({"instances": rep["instances"], "seed": 2,
                   "classes": [{"name": "tall", "weight": 1}, {"name": "low", "weight": 2, "phase_rhythm": "unison"}],
                   "focal_subject": {"x": 160, "y": 100, "class": "low", "neighbours": 6, "max_same_share": 0.2,
                                     "reassign": True}})
    assert cl["classes"]["low"]["phase_synchrony"] > 0.99 and "flankers-reassigned" in {f["code"] for f in cl["findings"]}
    return {"tool": TOOL, "status": "PASS", "checks": checks}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in checks")
    sub = parser.add_subparsers(dest="command")
    for name in ("seeds", "scatter", "classes", "lod"):
        p = sub.add_parser(name)
        p.add_argument("--input", required=True, help="JSON specification")
        p.add_argument("--output", help="JSON report path; refuses to replace a file without --force")
        p.add_argument("--force", action="store_true")
        if name in ("scatter", "classes"):
            p.add_argument("--preview", help="PNG preview of the instances")
    args = parser.parse_args(argv)
    try:
        if args.self_test:
            report = self_test()
            emit_json(report)
            return 0
        if not args.command:
            parser.error("choose seeds, scatter, classes or lod, or --self-test")
        spec = load_json(args.input)
        if args.command == "seeds":
            report = derive_seeds(spec)
        elif args.command == "lod":
            report = lod_switch(spec)
        else:
            gone = missing("numpy", "PIL")
            if gone:
                emit_json(not_run(TOOL, gone, args.command))
                return 0
            if args.command == "scatter":
                report, density = scatter(spec, Path(args.input).parent)
                if args.preview:
                    report["preview"] = preview(report["instances"], spec["canvas"], args.preview, args.force,
                                                density, focal=spec.get("focal", []), sources=[args.input])
            else:
                report = classify(spec)
                if args.preview:
                    size = spec.get("canvas") or [int(max(i["x"] for i in spec["instances"])) + 10,
                                                  int(max(i["y"] for i in spec["instances"])) + 10]
                    report["preview"] = preview(report["instances"], size, args.preview, args.force, classes=True,
                                                sources=[args.input])
        emit_json(report, args.output, args.force, [args.input])
        return 1 if report.get("status") == "FAIL" else 0
    except (ValueError, OSError, KeyError, AssertionError) as exc:
        emit_json({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

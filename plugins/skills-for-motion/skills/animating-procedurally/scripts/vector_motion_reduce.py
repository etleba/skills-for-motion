#!/usr/bin/env python3
"""Make vector animation smaller and cheaper without changing what it shows: drop redundant keyframes, round
coordinates, simplify polylines, remove unused definitions and find repeated shapes to reuse, then measure
the change in geometry and timing against the untouched original.

Subcommands:
  keys  keyframe tracks {"tracks": {name: [{"t", "value", "ease"?}]}} where value is a number or a list.
        A key is removed only when the track without it stays within --tolerance at every sample (--fps)
        and the key is not a local extreme, the edge of a hold, a jump, or the end of an eased interval.
        Writes the reduced tracks and reports keys before and after and the worst sampled error.
  svg   an SVG file: removes children of <defs> that nothing references, rounds numbers in geometry,
        transforms and animation values to --precision decimals (reporting the largest coordinate change),
        simplifies straight-segment paths (M, L, H, V, Z) with Douglas-Peucker at --tolerance, checks that
        every SMIL animation still has as many keyTimes as values, and lists identical path data that could
        be one shape reused with <use>. Writes the reduced SVG.

Usage:
  vector_motion_reduce.py keys --input tracks.json --output reduced.json [--tolerance 0.25] [--fps 60] [--force]
  vector_motion_reduce.py svg --input art.svg --output art.min.svg [--precision 2] [--tolerance 0.25] [--force]
  vector_motion_reduce.py --self-test
Render both versions at delivered size and play them side by side before shipping: these measures bound the
geometric change; they do not prove the picture reads the same. Pure Python.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _proc_io import emit_json, finding, finite, integer, load_json, overall, write_text  # noqa: E402

TOOL = "vector_motion_reduce"
SVG_NS = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK)


# ---------------------------------------------------------------- keyframes
def as_vec(v):
    return [float(x) for x in v] if isinstance(v, list) else [float(v)]


def track_at(keys, t):
    from curve_sampler import css_value
    if t <= keys[0]["t"]:
        return as_vec(keys[0]["value"])
    if t >= keys[-1]["t"]:
        return as_vec(keys[-1]["value"])
    for a, b in zip(keys, keys[1:]):
        if a["t"] <= t < b["t"]:
            ease = a.get("ease", "linear")
            if ease == "hold":
                return as_vec(a["value"])
            u = (t - a["t"]) / (b["t"] - a["t"])
            e = u if ease == "linear" else css_value(u, *ease)
            return [x + (y - x) * e for x, y in zip(as_vec(a["value"]), as_vec(b["value"]))]
    return as_vec(keys[-1]["value"])


def protected(keys, i):
    if i == 0 or i == len(keys) - 1:
        return "end"
    prev, cur, nxt = keys[i - 1], keys[i], keys[i + 1]
    if cur["t"] in (prev["t"], nxt["t"]):
        return "jump"
    if prev.get("ease") == "hold" or cur.get("ease") == "hold":
        return "hold boundary"
    if prev.get("ease", "linear") != "linear" or cur.get("ease", "linear") != "linear":
        return "eased interval"
    a, b, c = as_vec(prev["value"]), as_vec(cur["value"]), as_vec(nxt["value"])
    for x, y, z in zip(a, b, c):
        if (y > x and y > z) or (y < x and y < z):
            return "extreme"
    return None


def reduce_track(keys, tol, fps):
    keys = sorted(keys, key=lambda k: k["t"])
    t0, t1 = keys[0]["t"], keys[-1]["t"]
    times = [t0 + i / fps for i in range(int(math.floor((t1 - t0) * fps)) + 1)] + [t1]
    original = [track_at(keys, t) for t in times]
    kept, reasons = list(keys), {}
    changed = True
    while changed:
        changed = False
        for i in range(1, len(kept) - 1):
            why = protected(kept, i)
            if why:
                reasons[kept[i]["t"]] = why
                continue
            trial = kept[:i] + kept[i + 1:]
            err = max(max(abs(p - q) for p, q in zip(track_at(trial, t), o)) for t, o in zip(times, original))
            if err <= tol:
                kept, changed = trial, True
                break
    worst = max(max(abs(p - q) for p, q in zip(track_at(kept, t), o)) for t, o in zip(times, original))
    return kept, worst, reasons


def cmd_keys(spec, tol, fps):
    tracks = spec.get("tracks")
    if not isinstance(tracks, dict) or not tracks:
        raise ValueError("tracks must map names to key lists")
    out, rows = {}, {}
    for name, keys in tracks.items():
        if not isinstance(keys, list) or len(keys) < 2:
            raise ValueError(f"{name}: at least two keys")
        for k in keys:
            finite(k.get("t"), f"{name}.t")
        kept, worst, reasons = reduce_track(keys, tol, fps)
        out[name] = kept
        rows[name] = {"keys_before": len(keys), "keys_after": len(kept), "worst_sampled_error": worst,
                      "kept_because": {str(t): r for t, r in reasons.items() if any(k["t"] == t for k in kept)}}
    before = sum(r["keys_before"] for r in rows.values())
    after = sum(r["keys_after"] for r in rows.values())
    return {"tool": TOOL, "operation": "keys", "tolerance": tol, "fps": fps, "tracks": rows,
            "keys_before": before, "keys_after": after, "reduced": {"tracks": out}, "status": "PASS"}


# ---------------------------------------------------------------- svg
NUM = re.compile(r"-?(?:\d+\.\d*|\.\d+|\d+)(?:[eE][-+]?\d+)?")
GEOMETRY_ATTRS = {"d", "points", "x", "y", "x1", "y1", "x2", "y2", "cx", "cy", "r", "rx", "ry", "width", "height",
                  "transform", "values", "from", "to", "by", "viewBox", "stroke-width"}


def round_numbers(text, places):
    worst = [0.0]

    def fix(m):
        v = float(m.group(0))
        r = round(v, places)
        worst[0] = max(worst[0], abs(v - r))
        s = f"{r:.{places}f}".rstrip("0").rstrip(".") if places > 0 else str(int(r))
        return "0" if s in ("-0", "") else s
    return NUM.sub(fix, text), worst[0]


def parse_polyline_path(d):
    """Subpaths of absolute points for paths made only of M/L/H/V/Z; None when curves or arcs appear."""
    tokens = re.findall(r"[MmLlHhVvZz]|" + NUM.pattern, d)
    if re.search(r"[CcSsQqTtAa]", d):
        return None
    subs, cur, x, y, cmd, start = [], None, 0.0, 0.0, None, (0.0, 0.0)
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if re.fullmatch(r"[A-Za-z]", t):
            cmd = t
            i += 1
            if cmd in "Zz":
                if cur:
                    cur["closed"] = True
                    x, y = start
                continue
        if cmd in "Mm":
            nx, ny = float(tokens[i]), float(tokens[i + 1])
            x, y = (x + nx, y + ny) if cmd == "m" and cur is not None else (nx, ny)
            cur = {"points": [(x, y)], "closed": False}
            subs.append(cur)
            start = (x, y)
            cmd = "l" if cmd == "m" else "L"
            i += 2
        elif cmd in "Ll":
            nx, ny = float(tokens[i]), float(tokens[i + 1])
            x, y = (x + nx, y + ny) if cmd == "l" else (nx, ny)
            cur["points"].append((x, y))
            i += 2
        elif cmd in "Hh":
            x = x + float(tokens[i]) if cmd == "h" else float(tokens[i])
            cur["points"].append((x, y))
            i += 1
        elif cmd in "Vv":
            y = y + float(tokens[i]) if cmd == "v" else float(tokens[i])
            cur["points"].append((x, y))
            i += 1
        else:
            return None
    return subs


def rdp(points, tol):
    if len(points) < 3:
        return list(points)
    (ax, ay), (bx, by) = points[0], points[-1]
    dx, dy = bx - ax, by - ay
    n = math.hypot(dx, dy)
    dists = [(math.hypot(px - ax, py - ay) if n == 0 else abs(dy * (px - ax) - dx * (py - ay)) / n) for px, py in points[1:-1]]
    k = max(range(len(dists)), key=dists.__getitem__)
    if dists[k] <= tol:
        return [points[0], points[-1]]
    return rdp(points[:k + 2], tol)[:-1] + rdp(points[k + 1:], tol)


def cmd_svg(text, places, tol):
    root = ET.fromstring(text)
    findings = []
    ids_used = set(re.findall(r"url\(#([^)]+)\)", text)) | set(re.findall(r'href="#([^"]+)"', text))
    removed = []
    for defs in root.iter(f"{{{SVG_NS}}}defs"):
        for child in list(defs):
            if child.get("id") and child.get("id") not in ids_used:
                defs.remove(child)
                removed.append(child.get("id"))
    worst_round, worst_simplify, simplified, paths_seen = 0.0, 0.0, 0, {}
    for el in root.iter():
        tag = el.tag.split("}")[-1]
        if tag == "path" and el.get("d") and tol > 0:
            subs = parse_polyline_path(el.get("d"))
            if subs:
                parts = []
                for sp in subs:
                    pts = sp["points"]
                    red = rdp(pts, tol)
                    for p in pts:
                        dmin = min(math.hypot(p[0] - a[0], p[1] - a[1]) if a == b else
                                   abs((b[1] - a[1]) * (p[0] - a[0]) - (b[0] - a[0]) * (p[1] - a[1])) / math.hypot(b[0] - a[0], b[1] - a[1])
                                   for a, b in zip(red, red[1:])) if len(red) > 1 else 0.0
                        worst_simplify = max(worst_simplify, dmin)
                    if len(red) < len(pts):
                        simplified += len(pts) - len(red)
                    parts.append("M " + " L ".join(f"{px} {py}" for px, py in red) + (" Z" if sp["closed"] else ""))
                el.set("d", " ".join(parts))
        for attr in list(el.attrib):
            if attr in GEOMETRY_ATTRS:
                new, w = round_numbers(el.get(attr), places)
                if attr not in ("viewBox",):
                    worst_round = max(worst_round, w)
                el.set(attr, new)
        if tag == "path" and el.get("d"):
            paths_seen.setdefault(el.get("d"), []).append(el.get("id") or f"path#{len(paths_seen)}")
        if tag in ("animate", "animateTransform", "animateMotion") and el.get("values") is not None:
            n_values = len([v for v in el.get("values").split(";") if v.strip()])
            if el.get("keyTimes") is not None:
                n_times = len([v for v in el.get("keyTimes").split(";") if v.strip()])
                if n_times != n_values:
                    findings.append(finding("FAIL", "keytimes-mismatch", "an animation has a different number of "
                                            "keyTimes and values; it will not play", element=el.get("id") or tag,
                                            values=n_values, keytimes=n_times))
    reuse = [ids for ids in paths_seen.values() if len(ids) > 1]
    if reuse:
        findings.append(finding("PASS", "reuse-candidates", "identical path data appears more than once; define it "
                                "once and place it with <use> if each copy has the same role", groups=reuse[:20]))
    out = ET.tostring(root, encoding="unicode")
    return out, {"defs_removed": removed, "max_rounding_change": worst_round,
                 "points_removed_by_simplify": simplified, "max_simplify_deviation": worst_simplify,
                 "findings": findings}


def self_test():
    tracks = {"x": [{"t": 0, "value": 0}, {"t": 0.25, "value": 25.0}, {"t": 0.5, "value": 50.0},
                    {"t": 0.75, "value": 50.0, "ease": "hold"}, {"t": 1.0, "value": 50.0},
                    {"t": 1.25, "value": 80.0}, {"t": 1.5, "value": 40.0}, {"t": 2.0, "value": 40.0}]}
    r = cmd_keys({"tracks": tracks}, 0.01, 60)
    kept = [k["t"] for k in r["reduced"]["tracks"]["x"]]
    assert 0.25 not in kept and 1.25 in kept and 0.75 in kept and r["tracks"]["x"]["worst_sampled_error"] <= 0.01
    svg = (f'<svg xmlns="{SVG_NS}" viewBox="0 0 100 100"><defs><linearGradient id="unused"/>'
           '<linearGradient id="g"/></defs>'
           '<path id="a" d="M 0 0 L 10.0004 0.0003 L 20 0 L 30 0.12345 L 40 10" fill="url(#g)"/>'
           '<path id="b" d="M 0 0 L 10.0004 0.0003 L 20 0 L 30 0.12345 L 40 10"/>'
           '<rect width="10.123456" height="5"><animate attributeName="x" values="0;10;20" keyTimes="0;1" dur="1s"/></rect></svg>')
    out, rep = cmd_svg(svg, 2, 0.2)
    assert rep["defs_removed"] == ["unused"] and rep["max_rounding_change"] < 0.005
    assert rep["points_removed_by_simplify"] >= 4 and rep["max_simplify_deviation"] <= 0.2
    codes = {f["code"] for f in rep["findings"]}
    assert {"keytimes-mismatch", "reuse-candidates"} <= codes and 'id="g"' in out
    return {"tool": TOOL, "status": "PASS", "checks": {"keys_after": r["keys_after"],
                                                       "points_removed": rep["points_removed_by_simplify"]}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in checks")
    sub = parser.add_subparsers(dest="cmd")
    p = sub.add_parser("keys")
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True, help="reduced tracks JSON")
    p.add_argument("--tolerance", type=float, default=0.25, help="largest allowed sampled change, in value units")
    p.add_argument("--fps", type=float, default=60)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("svg")
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True, help="reduced SVG path")
    p.add_argument("--precision", type=int, default=2, help="decimal places kept")
    p.add_argument("--tolerance", type=float, default=0.0, help="polyline simplification tolerance in user units")
    p.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.self_test:
            emit_json(self_test())
            return 0
        if not args.cmd:
            parser.error("choose keys or svg, or --self-test")
        if args.cmd == "keys":
            report = cmd_keys(load_json(args.input), finite(args.tolerance, "tolerance", 0), finite(args.fps, "fps", 1, 1000))
            write_text(args.output, json.dumps(report.pop("reduced"), indent=2) + "\n", args.force, [args.input])
        else:
            text = Path(args.input).read_text(encoding="utf-8-sig")
            out, rep = cmd_svg(text, integer(args.precision, "precision", 0, 8), finite(args.tolerance, "tolerance", 0))
            write_text(args.output, out, args.force, [args.input])
            report = {"tool": TOOL, "operation": "svg", "bytes_before": len(text.encode()), "bytes_after": len(out.encode()),
                      **{k: v for k, v in rep.items() if k != "findings"}, "findings": rep["findings"],
                      "status": overall(rep["findings"])}
        report["output"] = args.output
        emit_json(report)
        return 1 if report.get("status") == "FAIL" else 0
    except (ValueError, OSError, KeyError, ET.ParseError, AssertionError) as exc:
        emit_json({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

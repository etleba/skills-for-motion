#!/usr/bin/env python3
"""Audit target selection: WCAG 2.2 target size and spacing circles, Fitts' law difficulty for a still or animated target, Hick-Hyman choice time, and systematic touch offsets.

Modes: spacing (every target below 24 x 24 CSS px gets a 24 px circle that must not touch another target or another undersized target's
circle), fitts (index of difficulty and predicted movement time, with the target's width and distance taken at the predicted arrival
time when it moves or resizes during the approach; effective width from endpoint scatter), hick (choice time for n equally likely or
weighted alternatives, flat against two-level grouping) and touch-offsets (mean offset and spread of taps from the intended target
by screen zone, hit rate, and the shift and margin that raise it without raising confusion with neighbours).
"""
from __future__ import annotations

import math
import statistics
import sys

from _ir_io import base_parser, emit, finding, input_path, load_json, main_wrapper, num, run_self_test, worst

TOOL = "target_acquisition_audit"
PURPOSE = __doc__.strip().splitlines()[0]
MIN_SIZE = 24.0
EPILOG = """Input: {"mode": "spacing" | "fitts" | "hick" | "touch-offsets", ...}.
spacing        {"targets": [{"id", "x", "y", "w", "h", "exempt": "reason"}]} (CSS px, the area that accepts the press; use the hit area, not the drawn shape)
fitts          {"pointer": [x, y], "target": {"x", "y", "w", "h"} or "keyframes": [{"t_ms", "x", "y", "w", "h"}], "start_ms": 0, "a_ms": 100, "b_ms": 150,
                "width_rule": "axis" | "min", "trials": [{"x", "y", "mt_ms"}]}   (a and b are device constants; replace the defaults with measurements)
hick           {"n": 8} or {"probabilities": [...]}, "a_ms": 200, "b_ms": 150, "groups": [4, 2]
touch-offsets  {"targets": [{"id", "x", "y", "w", "h"}], "taps": [{"x", "y", "intended": "id", "grip": "right-thumb"}], "screen": [w, h], "zones": [3, 3], "max_margin": 8}
Exit status: 0 no FAIL, 1 a FAIL finding, 2 invalid input."""


def _rect(t, i, label="targets"):
    return {"id": str(t.get("id", i)), "x": num(t.get("x"), f"{label}[{i}].x"), "y": num(t.get("y"), f"{label}[{i}].y"),
            "w": num(t.get("w"), f"{label}[{i}].w", exclusive_min=0), "h": num(t.get("h"), f"{label}[{i}].h", exclusive_min=0), "exempt": t.get("exempt")}


def _dist_point_rect(px, py, r):
    dx = max(r["x"] - px, 0.0, px - (r["x"] + r["w"]))
    dy = max(r["y"] - py, 0.0, py - (r["y"] + r["h"]))
    return math.hypot(dx, dy)


def spacing(d):
    rects = [_rect(t, i) for i, t in enumerate(d.get("targets") or [])]
    if len(rects) < 1:
        raise ValueError("targets must not be empty")
    r = MIN_SIZE / 2.0
    findings, rows = [], []
    for a in rects:
        under = a["w"] < MIN_SIZE or a["h"] < MIN_SIZE
        row = {"id": a["id"], "size": [a["w"], a["h"]], "undersized": under, "exempt": a["exempt"], "conflicts": []}
        if under:
            cx, cy = a["x"] + a["w"] / 2.0, a["y"] + a["h"] / 2.0
            for b in rects:
                if b is a:
                    continue
                if _dist_point_rect(cx, cy, b) < r - 1e-9:
                    row["conflicts"].append({"with": b["id"], "kind": "circle touches target", "gap_px": round(_dist_point_rect(cx, cy, b) - r, 3)})
                if (b["w"] < MIN_SIZE or b["h"] < MIN_SIZE):
                    bx, by = b["x"] + b["w"] / 2.0, b["y"] + b["h"] / 2.0
                    if math.hypot(cx - bx, cy - by) < 2 * r - 1e-9:
                        row["conflicts"].append({"with": b["id"], "kind": "circles overlap", "centre_distance_px": round(math.hypot(cx - bx, cy - by), 3), "needed_px": 2 * r})
            row["pass"] = (not row["conflicts"]) or bool(a["exempt"])
            if not row["pass"]:
                grow = [round(max(0.0, MIN_SIZE - a["w"]), 2), round(max(0.0, MIN_SIZE - a["h"]), 2)]
                findings.append(finding("FAIL", "target-spacing", f"target {a['id']} is {a['w']:g} x {a['h']:g} px and its 24 px circle meets a neighbour; enlarge its hit area to 24 x 24 or move it away",
                                        target=a["id"], conflicts=row["conflicts"], enlarge_by_px=grow))
            elif a["exempt"] and row["conflicts"]:
                findings.append(finding("WARN", "exempt-target", f"target {a['id']} fails spacing but is marked exempt ({a['exempt']}); confirm the exception applies (inline text, user-agent control, essential, or an equivalent control exists)"))
        else:
            row["pass"] = True
        rows.append(row)
    return {"mode": "spacing", "minimum_px": MIN_SIZE, "targets": rows, "findings": findings}


def _lerp_frame(keys, t):
    keys = sorted(keys, key=lambda k: k["t_ms"])
    if t <= keys[0]["t_ms"]:
        return keys[0]
    if t >= keys[-1]["t_ms"]:
        return keys[-1]
    for a, b in zip(keys, keys[1:]):
        if a["t_ms"] <= t <= b["t_ms"]:
            f = (t - a["t_ms"]) / (b["t_ms"] - a["t_ms"]) if b["t_ms"] > a["t_ms"] else 1.0
            return {k: a[k] + f * (b[k] - a[k]) for k in ("x", "y", "w", "h")} | {"t_ms": t}
    return keys[-1]


def _geometry(px, py, g, rule):
    cx, cy = g["x"] + g["w"] / 2.0, g["y"] + g["h"] / 2.0
    dx, dy = cx - px, cy - py
    D = math.hypot(dx, dy)
    if D < 1e-9:
        return 0.0, min(g["w"], g["h"])
    ux, uy = abs(dx) / D, abs(dy) / D
    along = min(g["w"] / ux if ux > 1e-9 else float("inf"), g["h"] / uy if uy > 1e-9 else float("inf"))
    return D, (min(g["w"], g["h"]) if rule == "min" else along)


def fitts(d):
    px, py = [num(v, "pointer") for v in d["pointer"]]
    a_ms, b_ms = num(d.get("a_ms", 100), "a_ms", minimum=0), num(d.get("b_ms", 150), "b_ms", exclusive_min=0)
    rule = d.get("width_rule", "axis")
    t0 = num(d.get("start_ms", 0), "start_ms")
    keys = d.get("keyframes")
    if keys:
        keys = [{"t_ms": num(k["t_ms"], "keyframes.t_ms"), **{c: num(k[c], f"keyframes.{c}") for c in ("x", "y", "w", "h")}} for k in keys]
        geom = lambda t: _lerp_frame(keys, t)
    else:
        g = _rect(d["target"], 0, "target")
        geom = lambda t: g
    D0, W0 = _geometry(px, py, geom(t0), rule)
    id0 = math.log2(D0 / W0 + 1.0)
    mt0 = a_ms + b_ms * id0
    t = t0 + mt0
    for _ in range(30):  # the target is judged where and how big it is when the pointer arrives
        D, W = _geometry(px, py, geom(t), rule)
        mt = a_ms + b_ms * math.log2(D / W + 1.0)
        if abs(t0 + mt - t) < 0.01:
            break
        t = t0 + mt
    D1, W1 = _geometry(px, py, geom(t), rule)
    id1 = math.log2(D1 / W1 + 1.0)
    mt1 = a_ms + b_ms * id1
    findings = []
    out = {"mode": "fitts", "assumed_constants": {"a_ms": a_ms, "b_ms": b_ms}, "width_rule": rule,
           "at_start": {"distance_px": D0, "width_px": W0, "index_of_difficulty_bits": id0, "predicted_ms": mt0},
           "at_arrival": {"time_ms": t, "distance_px": D1, "width_px": W1, "index_of_difficulty_bits": id1, "predicted_ms": mt1},
           "penalty_ms": mt1 - mt0}
    if keys:
        g0, g1 = geom(t0), geom(t)
        t_late = geom(t + 50)
        speed = math.hypot((t_late["x"] - g1["x"]) / 50.0, (t_late["y"] - g1["y"]) / 50.0) * 1000.0
        out["target_speed_at_arrival_px_s"] = speed
        if W1 < MIN_SIZE and W1 < W0:
            findings.append(finding("WARN", "target-shrinks-during-approach", f"the target is {W1:.1f} px wide on the approach axis when the pointer arrives, down from {W0:.1f}; keep the hit area at full size until the press is complete", start=W0, arrival=W1))
        if D1 > D0 * 1.1:
            findings.append(finding("WARN", "target-recedes", f"the target is {D1 - D0:.0f} px farther away at arrival than at the start, which adds about {mt1 - mt0:.0f} ms"))
        if speed > 20:
            findings.append(finding("WARN", "moving-target-at-arrival", f"the target is still moving at {speed:.0f} px/s when the pointer arrives; settle it or make it selectable before it finishes moving"))
    if W0 < MIN_SIZE:
        findings.append(finding("WARN", "narrow-target", f"the target is {W0:.1f} px across the approach axis, under the 24 px minimum; enlarge its hit area"))
    trials = d.get("trials")
    if trials:
        proj = []
        mts = []
        g = geom(t0)
        cx, cy = g["x"] + g["w"] / 2.0, g["y"] + g["h"] / 2.0
        ux, uy = (cx - px) / (D0 or 1.0), (cy - py) / (D0 or 1.0)
        for tr in trials:
            proj.append((num(tr["x"], "trials.x") - cx) * ux + (num(tr["y"], "trials.y") - cy) * uy)
            mts.append(num(tr["mt_ms"], "trials.mt_ms", exclusive_min=0))
        if len(proj) < 3:
            raise ValueError("trials needs at least three selections")
        sd = statistics.stdev(proj)
        we = 4.133 * sd
        de = D0 + statistics.fmean(proj)
        ide = math.log2(de / we + 1.0) if we > 0 else float("inf")
        out["effective"] = {"endpoint_sd_px": sd, "effective_width_px": we, "effective_distance_px": de, "index_of_difficulty_bits": ide,
                            "mean_movement_ms": statistics.fmean(mts), "throughput_bits_per_s": ide / (statistics.fmean(mts) / 1000.0) if math.isfinite(ide) else None,
                            "note": "effective width is 4.133 times the standard deviation of endpoints along the approach axis; it describes what users did, not the drawn size"}
        if we < W0 * 0.5:
            findings.append(finding("WARN", "users-more-precise-than-target", "endpoint scatter is much smaller than the target; the target may be larger than the task needs"))
    out["findings"] = findings
    return out


def hick(d):
    a, b = num(d.get("a_ms", 200), "a_ms", minimum=0), num(d.get("b_ms", 150), "b_ms", exclusive_min=0)
    findings = []
    if d.get("probabilities"):
        ps = [num(p, "probabilities", exclusive_min=0) for p in d["probabilities"]]
        s = sum(ps)
        ps = [p / s for p in ps]
        H = sum(p * math.log2(1.0 / p + 1.0) for p in ps)
        n = len(ps)
    else:
        n = int(num(d.get("n"), "n", minimum=1))
        H = math.log2(n + 1.0)
    out = {"mode": "hick", "alternatives": n, "information_bits": H, "predicted_ms": a + b * H, "assumed_constants": {"a_ms": a, "b_ms": b},
           "marginal_ms_for_one_more": b * (math.log2(n + 2.0) - math.log2(n + 1.0)) if not d.get("probabilities") else None,
           "applicability": "Applies to unordered, unfamiliar choices. Ordered, labelled or practised lists are searched, not scanned in full, so the real cost is lower; the formula is a ceiling for the first use."}
    if d.get("groups"):
        gs = [int(num(g, "groups", minimum=1)) for g in d["groups"]]
        prod = 1
        for g in gs:
            prod *= g
        out["grouped"] = {"levels": gs, "reaches_items": prod, "predicted_ms": a + b * sum(math.log2(g + 1.0) for g in gs),
                          "note": "each level adds its own pointing and attention cost; compare against the flat list for the real task"}
        if prod < n:
            findings.append(finding("WARN", "groups-too-few", f"the grouping reaches {prod} items but {n} are needed"))
    if n > 12 and not d.get("groups"):
        findings.append(finding("WARN", "many-alternatives", "more than a dozen alternatives; group them by meaning or provide search, and keep every item reachable"))
    out["findings"] = findings
    return out


def touch_offsets(d):
    rects = {r["id"]: r for r in (_rect(t, i) for i, t in enumerate(d.get("targets") or []))}
    taps = d.get("taps") or []
    if len(taps) < 5:
        raise ValueError("touch-offsets needs at least five taps")
    sw, sh = (d.get("screen") or [None, None])
    cols, rows = (d.get("zones") or [1, 1])
    zone_data = {}
    all_off = []
    for i, t in enumerate(taps):
        tid = str(t.get("intended"))
        if tid not in rects:
            raise ValueError(f"taps[{i}].intended names an unknown target {tid!r}")
        r = rects[tid]
        tx, ty = num(t.get("x"), f"taps[{i}].x"), num(t.get("y"), f"taps[{i}].y")
        off = (tx - (r["x"] + r["w"] / 2.0), ty - (r["y"] + r["h"] / 2.0))
        z = "all"
        if sw and sh and (cols, rows) != (1, 1):
            z = f"{min(cols - 1, int(tx / sw * cols))},{min(rows - 1, int(ty / sh * rows))}"
        if t.get("grip"):
            z += f"|{t['grip']}"
        zone_data.setdefault(z, []).append((tid, tx, ty, off))
        all_off.append(off)

    def hit(tid, tx, ty, shift=(0.0, 0.0), margin=0.0):
        """Return what the tap selects when every target's region is shifted and expanded: its id, 'miss', or 'conflict' if several regions contain it."""
        got = []
        for k, r in rects.items():
            if r["x"] + shift[0] - margin <= tx <= r["x"] + r["w"] + shift[0] + margin and r["y"] + shift[1] - margin <= ty <= r["y"] + r["h"] + shift[1] + margin:
                got.append(k)
        if not got:
            return "miss"
        return got[0] if len(got) == 1 else "conflict"
    findings, out_zones = [], []
    maxm = int(num(d.get("max_margin", 8), "max_margin", minimum=0))
    for z, items in sorted(zone_data.items()):
        n = len(items)
        mx, my = statistics.fmean(o[0] for _, _, _, o in items), statistics.fmean(o[1] for _, _, _, o in items)
        sdx = statistics.pstdev([o[0] for _, _, _, o in items]) if n > 1 else 0.0
        sdy = statistics.pstdev([o[1] for _, _, _, o in items]) if n > 1 else 0.0
        base = sum(1 for tid, tx, ty, _ in items if hit(tid, tx, ty) == tid) / n
        shifted = sum(1 for tid, tx, ty, _ in items if hit(tid, tx, ty, (mx, my)) == tid) / n
        best = None
        for m in range(0, maxm + 1):
            for use_shift in (False, True):
                sh_ = (mx, my) if use_shift else (0.0, 0.0)
                res = [hit(tid, tx, ty, sh_, m) for tid, tx, ty, _ in items]
                right = sum(1 for (tid, *_), got in zip(items, res) if got == tid) / n
                wrong = sum(1 for (tid, *_), got in zip(items, res) if got not in (tid, "miss")) / n
                score = right - 1.5 * wrong
                if best is None or score > best["score"] + 1e-9:
                    best = {"shift": [round(sh_[0], 2), round(sh_[1], 2)], "margin_px": m, "hit_rate": right, "wrong_target_rate": wrong, "score": score}
        out_zones.append({"zone": z, "taps": n, "mean_offset_px": [round(mx, 2), round(my, 2)], "spread_sd_px": [round(sdx, 2), round(sdy, 2)],
                          "hit_rate_now": base, "hit_rate_with_bias_shift": shifted, "best_correction": {k: v for k, v in best.items() if k != "score"}})
        if n >= 8 and (abs(mx) > 2 * (sdx / math.sqrt(n)) + 1 or abs(my) > 2 * (sdy / math.sqrt(n)) + 1) and shifted > base + 0.05:
            findings.append(finding("WARN", "systematic-offset", f"zone {z}: taps land {mx:+.1f}, {my:+.1f} px from the target centre on average; move the effective hit region by that offset rather than enlarging every target", zone=z, hit_rate_now=base, hit_rate_shifted=shifted))
        if base < 0.9:
            findings.append(finding("WARN", "low-hit-rate", f"zone {z}: only {base:.0%} of taps select the intended target", zone=z))
        if best["wrong_target_rate"] > 0.05:
            findings.append(finding("WARN", "neighbour-confusion", f"zone {z}: the best correction still sends {best['wrong_target_rate']:.0%} of taps to a neighbour; space the targets further apart", zone=z))
    return {"mode": "touch-offsets", "zones": out_zones, "findings": findings}


MODES = {"spacing": spacing, "fitts": fitts, "hick": hick, "touch-offsets": touch_offsets}


def analyse(spec, mode=None):
    mode = mode or spec.get("mode")
    if mode not in MODES:
        raise ValueError("mode must be one of " + ", ".join(MODES))
    res = MODES[mode](spec)
    return {"tool": TOOL, "status": worst(res["findings"]), **res}


def _self_test():
    checks = []
    sp = analyse({"mode": "spacing", "targets": [{"id": "a", "x": 0, "y": 0, "w": 16, "h": 16}, {"id": "b", "x": 20, "y": 0, "w": 16, "h": 16}, {"id": "c", "x": 100, "y": 0, "w": 16, "h": 16},
                                                  {"id": "big", "x": 200, "y": 0, "w": 44, "h": 44}, {"id": "near", "x": 240, "y": 10, "w": 30, "h": 30}]})
    rows = {r["id"]: r for r in sp["targets"]}
    checks.append(("two 16 px targets 20 px apart fail (centres 20 apart, needed 24)", not rows["a"]["pass"] and not rows["b"]["pass"], rows["a"]["conflicts"]))
    checks.append(("an isolated 16 px target passes", rows["c"]["pass"], ""))
    checks.append(("a 24+ px target is never undersized", not rows["big"]["undersized"], ""))
    sp2 = analyse({"mode": "spacing", "targets": [{"id": "s", "x": 0, "y": 0, "w": 10, "h": 10}, {"id": "t", "x": 15, "y": 0, "w": 30, "h": 30}]})
    checks.append(("a circle that touches a larger neighbour's rectangle fails", sp2["status"] == "FAIL", sp2["findings"][0]["details"]["conflicts"] if sp2["findings"] else None))
    tan = analyse({"mode": "spacing", "targets": [{"id": "s", "x": 0, "y": 0, "w": 10, "h": 10}, {"id": "t", "x": 17, "y": 0, "w": 30, "h": 30}]})
    checks.append(("a circle exactly tangent to a neighbour passes (distance 12)", tan["status"] == "PASS", tan["targets"][0]["conflicts"]))
    f = analyse({"mode": "fitts", "pointer": [0, 0], "target": {"x": 300, "y": -20, "w": 40, "h": 40}, "a_ms": 100, "b_ms": 150})
    d0 = 320.0
    checks.append(("Shannon ID for D=320, W=40 is log2(9)", abs(f["at_start"]["index_of_difficulty_bits"] - math.log2(d0 / 40 + 1)) < 1e-9, f["at_start"]))
    anim = analyse({"mode": "fitts", "pointer": [0, 0], "keyframes": [{"t_ms": 0, "x": 300, "y": -20, "w": 40, "h": 40}, {"t_ms": 500, "x": 300, "y": -20, "w": 12, "h": 12}], "a_ms": 100, "b_ms": 150})
    ac = {x["code"] for x in anim["findings"]}
    checks.append(("a target that shrinks during the approach is judged at its arrival size", "target-shrinks-during-approach" in ac and anim["penalty_ms"] > 100, (sorted(ac), anim["penalty_ms"])))
    import random
    rnd = random.Random(7)
    trials = [{"x": 320 + rnd.gauss(0, 5), "y": 0, "mt_ms": 450 + rnd.gauss(0, 30)} for _ in range(200)]
    fe = analyse({"mode": "fitts", "pointer": [0, 0], "target": {"x": 300, "y": -20, "w": 40, "h": 40}, "trials": trials})
    checks.append(("effective width is 4.133 SD of the endpoints", abs(fe["effective"]["effective_width_px"] - 4.133 * 5) < 3.0, fe["effective"]["effective_width_px"]))
    h = analyse({"mode": "hick", "n": 7, "a_ms": 0, "b_ms": 1})
    checks.append(("equal alternatives give log2(n+1) bits", abs(h["information_bits"] - 3.0) < 1e-12, h["information_bits"]))
    hp = analyse({"mode": "hick", "probabilities": [0.5, 0.25, 0.125, 0.125]})
    exp = 0.5 * math.log2(3) + 0.25 * math.log2(5) + 2 * 0.125 * math.log2(9)
    checks.append(("weighted alternatives use sum p log2(1/p + 1)", abs(hp["information_bits"] - exp) < 1e-12, hp["information_bits"]))
    rects = [{"id": "L", "x": 20, "y": 100, "w": 24, "h": 24}, {"id": "R", "x": 60, "y": 100, "w": 24, "h": 24}]
    rr = random.Random(3)
    taps = []
    for i in range(60):
        tid = "L" if i % 2 else "R"
        r = rects[0] if tid == "L" else rects[1]
        taps.append({"x": r["x"] + 12 + 9 + rr.gauss(0, 4), "y": r["y"] + 12 + 7 + rr.gauss(0, 4), "intended": tid})
    to = analyse({"mode": "touch-offsets", "targets": rects, "taps": taps})
    z = to["zones"][0]
    checks.append(("a +9, +7 px bias is found and a shift raises the hit rate", abs(z["mean_offset_px"][0] - 9) < 3 and abs(z["mean_offset_px"][1] - 7) < 3 and z["hit_rate_with_bias_shift"] > z["hit_rate_now"], z))
    return run_self_test(TOOL, checks)


def main():
    ap = base_parser(TOOL, PURPOSE, EPILOG)
    ap.add_argument("--mode", choices=list(MODES), help="overrides the mode in the input file")
    ns = ap.parse_args()
    if ns.self_test:
        return _self_test()
    path = input_path(ns)
    if not path:
        ap.error("provide an input JSON path or --self-test")
    out = analyse(load_json(path), ns.mode)
    emit(out, ns.output, ns.force, [path])
    return 1 if out["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main_wrapper(TOOL, main))

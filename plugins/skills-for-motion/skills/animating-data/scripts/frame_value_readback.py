#!/usr/bin/env python3
"""Read data values back from the pixels of rendered or captured chart frames.

A chart that was planned correctly can still be delivered wrong: a renderer, an encoder or a host
can shift, clip or recolour it. This tool measures what the frames actually show.

  render   compare frames from chart_transition_render.py with the values its report says each
           mark should show at that time. Marks are found by colour, grouped into 8-connected
           components (run-length labelling), assigned to the expected mark by position, and their
           top (bars), centre (points) or column centre (lines) is mapped back through the axis
           scale recorded for that frame. The baseline is located with a Hough transform on the
           axis colour and compared with where the axis scale puts it.
             frame_value_readback.py render --report r.json --frames-dir frames [--every 5] [--tolerance-px 1.5]
  image    digitise a captured or exported chart: give the mark colour and two known axis values
           with their pixel rows (and columns for points); every component of that colour is
           measured and converted to data values. Rectify a photographed chart first (a planar
           homography) and prepare it so that marks are flat colour.
             frame_value_readback.py image chart.png --colour #2f6db5 --kind bar --y-cal 304:0,40:50
  lines    list the strongest straight lines (Hough peaks) in one colour, to find axes and
           gridlines for calibration.
             frame_value_readback.py lines chart.png --colour #57606a --peaks 4
  self-test

Only fully opaque marks are compared (a fading mark is blended with its background). Component
numbers are per image: identity across frames comes from the report's keys, never from labels.
Needs numpy and Pillow.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _data_io import emit_json, finding, load_json, overall, run_cli  # noqa: E402


def hex_rgb(text):
    text = str(text).lstrip("#")
    if len(text) != 6:
        raise ValueError(f"colour must be #rrggbb, got {text!r}")
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def load_rgb(path):
    import numpy as np
    from PIL import Image
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"), dtype=np.int16)


def colour_mask(arr, colour, tolerance=40.0):
    import numpy as np
    diff = arr - np.array(colour, dtype=np.int16)
    return np.sqrt((diff.astype(np.float32) ** 2).sum(axis=2)) <= tolerance


def label_components(mask, connectivity=8):
    """Run-length connected-component labelling. Returns components with pixel count, bbox and centroid,
    largest first, and a label image (0 = background)."""
    import numpy as np
    h, w = mask.shape
    runs = []
    by_row = []
    for y in range(h):
        row = mask[y].astype(np.int8)
        d = np.diff(np.concatenate(([0], row, [0])))
        starts, ends = np.flatnonzero(d == 1), np.flatnonzero(d == -1)
        by_row.append(list(range(len(runs), len(runs) + len(starts))))
        runs.extend((y, int(s), int(e)) for s, e in zip(starts, ends))
    parent = list(range(len(runs)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    reach = 1 if connectivity == 8 else 0
    for y in range(1, h):
        above = by_row[y - 1]
        if not above:
            continue
        for i in by_row[y]:
            _, s, e = runs[i]
            for j in above:
                _, ss, ee = runs[j]
                if ss < e + reach and s < ee + reach:
                    a, b = find(i), find(j)
                    if a != b:
                        parent[max(a, b)] = min(a, b)
    comps = {}
    labels = np.zeros((h, w), dtype=np.int32)
    for i, (y, s, e) in enumerate(runs):
        r = find(i)
        c = comps.setdefault(r, {"pixels": 0, "x0": s, "x1": e - 1, "y0": y, "y1": y, "sx": 0.0, "sy": 0.0})
        n = e - s
        c["pixels"] += n
        c["x0"], c["x1"] = min(c["x0"], s), max(c["x1"], e - 1)
        c["y0"], c["y1"] = min(c["y0"], y), max(c["y1"], y)
        c["sx"] += (s + e - 1) * n / 2.0
        c["sy"] += y * n
    order = sorted(comps, key=lambda r: (-comps[r]["pixels"], comps[r]["y0"], comps[r]["x0"]))
    out = []
    for idx, r in enumerate(order, start=1):
        c = comps[r]
        out.append({"label": idx, "pixels": c["pixels"], "bbox": [c["x0"], c["y0"], c["x1"], c["y1"]],
                    "centroid": [c["sx"] / c["pixels"], c["sy"] / c["pixels"]]})
    remap = {r: i + 1 for i, r in enumerate(order)}
    for i, (y, s, e) in enumerate(runs):
        labels[y, s:e] = remap[find(i)]
    return out, labels


def hough_lines(mask, thetas_deg=None):
    """Straight-line Hough transform. rho = x*cos(theta) + y*sin(theta), rounded half away from zero,
    offset by ceil(sqrt(h^2 + w^2)). Returns (accumulator, thetas in radians, rhos)."""
    import numpy as np
    h, w = mask.shape
    thetas = np.deg2rad(np.arange(-90.0, 90.0, 1.0) if thetas_deg is None else np.asarray(thetas_deg, float))
    diag = int(math.ceil(math.hypot(h, w)))
    rhos = np.linspace(-diag, diag, 2 * diag + 1)
    acc = np.zeros((2 * diag + 1, len(thetas)), dtype=np.int64)
    ys, xs = np.nonzero(mask)
    for j, th in enumerate(thetas):
        v = xs * math.cos(th) + ys * math.sin(th)
        idx = (np.sign(v) * np.floor(np.abs(v) + 0.5)).astype(np.int64) + diag
        acc[:, j] = np.bincount(idx, minlength=2 * diag + 1)
    return acc, thetas, rhos


def hough_peaks(acc, thetas, rhos, count=4, min_votes=20, suppress=(10, 5)):
    import numpy as np
    work = acc.copy()
    nr, nt = work.shape
    full_circle = nt > 1 and abs(math.degrees(thetas[-1] - thetas[0]) + math.degrees(thetas[1] - thetas[0]) - 180) < 1e-6
    peaks = []
    for _ in range(count):
        i, j = np.unravel_index(int(np.argmax(work)), work.shape)
        if work[i, j] < min_votes:
            break
        peaks.append({"votes": int(acc[i, j]), "theta_deg": round(math.degrees(thetas[j]), 3), "rho": float(rhos[i])})
        work[max(0, i - suppress[0]):i + suppress[0] + 1, max(0, j - suppress[1]):j + suppress[1] + 1] = 0
        if full_circle:
            # theta -90 and +90 describe the same line with rho negated: suppress across that seam too
            mi = nr - 1 - i
            if j - suppress[1] < 0:
                work[max(0, mi - suppress[0]):mi + suppress[0] + 1, nt + j - suppress[1]:] = 0
            if j + suppress[1] >= nt:
                work[max(0, mi - suppress[0]):mi + suppress[0] + 1, :j + suppress[1] - nt + 1] = 0
    return peaks


def _invert(px, domain, r0, r1, scale):
    lo, hi = domain
    if scale == "log":
        lo, hi = math.log10(lo), math.log10(hi)
    v = lo + (px - r0) / ((r1 - r0) or 1.0) * (hi - lo)
    return 10 ** v if scale == "log" else v


def _project(v, domain, r0, r1, scale):
    lo, hi = domain
    if scale == "log":
        v, lo, hi = math.log10(v), math.log10(lo), math.log10(hi)
    return r0 + (v - lo) / ((hi - lo) or 1.0) * (r1 - r0)


def check_frame(arr, frame, canvas, chart_type, tolerance_px=1.5):
    import numpy as np
    left, top, right, bottom = canvas["plot"]
    yscale, xscale = canvas["y_scale"], canvas["x_scale"]
    ydom, xdom = frame["y_domain"], frame["x_domain"]
    rows, findings = [], []
    colours = canvas.get("colours") or {}
    default = hex_rgb(canvas["mark_colour"])
    groups = {}
    for mk in frame["marks"]:
        if mk.get("value") is None or mk["opacity"] < 0.999 or not mk.get("geometry"):
            continue
        col = hex_rgb(colours.get(mk["key"], colours.get(str(mk.get("series")), canvas["mark_colour"]))) \
            if colours else default
        groups.setdefault(col, []).append(mk)
    tol_units = None
    for col, marks in groups.items():
        mask = colour_mask(arr, col)
        mask[:max(0, int(top) - 2), :] = False
        mask[int(bottom) + 2:, :] = False
        if chart_type == "line":
            for mk in marks:
                cx = int(round(mk["geometry"]["cx"]))
                exp_y = mk["geometry"].get("cy")
                col_px = np.flatnonzero(mask[:, max(0, cx - 1):cx + 2].any(axis=1))
                near = col_px[np.abs(col_px - exp_y) <= 12] if exp_y is not None else col_px
                if near.size == 0:
                    rows.append({"key": mk["key"], "expected": mk["value"], "measured": None, "status": "FAIL"})
                    findings.append(finding("FAIL", "mark-not-found", f"{mk['key']}: no line pixels near x={cx}"))
                    continue
                y_meas = (near.min() + near.max()) / 2.0
                rows.append(_compare(mk, y_meas, exp_y, ydom, bottom, top, yscale, tolerance_px, findings))
            continue
        comps, _ = label_components(mask)
        comps = [c for c in comps if c["pixels"] >= 6]
        overlapping = set()
        if chart_type == "bar":
            spans = {mk["key"]: (mk["geometry"]["cx"] - mk["geometry"]["width"] / 2,
                                 mk["geometry"]["cx"] + mk["geometry"]["width"] / 2) for mk in marks}
            keys = sorted(spans, key=lambda k: spans[k][0])
            for a, b in zip(keys, keys[1:]):
                if spans[b][0] < spans[a][1] - 1.0:
                    overlapping |= {a, b}
                    findings.append(finding("WARN", "marks-overlap",
                                            f"at {frame['t']:.3f} s {a} and {b} overlap; same-coloured marks that pass "
                                            "through each other can swap identity. Stagger or lift the reorder, or "
                                            "keep moving marks distinguishable", keys=[a, b]))
            marks = [mk for mk in marks if mk["key"] not in overlapping]
            for k in sorted(overlapping):
                rows.append({"key": k, "expected": None, "measured": None, "status": "NOT RUN",
                             "reason": "overlaps another mark of the same colour"})
            comps = [c for c in comps if not any(spans[k][0] - 1 <= c["centroid"][0] <= spans[k][1] + 1
                                                 for k in overlapping)]
        if not marks:
            continue
        assigned = {}
        for c in comps:
            cx = c["centroid"][0]
            best = min(marks, key=lambda mk: abs(mk["geometry"]["cx"] - cx))
            half = best["geometry"].get("width", 12) / 2 + 2
            if abs(best["geometry"]["cx"] - cx) <= half:
                assigned.setdefault(best["key"], []).append(c)
        for mk in marks:
            parts = assigned.get(mk["key"])
            g = mk["geometry"]
            if not parts:
                rows.append({"key": mk["key"], "expected": mk["value"], "measured": None, "status": "FAIL"})
                findings.append(finding("FAIL", "mark-not-found",
                                        f"at {frame['t']:.3f} s {mk['key']} should be fully visible but no "
                                        f"{'#%02x%02x%02x' % col} pixels were found where it belongs"))
                continue
            if chart_type == "bar":
                y0 = min(p["bbox"][1] for p in parts)
                y1 = max(p["bbox"][3] for p in parts)
                upward = g["top"] <= g["base"]
                y_meas = y0 if upward else y1 + 1
                rows.append(_compare(mk, y_meas, g["top"], ydom, bottom, top, yscale, tolerance_px, findings))
            else:
                big = max(parts, key=lambda p: p["pixels"])
                rows.append(_compare(mk, big["centroid"][1] + 0.5, g.get("cy"), ydom, bottom, top, yscale,
                                     tolerance_px, findings))
                xm = _invert(big["centroid"][0] + 0.5, xdom, left, right, xscale)
                rows[-1]["x_measured"] = round(xm, 6)
    # the baseline the axis scale predicts, found by a Hough transform on the axis colour
    axis = colour_mask(arr, (87, 96, 106), 30.0)
    acc, thetas, rhos = hough_lines(axis, [90.0])
    peak = hough_peaks(acc, thetas, rhos, count=1, min_votes=int(0.5 * (right - left)))
    base_val = 0.0 if (yscale != "log" and ydom[0] <= 0 <= ydom[1]) else ydom[0]
    expected_base = _project(base_val, ydom, bottom, top, yscale)
    base = {"expected_row": round(expected_base, 3)}
    if peak:
        base["found_row"] = peak[0]["rho"]
        base["votes"] = peak[0]["votes"]
        if abs(peak[0]["rho"] - expected_base) > tolerance_px + 0.5:
            findings.append(finding("FAIL", "baseline-moved",
                                    f"at {frame['t']:.3f} s the baseline is at row {peak[0]['rho']:.0f}, the scale "
                                    f"puts it at {expected_base:.1f}"))
    else:
        findings.append(finding("WARN", "baseline-not-found", f"at {frame['t']:.3f} s no horizontal axis line was found"))
    return rows, findings, base


def _compare(mk, y_meas, y_exp, ydom, bottom, top, yscale, tol, findings):
    v_meas = _invert(y_meas, ydom, bottom, top, yscale)
    err_px = abs(y_meas - y_exp) if y_exp is not None else None
    per_px = abs(_invert(bottom - 1, ydom, bottom, top, yscale) - _invert(bottom, ydom, bottom, top, yscale))
    status = "PASS" if err_px is not None and err_px <= tol else "FAIL"
    row = {"key": mk["key"], "expected": mk["value"], "measured": round(v_meas, 6),
           "error_px": None if err_px is None else round(err_px, 3), "data_per_px": round(per_px, 6), "status": status}
    if status == "FAIL":
        findings.append(finding("FAIL", "value-mismatch",
                                f"{mk['key']}: the pixels show {v_meas:.4g}, the data say {mk['value']:.4g} "
                                f"({err_px:.2f} px off; tolerance {tol} px)" if err_px is not None else
                                f"{mk['key']}: could not measure"))
    return row


def cmd_render(args):
    report = load_json(args.report)
    frames = report.get("frames")
    if not frames:
        raise ValueError("the report has no per-frame records; render with --report")
    folder = Path(args.frames_dir)
    files = sorted(folder.glob("frame_*.png"))
    if len(files) != len(frames):
        raise ValueError(f"{len(files)} frames in {folder} but {len(frames)} records in the report")
    picks = set(range(0, len(frames), args.every)) if args.every else set()
    picks |= {0, len(frames) - 1}
    for s in report["schedule"]:
        for edge in (s["start"], s["end"]):
            picks.add(min(range(len(frames)), key=lambda i: abs(frames[i]["t"] - edge)))
    all_rows, findings, bases = [], [], []
    for i in sorted(picks):
        arr = load_rgb(files[i])
        rows, f, base = check_frame(arr, frames[i], report["canvas"], report["chart"], args.tolerance_px)
        all_rows.append({"frame": i, "t": frames[i]["t"], "marks": rows})
        bases.append({"frame": i, **base})
        findings += f
    worst = max((r["error_px"] for fr in all_rows for r in fr["marks"] if r.get("error_px") is not None), default=None)
    out = {"tool": "frame_value_readback", "mode": "render", "status": overall(findings),
           "frames_checked": len(all_rows), "marks_checked": sum(len(fr["marks"]) for fr in all_rows),
           "worst_error_px": worst, "baselines": bases, "frames": all_rows, "findings": findings}
    return out


def _calibration(text, name):
    pairs = []
    for part in text.split(","):
        px, val = part.split(":")
        pairs.append((float(px), float(val)))
    if len(pairs) != 2 or pairs[0][0] == pairs[1][0]:
        raise ValueError(f"{name} needs two distinct pixel:value pairs, e.g. 304:0,40:50")
    return pairs


def cmd_image(args):
    arr = load_rgb(args.image)
    mask = colour_mask(arr, hex_rgb(args.colour), args.colour_tolerance)
    if args.region:
        x0, y0, x1, y1 = (int(v) for v in args.region.split(","))
        keep = mask.copy() * False
        keep[y0:y1 + 1, x0:x1 + 1] = mask[y0:y1 + 1, x0:x1 + 1]
        mask = keep
    comps, _ = label_components(mask)
    comps = [c for c in comps if c["pixels"] >= args.min_pixels]
    (py0, v0), (py1, v1) = _calibration(args.y_cal, "--y-cal")
    xcal = _calibration(args.x_cal, "--x-cal") if args.x_cal else None
    out = []
    for c in sorted(comps, key=lambda c: c["centroid"][0]):
        y_px = c["bbox"][1] if args.kind == "bar" else c["centroid"][1] + 0.5
        rec = {"label": c["label"], "pixels": c["pixels"], "bbox": c["bbox"],
               "y_value": round(v0 + (y_px - py0) * (v1 - v0) / (py1 - py0), 6)}
        if xcal:
            (px0, xv0), (px1, xv1) = xcal
            xp = c["centroid"][0] + 0.5
            rec["x_value"] = round(xv0 + (xp - px0) * (xv1 - xv0) / (px1 - px0), 6)
        else:
            rec["x_centre_px"] = round(c["centroid"][0] + 0.5, 3)
        out.append(rec)
    findings = [] if out else [finding("WARN", "no-marks", "no components of that colour were found")]
    return {"tool": "frame_value_readback", "mode": "image", "status": overall(findings), "kind": args.kind,
            "components": out, "findings": findings,
            "note": "component labels are local to this image; match marks across images by position or key"}


def cmd_lines(args):
    arr = load_rgb(args.image)
    mask = colour_mask(arr, hex_rgb(args.colour), args.colour_tolerance)
    acc, thetas, rhos = hough_lines(mask)
    return {"tool": "frame_value_readback", "mode": "lines", "status": "PASS",
            "pixels": int(mask.sum()), "lines": hough_peaks(acc, thetas, rhos, args.peaks, args.min_votes),
            "note": "theta 90 is a horizontal line at row rho; theta 0 is a vertical line at column rho"}


def _self_test():
    import numpy as np
    import shutil
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import _chart_model as cm
    from chart_transition_render import draw_frame, render, _frame_record, MARK
    # labelling: an L shape and a diagonal pair (8-connected) versus 4-connected
    m = np.zeros((6, 6), bool)
    m[0, 0:3] = True
    m[1:4, 0] = True
    m[4, 1] = True
    m[5, 5] = True
    c8, lab8 = label_components(m, 8)
    c4, _ = label_components(m, 4)
    assert len(c8) == 2 and len(c4) == 3 and c8[0]["pixels"] == 7 and lab8[4, 1] == lab8[0, 0]
    # Hough: one horizontal line at row 7 and one vertical at column 3
    h = np.zeros((20, 30), bool)
    h[7, 2:28] = True
    h[2:18, 3] = True
    acc, th, rh = hough_lines(h)
    peaks = hough_peaks(acc, th, rh, 2, 5)
    got = sorted((p["theta_deg"], p["rho"]) for p in peaks)
    # a short line votes equally in neighbouring angle bins; one bin either side is the same line
    assert got[0] == (-90.0, -7.0) and abs(got[1][0]) <= 1.0 and got[1][1] == 3.0, got
    # a rendered bar frame reads back to its data within a pixel, and a shifted frame is caught
    spec = {"chart": {"type": "bar", "key": "id", "y": {"field": "v"}, "width": 320, "height": 200},
            "before": {"rows": [{"id": "a", "v": 12}, {"id": "b", "v": 27}, {"id": "c", "v": 33}]},
            "after": {"rows": [{"id": "a", "v": 18}, {"id": "b", "v": 41}, {"id": "c", "v": 30}]}}
    model, plan, states = render(spec, fps=10, scale=2)
    last = states[-1]
    rec = _frame_record(model, last, None)
    canvas = {"plot": list(model.plot), "y_scale": "linear", "x_scale": "band", "mark_colour": MARK, "colours": {}}
    arr = np.asarray(draw_frame(model, last, 2), dtype=np.int16)
    rows, f, base = check_frame(arr, rec, canvas, "bar")
    assert all(r["status"] == "PASS" for r in rows) and len(rows) == 3, rows
    assert "found_row" in base and abs(base["found_row"] - base["expected_row"]) <= 1.0, base
    shifted = np.roll(arr, 6, axis=0)
    rows2, f2, _ = check_frame(shifted, rec, canvas, "bar")
    assert any(x["code"] == "value-mismatch" for x in f2) and any(x["code"] == "baseline-moved" for x in f2)
    # points: centre read back on both axes
    pspec = {"chart": {"type": "point", "key": "id", "x": {"field": "x"}, "y": {"field": "y"}, "width": 300, "height": 220},
             "before": {"rows": [{"id": "p", "x": 1, "y": 4}, {"id": "q", "x": 6, "y": 9}]},
             "after": {"rows": [{"id": "p", "x": 2, "y": 5}, {"id": "q", "x": 7, "y": 8}]}}
    pm, _, pst = render(pspec, fps=10, scale=2)
    prec = _frame_record(pm, pst[-1], None)
    pcanvas = {**canvas, "plot": list(pm.plot)}
    prows, pf, _ = check_frame(np.asarray(draw_frame(pm, pst[-1], 2), dtype=np.int16), prec, pcanvas, "point")
    assert all(r["status"] == "PASS" for r in prows), prows
    return {"tool": "frame_value_readback", "status": "PASS",
            "checked": ["8 vs 4 connectivity", "Hough horizontal and vertical", "bar values from pixels",
                        "shifted frame caught", "baseline by Hough", "point centres"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("render", help="check rendered frames against the render report")
    p.add_argument("--report", required=True)
    p.add_argument("--frames-dir", required=True)
    p.add_argument("--every", type=int, default=0, help="also check every Nth frame")
    p.add_argument("--tolerance-px", type=float, default=1.5)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("image", help="digitise marks of one colour from a chart image")
    p.add_argument("image")
    p.add_argument("--colour", required=True)
    p.add_argument("--kind", choices=("bar", "point"), default="bar")
    p.add_argument("--y-cal", required=True, help="two pixel-row:value pairs, e.g. 304:0,40:50")
    p.add_argument("--x-cal", help="two pixel-column:value pairs for point charts")
    p.add_argument("--region", help="x0,y0,x1,y1 plot region to search")
    p.add_argument("--colour-tolerance", type=float, default=40.0)
    p.add_argument("--min-pixels", type=int, default=6)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("lines", help="Hough peaks of one colour")
    p.add_argument("image")
    p.add_argument("--colour", required=True)
    p.add_argument("--peaks", type=int, default=4)
    p.add_argument("--min-votes", type=int, default=20)
    p.add_argument("--colour-tolerance", type=float, default=30.0)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    sub.add_parser("self-test")
    args = parser.parse_args()
    if args.command == "self-test":
        emit_json(_self_test())
        return 0
    out = {"render": cmd_render, "image": cmd_image, "lines": cmd_lines}[args.command](args)
    sources = [getattr(args, "report", None), getattr(args, "image", None)]
    emit_json(out, args.output, args.force, sources=sources)
    return 1 if out["status"] == "FAIL" else 0


if __name__ == "__main__":
    run_cli(main)

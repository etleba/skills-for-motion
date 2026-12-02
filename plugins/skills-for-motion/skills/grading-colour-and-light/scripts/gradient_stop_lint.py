#!/usr/bin/env python3
"""Check an animated gradient: stop structure through time, the colours between stops, and the change per frame.

Each frame lists stops with an id, a position and a colour. Structure: frame times must increase; ids
must be unique; a stop placed before an earlier one is raised to it, as CSS does, and reported; equal
positions are reported as hard stops (often intended); positions outside 0..1 are reported, since hosts
treat them differently. Across frames: stops that appear or disappear, and stops that cross each
other (their order by position changes), are reported, because both make the gradient jump unless
they are the intended event.

Colour: every frame is sampled across its length in the stated interpolation space (as colour_interpolate.py
does it, with hue handling in polar spaces), reporting lightness dips between stops, near-grey passages,
samples outside the output gamut, and the widest band of identical 8-bit colour at the delivered width,
which is where banding shows. Time: the largest per-position change between consecutive frames, as
deltaEOK per frame and per second. --render writes a strip image, one row per frame, to look at.

Usage:
  gradient_stop_lint.py spec.json [--render strip.png] [--output r.json [--force]]
  gradient_stop_lint.py --self-test
Spec: {"frames": [{"t": 0, "stops": [{"id": "a", "position": 0, "colour": "#0b132b"},
                                     {"id": "b", "position": 1, "colour": "#5bc0be"}]}, ...],
       "space": "oklab", "hue": "shorter", "width_px": 1280, "samples": 256,
       "max_change_per_s": 0.6}
Requires numpy (Pillow for --render).
"""
from __future__ import annotations

import argparse
import sys

import numpy as np

import _colour_core as cc
from _colour_io import emit_json, finding, finite, load_json, overall, write_image
from colour_interpolate import path


def structure(frames):
    rows, findings = [], []
    times = [finite(f.get("t", i), f"frames[{i}].t") for i, f in enumerate(frames)]
    if any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError("frame times must strictly increase")
    previous_ids, previous_order = None, None
    for i, frame in enumerate(frames):
        stops = frame.get("stops") or []
        if len(stops) < 2:
            raise ValueError(f"frame {i} needs at least two stops")
        ids = [str(s["id"]) if "id" in s else f"#{j}" for j, s in enumerate(stops)]
        if len(set(ids)) != len(ids):
            findings.append(finding("FAIL", "duplicate-id", "two stops share an id", frame=i, ids=ids))
        if any("id" not in s for s in stops):
            findings.append(finding("WARN", "positional-id", "stops without ids are matched by list position", frame=i))
        positions, corrected, hard, outside = [], [], [], []
        for j, s in enumerate(stops):
            p = finite(s["position"], f"frames[{i}].stops[{j}].position")
            if positions and p < positions[-1]:
                corrected.append({"id": ids[j], "given": p, "used": positions[-1]})
                p = positions[-1]
            if positions and p == positions[-1]:
                hard.append(ids[j])
            if not 0 <= p <= 1:
                outside.append({"id": ids[j], "position": p})
            positions.append(p)
        if corrected:
            findings.append(finding("WARN", "stop-order-corrected", "a stop sits before an earlier one; it is raised to "
                                    "the earlier position, as CSS does", frame=i, stops=corrected))
        order = [x for _, x in sorted(zip([finite(s["position"], "position") for s in stops], ids))]
        if previous_ids is not None and set(ids) != set(previous_ids):
            findings.append(finding("WARN", "stop-identity-change", "stops appear or disappear between frames",
                                    frame=i, added=sorted(set(ids) - set(previous_ids)),
                                    removed=sorted(set(previous_ids) - set(ids))))
        elif previous_order is not None and order != previous_order:
            findings.append(finding("WARN", "stop-crossing", "stops change order between frames", frame=i,
                                    before=previous_order, after=order))
        previous_ids, previous_order = ids, order
        rows.append({"t": times[i], "ids": ids, "positions": positions, "hard_stops": hard, "outside_0_1": outside})
    return times, rows, findings


def sample_frame(frame, positions, space, hue, n):
    """Colours across one frame's gradient -> (Oklch N x 3, sRGB N x 3, in_gamut N)."""
    keys = []
    for s, p in zip(frame["stops"], positions):
        values, sp, alpha = cc.colour_from_spec(s.get("colour", s.get("color")))
        keys.append({"t": p, "values": values, "space": sp, "alpha": alpha})
    lo, hi = min(0.0, positions[0]), max(1.0, positions[-1])
    xs = np.linspace(0.0, 1.0, n)
    if positions[-1] == positions[0]:
        keys[-1]["t"] = positions[0] + 1e-9
    values, _ = path(keys, space, hue, True, None, np.clip(xs, lo, hi))
    srgb = cc.convert(values, space, "srgb")
    fits = cc.in_gamut(srgb, "srgb")
    return cc.convert(values, space, "oklch"), np.clip(srgb, 0, 1), fits


def colour_checks(frames, rows, spec):
    space = cc.space_name(spec.get("space", "srgb"))
    hue = spec.get("hue", "shorter")
    n = int(spec.get("samples", 256))
    width = int(spec.get("width_px", n))
    if not 8 <= n <= 8192 or not 8 <= width <= 16384:
        raise ValueError("samples and width_px must be 8..8192 and 8..16384")
    findings, sampled, strips = [], [], []
    for i, (frame, row) in enumerate(zip(frames, rows)):
        ok, srgb, fits = sample_frame(frame, row["positions"], space, hue, n)
        xs = np.linspace(0, 1, n)
        parsed = [cc.colour_from_spec(s.get("colour", s.get("color"))) for s in frame["stops"]]
        stop_ok = np.array([cc.convert(v, sp, "oklch") for v, sp, _ in parsed])
        line = np.interp(xs, row["positions"], stop_ok[:, 0])
        dip = max(0.0, float(np.max(line - ok[:, 0])))
        grey = bool(stop_ok[:, 1].min() > 0.04 and (ok[:, 1] < 0.25 * stop_ok[:, 1].min()).any())
        wide = _quantise(frame, row, space, hue, width)
        sampled.append(ok)
        strips.append(srgb)
        row.update({"lightness_dip": round(dip, 4), "near_grey": grey, "out_of_gamut_samples": int((~fits).sum()),
                    "widest_8bit_band_px": wide})
        if dip > finite(spec.get("max_lightness_dip", 0.05), "max_lightness_dip", 0):
            findings.append(finding("WARN", "lightness-dip", "the gradient darkens between stops", frame=i, dip=round(dip, 4)))
        if grey:
            findings.append(finding("WARN", "near-grey-passage", "the gradient passes near grey between chromatic stops", frame=i))
        if (~fits).any():
            findings.append(finding("WARN", "out-of-gamut", "part of the gradient falls outside sRGB and will clip",
                                    frame=i, samples=int((~fits).sum())))
        if spec.get("max_band_px") is not None and wide > finite(spec["max_band_px"], "max_band_px", 1):
            findings.append(finding("WARN", "banding", "a wide run of identical 8-bit colour at delivered width",
                                    frame=i, widest_px=wide))
    return sampled, strips, findings


def _quantise(frame, row, space, hue, width):
    _, srgb, _ = sample_frame(frame, row["positions"], space, hue, width)
    codes = np.round(srgb * 255).astype(int)
    changes = np.any(np.diff(codes, axis=0) != 0, axis=1)
    edges = np.flatnonzero(np.concatenate([[True], changes, [True]]))
    return int(np.diff(edges).max())


def analyse(spec, render=None, force=False):
    frames = spec.get("frames")
    if not isinstance(frames, list) or not frames:
        raise ValueError("frames must be a non-empty list")
    times, rows, findings = structure(frames)
    sampled, strips, colour_findings = colour_checks(frames, rows, spec)
    findings += colour_findings
    changes = []
    for i in range(1, len(sampled)):
        d = cc.delta_eok(cc.from_polar(sampled[i - 1]), cc.from_polar(sampled[i]))
        dt = times[i] - times[i - 1]
        worst = int(np.argmax(d))
        changes.append({"from_t": times[i - 1], "to_t": times[i], "max_deltaEOK": round(float(d[worst]), 4),
                        "per_s": round(float(d[worst] / dt), 4), "at_position": round(worst / (len(d) - 1), 4)})
    if spec.get("max_change_per_s") is not None and changes:
        limit = finite(spec["max_change_per_s"], "max_change_per_s", 0)
        fast = [c for c in changes if c["per_s"] > limit]
        if fast:
            findings.append(finding("FAIL", "change-rate", "a position changes colour faster than the authored limit",
                                    limit=limit, intervals=fast))
    report = {"tool": "gradient_stop_lint", "space": cc.space_name(spec.get("space", "srgb")), "frames": rows,
              "frame_changes": changes, "findings": findings, "status": overall(findings),
              "note": "Structure and sampled colour are checked here; look at the rendered gradient at speed and size."}
    if render:
        height = int(spec.get("row_px", 12))
        image = np.repeat(np.stack(strips), height, axis=0)
        report["render"] = write_image(render, image, force=force)
    return report


def _self_test():
    import tempfile
    from pathlib import Path
    from _colour_io import read_image

    def frame(t, a, b, pa=0.0, pb=1.0, ids=("a", "b")):
        return {"t": t, "stops": [{"id": ids[0], "position": pa, "colour": a}, {"id": ids[1], "position": pb, "colour": b}]}

    plain = analyse({"frames": [frame(0, "#ff0000", "#00ff00"), frame(1, "#ff0000", "#00ff00")], "space": "srgb"})
    assert any(f["code"] == "lightness-dip" for f in plain["findings"]), plain["findings"]
    smooth = analyse({"frames": [frame(0, "#ff0000", "#00ff00")], "space": "oklab"})
    assert not any(f["code"] == "lightness-dip" for f in smooth["findings"]), smooth["findings"]
    crossing = analyse({"frames": [frame(0, "#000000", "#ffffff", 0.2, 0.8), frame(1, "#000000", "#ffffff", 0.8, 0.2)],
                        "space": "oklab"})
    codes = {f["code"] for f in crossing["findings"]}
    assert {"stop-order-corrected", "stop-crossing"} <= codes, codes
    assert crossing["frames"][1]["positions"] == [0.8, 0.8] and crossing["frames"][1]["hard_stops"] == ["b"]
    swap = analyse({"frames": [frame(0, "#000000", "#ffffff"), frame(0.1, "#000000", "#ffffff", ids=("a", "c"))],
                    "max_change_per_s": 1.0})
    assert any(f["code"] == "stop-identity-change" for f in swap["findings"])
    fast = analyse({"frames": [frame(0, "#000000", "#ffffff"), frame(0.1, "#ffffff", "#000000")], "max_change_per_s": 1.0})
    assert any(f["code"] == "change-rate" for f in fast["findings"]) and fast["status"] == "FAIL"
    banded = analyse({"frames": [frame(0, "#202020", "#282828")], "width_px": 1280, "max_band_px": 40})
    assert banded["frames"][0]["widest_8bit_band_px"] >= 140 and any(f["code"] == "banding" for f in banded["findings"])
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "strip.png"
        analyse({"frames": [frame(0, "#0b132b", "#5bc0be"), frame(1, "#5bc0be", "#0b132b")], "width_px": 64,
                 "samples": 64, "row_px": 4}, render=out)
        image, _ = read_image(out)
        assert image.shape == (8, 64, 3)
    try:
        analyse({"frames": [frame(1, "#000", "#fff"), frame(0, "#000", "#fff")]})
        raise AssertionError("decreasing frame times accepted")
    except ValueError:
        pass
    return {"status": "PASS", "srgb_dip": plain["frames"][0]["lightness_dip"],
            "oklab_dip": smooth["frames"][0]["lightness_dip"], "widest_band": banded["frames"][0]["widest_8bit_band_px"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("spec", nargs="?")
    parser.add_argument("--render")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        emit_json(_self_test())
        return 0
    if not args.spec:
        parser.error("give a spec JSON or --self-test")
    try:
        report = analyse(load_json(args.spec), args.render, args.force)
    except (ValueError, KeyError, TypeError, FileExistsError) as exc:
        emit_json({"tool": "gradient_stop_lint", "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, args.output, args.force, sources=[args.spec])
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())

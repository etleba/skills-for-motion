#!/usr/bin/env python3
"""Find the period a set of cycles really shares, and check that a loop closes across its wrap: value,
velocity and acceleration, on real samples, with repeated end frames, angle wrap, quaternion sign and
per-cycle drift handled explicitly.

Modes (JSON field "mode"):

  components  periodic parts given by period_s or frequency_hz (decimal strings are read exactly), with
              optional phase_cycles, amplitude and waveform (sine, triangle). Reports the exact common period
              as a fraction, the cycles each part makes in it, and whether a requested loop_duration closes
              every part. For a duration that does not, it suggests the nearest closing frequency per part
              (never zero cycles) and the duration change instead. With fps it samples the summed signal on
              frames t = i/fps, i < N, and checks the wrap step against the steps inside the loop.
  channels    sampled channels {"name": [values]} (scalars, vectors or quaternions) at a common fps, with
              convention "open" (the frame after the last is the first; the default) or "closed" (the last
              frame repeats the first and will be dropped on delivery). Optional per-channel wrap (360 for
              degrees), kind "quaternion" (q and -q are the same orientation) and carry true for state that is
              meant to accumulate (reports drift per cycle and after `repeats` cycles).
  tiles       scrolling tiled layers [{name, tile_width, speed}] over loop_duration: travel = speed x
              duration must be a whole number of tiles; suggests closing speeds, the parallax ratios that
              snapping would change, and the shortest duration that closes every layer as is.

The older input {"samples": [{"t", "value"}], "expected_period"} is still read as channels with times; a
final sample at t = start + period is reported as a repeated endpoint.
"""
from __future__ import annotations

import argparse
import math
import statistics
import sys
from fractions import Fraction
from functools import reduce
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _proc_io import emit_json, finding, finite, integer, load_json, overall  # noqa: E402

TOOL = "loop_phase"


# ---------------------------------------------------------------- exact periods
def exact(value, name, max_denominator):
    """A Fraction from a decimal string (exact) or a number (via its shortest decimal repr, then bounded)."""
    if isinstance(value, str):
        try:
            frac = Fraction(value.strip())
        except (ValueError, ZeroDivisionError) as exc:
            raise ValueError(f"{name} must be a number or decimal string") from exc
    else:
        frac = Fraction(repr(finite(value, name))).limit_denominator(max_denominator)
    if frac <= 0:
        raise ValueError(f"{name} must be positive")
    return frac


def lcm_fractions(fracs):
    """Least common multiple of positive rationals: lcm(numerators) / gcd(denominators)."""
    num = reduce(lambda a, b: a * b // math.gcd(a, b), (f.numerator for f in fracs))
    den = reduce(math.gcd, (f.denominator for f in fracs))
    return Fraction(num, den)


def component_value(comp, t, derivative=0):
    a, f, ph = comp["amplitude"], float(1 / comp["period"]), comp["phase_cycles"]
    x = 2 * math.pi * (f * t + ph)
    if comp["waveform"] == "sine":
        w = 2 * math.pi * f
        return [a * math.sin(x), a * w * math.cos(x), -a * w * w * math.sin(x)][derivative]
    # triangle in [-1, 1], period 1 in u
    u = (f * t + ph) % 1.0
    if derivative == 0:
        return a * (4 * u - 1 if u < 0.5 else 3 - 4 * u)
    if derivative == 1:
        return a * f * (4 if u < 0.5 else -4)
    return 0.0


def mode_components(spec):
    max_den = integer(spec.get("max_denominator", 1000), "max_denominator", 1, 10 ** 9)
    comps = spec.get("components")
    if not isinstance(comps, list) or not comps:
        if "frequencies" in spec:                    # the older loop-period input
            comps = [{"frequency_hz": f} for f in spec["frequencies"]]
        else:
            raise ValueError("components must be a non-empty array")
    parts = []
    for i, c in enumerate(comps):
        name = c.get("name", f"c{i}")
        if ("period_s" in c) == ("frequency_hz" in c):
            raise ValueError(f"{name}: give exactly one of period_s or frequency_hz")
        period = exact(c["period_s"], f"{name}.period_s", max_den) if "period_s" in c else \
            1 / exact(c["frequency_hz"], f"{name}.frequency_hz", max_den)
        waveform = c.get("waveform", "sine")
        if waveform not in ("sine", "triangle"):
            raise ValueError(f"{name}.waveform must be sine or triangle")
        parts.append({"name": name, "period": period, "phase_cycles": finite(c.get("phase_cycles", 0), "phase_cycles"),
                      "amplitude": finite(c.get("amplitude", 1), "amplitude"), "waveform": waveform})
    common = lcm_fractions([p["period"] for p in parts])
    findings = []
    report = {"tool": TOOL, "mode": "components", "common_period_s": float(common),
              "common_period_exact": f"{common.numerator}/{common.denominator}",
              "parts": [{"name": p["name"], "period_s": float(p["period"]), "cycles_in_common_period":
                         int(common / p["period"])} for p in parts]}
    longest = finite(spec.get("max_loop_s", 60), "max_loop_s", 0)
    if common > longest:
        findings.append(finding("WARN", "quasi-periodic-in-practice", "the parts only realign after longer than "
                                "max_loop_s: treat the motion as non-repeating for this delivery, or round the "
                                "periods to a shared base", common_period_s=float(common), max_loop_s=longest))
    if "loop_duration" in spec:
        duration = exact(spec["loop_duration"], "loop_duration", max_den)
        closing = []
        for p in parts:
            cycles = duration / p["period"]
            ok = cycles.denominator == 1
            row = {"name": p["name"], "cycles": float(cycles), "closes": ok}
            if not ok:
                nearest = max(1, round(float(cycles)))
                row["nearest_closing_frequency_hz"] = nearest / float(duration)
                row["frequency_change_pct"] = 100 * (nearest / float(cycles) - 1)
                if round(float(cycles)) == 0:
                    row["note"] = "fewer than half a cycle fits: one full cycle is the slowest that closes"
            closing.append(row)
        report["loop_duration_s"] = float(duration)
        report["closure"] = closing
        bad = [r["name"] for r in closing if not r["closes"]]
        if bad:
            findings.append(finding("FAIL", "parts-do-not-close", "these parts end mid-cycle at the loop duration: "
                                    "use the suggested frequencies, or change the duration to a multiple of the "
                                    "common period", parts=bad, common_period_s=float(common)))
        if "fps" in spec:
            fps = exact(spec["fps"], "fps", max_den)
            frames = duration * fps
            if frames.denominator != 1:
                findings.append(finding("FAIL", "frames-do-not-divide", "loop_duration x fps is not a whole number "
                                        "of frames, so the delivered loop cannot repeat on a frame",
                                        frames=float(frames)))
            else:
                n = int(frames)
                times = [i / float(fps) for i in range(n)]
                signal = [sum(component_value(p, t) for p in parts) for t in times]
                report["sampled"] = wrap_metrics(signal, None, float(fps), "open")
                report["sampled"]["frames"] = n
                vel = [sum(component_value(p, t, 1) for p in parts) for t in (0.0, float(duration))]
                acc = [sum(component_value(p, t, 2) for p in parts) for t in (0.0, float(duration))]
                report["derivatives_at_wrap"] = {"velocity_start_end": vel, "acceleration_start_end": acc}
                if abs(vel[0] - vel[1]) > 1e-6 * max(1.0, abs(vel[0])):
                    findings.append(finding("FAIL", "velocity-jump", "speed differs across the wrap", values=vel))
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- sampled channels
def as_vectors(values, name, kind):
    rows = []
    for i, v in enumerate(values):
        if isinstance(v, list):
            rows.append([finite(x, f"{name}[{i}]") for x in v])
        else:
            rows.append([finite(v, f"{name}[{i}]")])
    if len({len(r) for r in rows}) != 1:
        raise ValueError(f"{name}: every sample needs the same length")
    if kind == "quaternion" and len(rows[0]) != 4:
        raise ValueError(f"{name}: quaternion samples need four components")
    return rows


def step(a, b, wrap=None, kind=None):
    if kind == "quaternion":
        d = abs(sum(x * y for x, y in zip(a, b)))
        return 2 * math.degrees(math.acos(min(1.0, d)))           # rotation angle, sign-free
    total = 0.0
    for x, y in zip(a, b):
        d = y - x
        if wrap:
            d = (d + wrap / 2) % wrap - wrap / 2
        total += d * d
    return math.sqrt(total)


def wrap_metrics(values, wrap, fps, convention, kind=None):
    rows = values if isinstance(values[0], list) else [[v] for v in values]
    findings = []
    if convention == "closed":
        end_gap = step(rows[-1], rows[0], wrap, kind)
        rows = rows[:-1]
    else:
        end_gap = None
    n = len(rows)
    if n < 3:
        raise ValueError("a loop needs at least three distinct frames")
    steps = [step(rows[i], rows[(i + 1) % n], wrap, kind) for i in range(n)]
    inner, wrap_step = steps[:-1], steps[-1]
    median = statistics.median(inner)
    ratio = wrap_step / median if median > 0 else (0.0 if wrap_step == 0 else math.inf)
    # second differences around the cycle (scalars and vectors; quaternions use the angle series)
    if kind == "quaternion":
        accel = [steps[i] - steps[i - 1] for i in range(n)]
    else:
        def d(i, j):
            out = []
            for x, y in zip(rows[i % n], rows[j % n]):
                e = y - x
                if wrap:
                    e = (e + wrap / 2) % wrap - wrap / 2
                out.append(e)
            return out
        accel = [math.sqrt(sum((p - q) ** 2 for p, q in zip(d(i, i + 1), d(i - 1, i)))) for i in range(n)]
    inner_acc = statistics.median(accel[1:-1]) if n > 3 else 0.0
    seam_acc = max(accel[0], accel[-1])
    out = {"frames_in_cycle": n, "median_step": median, "wrap_step": wrap_step, "wrap_to_median_step": ratio,
           "max_inner_step": max(inner), "speed_per_second_at_wrap": wrap_step * fps if fps else None,
           "wrap_acceleration": seam_acc, "median_inner_acceleration": inner_acc}
    if end_gap is not None:
        out["closed_endpoint_gap"] = end_gap
    if convention == "open" and wrap_step <= 1e-9 * max(1.0, median) and median > 0:
        findings.append(finding("FAIL", "repeated-endpoint", "the last frame equals the first: the opening state "
                                "shows twice per cycle, a visible hitch; drop the last frame"))
    elif ratio > 2.0:
        findings.append(finding("FAIL", "position-pop", "the wrap step is more than twice the typical step",
                                ratio=ratio))
    elif ratio < 0.5 and median > 0:
        findings.append(finding("WARN", "speed-dip-at-wrap", "motion slows at the wrap (the step there is under "
                                "half the typical step): check for a near-duplicate frame or an ease to rest"))
    if inner_acc > 0 and seam_acc > 4 * inner_acc and max(inner) > 0:
        findings.append(finding("WARN", "acceleration-kink", "position closes but the change of speed at the wrap "
                                "is far larger than inside the loop; match velocity across the wrap",
                                wrap_acceleration=seam_acc, inner=inner_acc))
    out["findings"] = findings
    return out


def mode_channels(spec):
    channels = spec.get("channels")
    legacy_period = None
    if channels is None and "samples" in spec:
        channels = {"primary": spec["samples"]}
    if not isinstance(channels, dict) or not channels:
        raise ValueError("channels must be an object of sample lists")
    convention = spec.get("convention", "open")
    if convention not in ("open", "closed"):
        raise ValueError("convention must be open or closed")
    options = spec.get("options", {})
    fps = finite(spec.get("fps", 0), "fps", 0) or None
    findings, reports = [], {}
    for name, raw in channels.items():
        opt = options.get(name, {})
        kind, wrap = opt.get("kind"), opt.get("wrap")
        wrap = finite(wrap, f"{name}.wrap", 0) if wrap is not None else None
        conv = convention
        if raw and isinstance(raw[0], dict):           # [{"t", "value"}] with times
            raw = sorted(raw, key=lambda r: finite(r.get("t"), f"{name}.t"))
            times = [finite(r["t"], f"{name}.t") for r in raw]
            if any(b <= a for a, b in zip(times, times[1:])):
                raise ValueError(f"{name}: times must increase")
            gaps = [b - a for a, b in zip(times, times[1:])]
            if max(gaps) - min(gaps) > 1e-9 * max(gaps):
                findings.append(finding("WARN", "uneven-sampling", f"{name}: samples are unevenly spaced; seam "
                                        "measures assume one frame step"))
            fps = fps or 1 / statistics.median(gaps)
            period = spec.get("expected_period")
            if period is not None and abs(times[-1] - times[0] - finite(period, "expected_period")) < 1e-9:
                conv, legacy_period = "closed", float(period)
            values = [r.get("value", r.get("position", r.get("angle"))) for r in raw]
        else:
            values = raw
        if not isinstance(values, list) or len(values) < 3:
            raise ValueError(f"channel {name} needs at least three samples")
        rows = as_vectors(values, name, kind)
        if kind == "quaternion":
            flips = sum(1 for a, b in zip(rows, rows[1:]) if sum(x * y for x, y in zip(a, b)) < 0)
            if flips:
                findings.append(finding("WARN", "quaternion-sign-flips", f"{name}: {flips} adjacent samples sit in "
                                        "opposite hemispheres; that is a representation flip, not motion; align "
                                        "signs before interpolating"))
        metrics = wrap_metrics(rows, wrap, fps, conv, kind)
        if conv == "closed":
            metrics["delivery"] = "drop the repeated last frame before encoding or looping"
            if legacy_period is not None:
                findings.append(finding("WARN", "repeated-endpoint", f"{name}: the last sample sits at start + "
                                        "period, so it duplicates the first; deliver frames without it"))
        if opt.get("carry"):
            first, last = rows[0], rows[-1 if conv == "open" else -2]
            typical = [b - a for a, b in zip(rows[-2 if conv == "open" else -3], last)]
            drift = [(l + d) - f for f, l, d in zip(first, last, typical)]
            repeats = integer(opt.get("repeats", 10), f"{name}.repeats", 1)
            metrics["drift_per_cycle"] = drift
            metrics["drift_after_repeats"] = [x * repeats for x in drift]
            metrics["repeats"] = repeats
            metrics["findings"] = [f for f in metrics["findings"] if f["code"] != "position-pop"]
            if any(abs(x) > 1e-9 for x in drift):
                findings.append(finding("WARN", "carried-drift", f"{name}: carried state drifts each cycle; reset it "
                                        "behind cover, or let it accumulate only if the design wants a journey",
                                        drift_per_cycle=drift))
        findings.extend(dict(f, channel=name) for f in metrics.pop("findings"))
        reports[name] = metrics
    return {"tool": TOOL, "mode": "channels", "convention": convention, "fps": fps, "channels": reports,
            "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- tiled layers
def mode_tiles(spec):
    max_den = integer(spec.get("max_denominator", 1000), "max_denominator", 1, 10 ** 9)
    layers = spec.get("layers")
    if not isinstance(layers, list) or not layers:
        raise ValueError("layers must be a non-empty array")
    duration = exact(spec.get("loop_duration"), "loop_duration", max_den)
    rows, findings, periods = [], [], []
    for i, layer in enumerate(layers):
        name = layer.get("name", f"layer{i}")
        width = exact(layer.get("tile_width"), f"{name}.tile_width", max_den)
        speed = exact(layer.get("speed"), f"{name}.speed", max_den)
        tiles = speed * duration / width
        periods.append(width / speed)
        row = {"name": name, "travel": float(speed * duration), "tiles_travelled": float(tiles),
               "closes": tiles.denominator == 1}
        if not row["closes"]:
            nearest = max(1, round(float(tiles)))
            row["closing_speed"] = float(nearest * width / duration)
            row["speed_change_pct"] = 100 * (nearest / float(tiles) - 1)
        rows.append(row)
    if len(rows) > 1:
        base = rows[0]
        for r, layer in zip(rows[1:], layers[1:]):
            before = float(exact(layer["speed"], "speed", max_den)) / float(exact(layers[0]["speed"], "speed", max_den))
            after_a = r.get("closing_speed", float(exact(layer["speed"], "speed", max_den)))
            after_b = base.get("closing_speed", float(exact(layers[0]["speed"], "speed", max_den)))
            r["parallax_ratio_to_first"] = before
            r["parallax_ratio_after_snapping"] = after_a / after_b
    common = lcm_fractions(periods)
    big = [r["name"] for r in rows if abs(r.get("speed_change_pct", 0)) > 25]
    if big:
        findings.append(finding("WARN", "large-speed-change", "snapping these layers to close changes their speed by "
                                "more than a quarter, which changes how they read; lengthen the loop, change the "
                                "tile width, or let that layer run on its own longer cycle behind cover", layers=big))
    bad = [r["name"] for r in rows if not r["closes"]]
    if bad:
        findings.append(finding("FAIL", "layers-do-not-close", "these layers stop mid-tile at the wrap: snap their "
                                "speeds (check the parallax ratios still read as depth) or lengthen the loop to the "
                                "common period", layers=bad, common_period_s=float(common)))
    findings.append(finding("PASS", "tile-edges-not-checked", "this checks travel only; the tile image must also "
                            "match across its own left and right edges"))
    return {"tool": TOOL, "mode": "tiles", "loop_duration_s": float(duration), "layers": rows,
            "shortest_duration_closing_all_s": float(common), "findings": findings, "status": overall(findings)}


def analyse(spec):
    mode = spec.get("mode") or ("components" if ("components" in spec or "frequencies" in spec) else
                                "tiles" if "layers" in spec else "channels")
    handlers = {"components": mode_components, "channels": mode_channels, "tiles": mode_tiles}
    if mode not in handlers:
        raise ValueError("mode must be components, channels or tiles")
    return handlers[mode](spec)


def self_test():
    three = analyse({"mode": "components", "components": [{"period_s": 3}, {"period_s": 5}, {"period_s": 7}]})
    assert three["common_period_s"] == 105
    older = analyse({"frequencies": [1, 2, 0.5]})
    assert older["common_period_s"] == 2
    good = analyse({"mode": "components", "components": [{"frequency_hz": "0.5"}, {"frequency_hz": "1.5",
                    "amplitude": 0.3, "phase_cycles": 0.25}], "loop_duration": 2, "fps": 30})
    assert good["status"] == "PASS" and good["sampled"]["frames"] == 60
    bad = analyse({"mode": "components", "components": [{"frequency_hz": "0.7"}], "loop_duration": 2, "fps": 30})
    assert bad["status"] == "FAIL" and abs(bad["closure"][0]["nearest_closing_frequency_hz"] - 0.5) < 1e-12
    slow = analyse({"mode": "components", "components": [{"frequency_hz": "0.1"}], "loop_duration": 2})
    assert slow["closure"][0]["nearest_closing_frequency_hz"] == 0.5          # one cycle, never zero
    n = 48
    circle = [[math.cos(2 * math.pi * i / n), math.sin(2 * math.pi * i / n)] for i in range(n)]
    assert analyse({"channels": {"xy": circle}, "fps": 24})["status"] == "PASS"
    doubled = analyse({"channels": {"xy": circle + [circle[0]]}, "fps": 24})
    assert any(f["code"] == "repeated-endpoint" for f in doubled["findings"])
    legacy = analyse({"samples": [{"t": 0, "value": 0}, {"t": 0.25, "value": 1}, {"t": 0.5, "value": 0},
                                  {"t": 0.75, "value": -1}, {"t": 1, "value": 0}], "expected_period": 1})
    assert legacy["channels"]["primary"]["frames_in_cycle"] == 4 and legacy["status"] == "WARN"
    angle = analyse({"channels": {"spin": [i * 30.0 % 360 for i in range(12)]}, "options": {"spin": {"wrap": 360}},
                     "fps": 12})
    assert angle["status"] == "PASS"
    ramp = analyse({"channels": {"x": [i * 1.0 for i in range(10)]}, "options": {"x": {"carry": True, "repeats": 5}}})
    assert abs(ramp["channels"]["x"]["drift_per_cycle"][0] - 10.0) < 1e-12
    tiles = analyse({"mode": "tiles", "loop_duration": 4, "layers": [{"name": "far", "tile_width": 512, "speed": 128},
                     {"name": "near", "tile_width": 512, "speed": 150}]})
    assert tiles["status"] == "FAIL" and tiles["layers"][0]["closes"] and not tiles["layers"][1]["closes"]
    return {"tool": TOOL, "status": "PASS", "checks": {"common_3_5_7": three["common_period_s"],
                                                       "tiles_shortest": tiles["shortest_duration_closing_all_s"]}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", nargs="?", help="JSON specification (positional form)")
    parser.add_argument("--input", dest="input_flag", help="JSON specification (flag form)")
    parser.add_argument("--output", help="also write the JSON report here; refuses to replace a file without --force")
    parser.add_argument("--force", action="store_true", help="replace an existing --output file")
    parser.add_argument("--pretty", action="store_true", help="accepted for compatibility; reports are always indented")
    parser.add_argument("--self-test", action="store_true", help="run the built-in checks")
    args = parser.parse_args(argv)
    try:
        if args.self_test:
            report = self_test()
        else:
            path = args.input_flag or args.input
            if not path:
                parser.error("provide INPUT/--input or --self-test")
            report = analyse(load_json(path))
        emit_json(report, None if args.self_test else args.output, args.force, [args.input_flag or args.input])
        return 1 if report.get("status") == "FAIL" else 0
    except (ValueError, OSError, AssertionError) as exc:
        emit_json({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

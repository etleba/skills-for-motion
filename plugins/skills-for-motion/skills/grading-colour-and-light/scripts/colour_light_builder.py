#!/usr/bin/env python3
"""Build colour and light motion assets: sampled transitions, animated gradients and light-cue tracks.

Subcommands
  transition   sample a colour transition (two or more keys) in a chosen space with CSS Color 4 hue rules,
               premultiplied alpha and easing; write the samples as JSON, and optionally a swatch strip
               PNG and CSS (an @property + @keyframes animation and a linear-gradient of the same path,
               plus the native `in <space>` form for browsers that interpolate it themselves).
  gradient     an SVG whose gradient stops animate between palettes (two or more, each a list of stops,
               optionally with moving stop positions). SVG and most players interpolate stop colours in
               sRGB, so each stop's path is pre-sampled in the chosen space and written as `values` with
               `keyTimes`; out-of-gamut samples are mapped into sRGB and counted.
  light-cues   expand light events (time, intensity linear or in stops, colour as #hex or kelvin, rise,
               hold, fall, easing) into a keyframe track. Overlapping cues combine by max or by sum above
               the base level instead of interleaving keys; eased segments are densely keyed so a
               linear-interpolating consumer reproduces the shape. --fps also samples every frame (time,
               intensity, linear RGB, display hex) and --strip draws the track as a colour strip.
  palette      the earlier two-colour form (--space srgb|linear, JSON samples with t and color).
  --self-test

Usage
  colour_light_builder.py transition --spec t.json | --start "#e63946" --end "#1d3557" [--space oklch]
      [--hue shorter] [--steps 9] [--easing ease-in-out] --output t.json [--swatch s.png] [--css t.css]
  colour_light_builder.py gradient --spec g.json | --start "#a,#b" --end "#c,#d" [--space oklab]
      [--duration 2] [--width 800 --height 450] --output g.svg
  colour_light_builder.py light-cues --input cues.json [--base 0] [--rise .2 --hold .4 --fall .35]
      [--combine max|sum] [--fps 24 --strip s.png] --output track.json
Requires numpy (Pillow for PNG strips).
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

import _colour_core as cc
from _colour_io import emit_json, finite, load_json, to_hex, write_image, write_text
from colour_interpolate import parse_keys, path

LUMA = np.array([0.2126, 0.7152, 0.0722])


def to_srgb(values, space):
    """A colour in `space` -> (encoded sRGB 0..1, was it in gamut). Out-of-gamut colours are mapped (CSS 4)."""
    srgb = cc.convert(values, space, "srgb")
    if bool(cc.in_gamut(srgb, "srgb")):
        return np.clip(srgb, 0, 1), True
    lch, _ = cc.gamut_map(cc.convert(values, space, "oklch"), "srgb", "css4")
    return np.clip(cc.convert(lch, "oklch", "srgb"), 0, 1), False


def light_rgb(spec):
    """'#hex' -> linear RGB scaled to luminance 1; '3200K' Planckian; 'D5600K' daylight."""
    text = str(spec).strip()
    if text.upper().endswith("K"):
        locus = "daylight" if text.upper().startswith("D") else "planckian"
        return cc.kelvin_to_linear_srgb(float(text.strip("DdKk")), locus)
    values, space, _ = cc.colour_from_spec(text)
    lin = cc.convert(values, space, "srgb-linear")
    y = float(lin @ LUMA)
    if y <= 0:
        raise ValueError(f"light colour {spec} has no luminance")
    return lin / y


# ---------------------------------------------------------------- transition
def transition_spec(args):
    spec = load_json(args.spec) if args.spec else {}
    if args.start and args.end:
        spec.setdefault("keys", [{"t": 0, "colour": args.start}, {"t": 1, "colour": args.end}])
    for key in ("space", "hue", "easing", "steps"):
        value = getattr(args, key, None)
        if value is not None:
            spec[key] = value
    spec.setdefault("space", "oklch")
    spec.setdefault("hue", "shorter")
    if "steps" not in spec and isinstance(spec.get("samples"), int):
        spec["steps"] = spec["samples"]           # the colour_interpolate.py name for the same thing
    spec.setdefault("steps", 9)
    return spec


def sample_transition(spec):
    keys = parse_keys(spec)
    space = cc.space_name(spec["space"])
    steps = int(spec["steps"])
    if steps < 2:
        raise ValueError("steps must be at least 2")
    t0, t1 = keys[0]["t"], keys[-1]["t"]
    times = [t0 + (t1 - t0) * i / (steps - 1) for i in range(steps)]
    ease = cc.easing(spec.get("easing"))
    values, alphas = path(keys, space, spec["hue"], spec.get("premultiplied", True), ease, times)
    samples, outside = [], 0
    for t, v, a in zip(times, values, alphas):
        srgb, inside = to_srgb(v, space)
        outside += not inside
        samples.append({"t": round(t, 6), "colour": to_hex(srgb, a), "values": np.round(v, 6).tolist(),
                        "alpha": round(float(a), 4), "in_srgb_gamut": inside})
    return samples, outside, space


def css_for(samples, spec, name):
    first = samples[0]["colour"]
    frames = "\n".join(f"  {100 * i / (len(samples) - 1):.3f}% {{ --{name}: {s['colour']}; }}"
                       for i, s in enumerate(samples))
    stops = ", ".join(f"{s['colour']} {100 * i / (len(samples) - 1):.2f}%" for i, s in enumerate(samples))
    native_space = {"oklch": "oklch", "oklab": "oklab", "srgb": "srgb", "srgb-linear": "srgb-linear",
                    "lab-d50": "lab", "lch-d50": "lch", "display-p3": "display-p3", "xyz-d65": "xyz-d65"}
    native = native_space.get(cc.space_name(spec["space"]))
    hue_clause = f" {spec['hue']} hue" if native in ("oklch", "lch") and spec["hue"] != "shorter" else ""
    lines = [f"/* Pre-sampled in {spec['space']}: identical in every browser. */",
             f"@property --{name} {{ syntax: '<color>'; inherits: false; initial-value: {first}; }}",
             f"@keyframes {name} {{\n{frames}\n}}",
             f".{name}-gradient {{ background: linear-gradient(90deg, {stops}); }}"]
    if native:
        lines.append(f"/* Native CSS Color 4 interpolation (needs browser support; easing between the two "
                     f"end keys is not applied here): */\n.{name}-native {{ background: linear-gradient("
                     f"in {native}{hue_clause} 90deg, {samples[0]['colour']}, {samples[-1]['colour']}); }}")
    return "\n".join(lines) + "\n"


def swatch(samples, path_out, force, height=80, width=48):
    rows = np.zeros((height, width * len(samples), 3))
    for i, s in enumerate(samples):
        values, _, _ = cc.colour_from_spec(s["colour"][:7])
        rows[:, i * width:(i + 1) * width] = values
    return write_image(path_out, rows, force=force)


def transition(args):
    spec = transition_spec(args)
    samples, outside, space = sample_transition(spec)
    report = {"space": space, "hue": spec["hue"], "easing": spec.get("easing", "linear"), "samples": samples,
              "out_of_srgb_gamut": outside}
    outputs = []
    if args.swatch:
        outputs.append(swatch(samples, args.swatch, args.force))
    if args.css:
        outputs.append(write_text(args.css, css_for(samples, spec, args.name), args.force))
    report["outputs"] = outputs
    return report


def palette(args):
    """The earlier interface: two colours, sRGB or linear-light mixing, samples with 't' and 'color'."""
    spec = {"keys": [{"t": 0, "colour": args.start}, {"t": 1, "colour": args.end}],
            "space": "srgb-linear" if args.space == "linear" else "srgb", "hue": "shorter",
            "steps": max(2, args.steps), "premultiplied": False}
    samples, _, space = sample_transition(spec)
    return {"space": args.space, "samples": [{"t": s["t"], "color": s["colour"]} for s in samples]}


# ---------------------------------------------------------------- animated SVG gradient
def gradient_spec(args):
    spec = load_json(args.spec) if args.spec else {}
    if args.start and args.end:
        starts = [s.strip() for s in args.start.split(",")]
        ends = [s.strip() for s in args.end.split(",")]
        if len(starts) != len(ends):
            raise ValueError("start/end stop counts must match")
        spec.setdefault("palettes", [starts, ends])
        spec.setdefault("space", "srgb")          # the earlier tool's behaviour: plain sRGB between two palettes
    for key in ("space", "hue", "easing", "duration", "width", "height", "samples", "angle"):
        value = getattr(args, key, None)
        if value is not None:
            spec[key] = value
    palettes = spec.get("palettes")
    if not palettes or len(palettes) < 2 or len({len(p) for p in palettes}) != 1:
        raise ValueError("give two or more palettes with the same number of stops")
    return spec


def gradient(args):
    spec = gradient_spec(args)
    palettes = spec["palettes"]
    stops = len(palettes[0])
    space = cc.space_name(spec.get("space", "oklab"))
    times = spec.get("times") or [i / (len(palettes) - 1) for i in range(len(palettes))]
    if len(times) != len(palettes) or any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError("times must rise and match the palettes")
    positions = spec.get("positions") or [[i / max(1, stops - 1) for i in range(stops)]] * len(palettes)
    duration = finite(float(spec.get("duration", 1.0)), "duration", 0.001)
    samples = int(spec.get("samples", 2 if space == "srgb" else 12))
    span = times[-1] - times[0]
    t_samples = [times[0] + span * i / (samples * (len(palettes) - 1)) for i in range(samples * (len(palettes) - 1) + 1)]
    key_times = [(t - times[0]) / span for t in t_samples]
    if spec.get("alternate"):
        t_samples = t_samples + t_samples[-2::-1]
        key_times = [k / 2 for k in key_times] + [0.5 + (1 - k) / 2 for k in key_times[-2::-1]]
        duration *= 2
    angle = math.radians(float(spec.get("angle", 0)))
    x1, y1 = 0.5 - 0.5 * math.cos(angle), 0.5 - 0.5 * math.sin(angle)
    x2, y2 = 0.5 + 0.5 * math.cos(angle), 0.5 + 0.5 * math.sin(angle)
    repeat = spec.get("repeat", "1")
    fill = "" if str(repeat) == "indefinite" else ' fill="freeze"'
    timing = " ".join(f"{k:.5f}" for k in key_times)
    out_of_gamut = 0
    stop_markup = []
    for s in range(stops):
        keys = parse_keys({"keys": [{"t": t, "colour": p[s]} for t, p in zip(times, palettes)]})
        values, _ = path(keys, space, spec.get("hue", "shorter"), False, cc.easing(spec.get("easing")), t_samples)
        hexes = []
        for v in values:
            srgb, inside = to_srgb(v, space)
            out_of_gamut += not inside
            hexes.append(to_hex(srgb))
        offsets = np.interp(t_samples, times, [p[s] for p in positions])
        animate = (f'<animate attributeName="stop-color" values="{";".join(hexes)}" keyTimes="{timing}" '
                   f'dur="{duration}s" repeatCount="{repeat}" calcMode="linear"{fill}/>')
        if len({round(float(o), 6) for o in offsets}) > 1:
            animate += (f'<animate attributeName="offset" values="{";".join(f"{o:.4f}" for o in offsets)}" '
                        f'keyTimes="{timing}" dur="{duration}s" repeatCount="{repeat}" calcMode="linear"{fill}/>')
        stop_markup.append(f'<stop offset="{offsets[0]:.4f}" stop-color="{hexes[0]}">{animate}</stop>')
    width, height = int(spec.get("width", 800)), int(spec.get("height", 450))
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">'
           f'<defs><linearGradient id="g" x1="{x1:.4f}" y1="{y1:.4f}" x2="{x2:.4f}" y2="{y2:.4f}">'
           f'{"".join(stop_markup)}</linearGradient></defs><rect width="100%" height="100%" fill="url(#g)"/></svg>\n')
    written = write_text(args.output, svg, args.force)
    return {"output": written, "space": space, "stops": stops, "palettes": len(palettes),
            "samples_per_segment": samples, "duration_s": duration, "out_of_srgb_gamut_samples": out_of_gamut,
            "note": "stop colours are pre-sampled in the chosen space; the player interpolates linearly in sRGB "
                    "only between neighbouring samples"}


# ---------------------------------------------------------------- light cues
def parse_cues(data, args):
    cues = data.get("cues", data) if isinstance(data, dict) else data
    if not isinstance(cues, list) or not cues:
        raise ValueError("give a non-empty list of cues")
    out = []
    for i, c in enumerate(cues):
        if "stops" in c:
            target = 2.0 ** finite(float(c["stops"]), f"cues[{i}].stops", -30, 30)
        else:
            target = finite(float(c.get("intensity", 1.0)), f"cues[{i}].intensity", 0)
        out.append({"time": finite(float(c.get("time", 0)), f"cues[{i}].time"), "target": target,
                    "colour": c.get("colour", c.get("color", "#ffffff")),
                    "rgb": light_rgb(c.get("colour", c.get("color", "#ffffff"))),
                    "rise": finite(float(c.get("rise", args.rise)), f"cues[{i}].rise", 0),
                    "hold": finite(float(c.get("hold", args.hold)), f"cues[{i}].hold", 0),
                    "fall": finite(float(c.get("fall", args.fall)), f"cues[{i}].fall", 0),
                    "ease": cc.easing(c.get("ease", args.ease))})
    return sorted(out, key=lambda c: c["time"])


def envelope(cue, t, base):
    """Intensity of one cue at time t: rises to its target by `time`, holds, then falls back to base."""
    start, peak_end = cue["time"] - cue["rise"], cue["time"] + cue["hold"]
    end = peak_end + cue["fall"]
    if t <= start or t >= end:
        return base
    if t < cue["time"]:
        u = cue["ease"]((t - start) / cue["rise"]) if cue["rise"] > 0 else 1.0
    elif t <= peak_end:
        u = 1.0
    else:
        u = 1.0 - (cue["ease"]((t - peak_end) / cue["fall"]) if cue["fall"] > 0 else 1.0)
    return base + (cue["target"] - base) * u


def combined(cues, t, base, mode):
    """(intensity, linear RGB light colour) at t, combining every cue that is active."""
    levels = [envelope(c, t, base) for c in cues]
    lifts = [max(level - base, 0.0) for level in levels]
    if mode == "sum":
        intensity = base + sum(lifts)
    else:
        intensity = max(levels) if levels else base
    weight = sum(lifts)
    colour = sum(l * c["rgb"] for l, c in zip(lifts, cues)) / weight if weight > 0 else (
        cues[0]["rgb"] if cues else np.ones(3))
    return intensity, colour


def light_cues(args):
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    base = finite(float(data.get("base", args.base)) if isinstance(data, dict) else args.base, "base", 0)
    mode = (data.get("combine") if isinstance(data, dict) else None) or args.combine
    cues = parse_cues(data, args)
    corners = {0.0}
    for c in cues:
        corners |= {c["time"] - c["rise"], c["time"], c["time"] + c["hold"], c["time"] + c["hold"] + c["fall"]}
        for a, b in ((c["time"] - c["rise"], c["time"]), (c["time"] + c["hold"], c["time"] + c["hold"] + c["fall"])):
            if b > a:
                corners |= {a + (b - a) * k / 8 for k in range(1, 8)}   # dense keys keep the easing shape
    times = sorted(t for t in corners if t >= 0) or [0.0]
    track = []
    for t in times:
        intensity, colour = combined(cues, t, base, mode)
        track.append({"time": round(t, 6), "intensity": round(intensity, 6),
                      "color": to_hex(np.clip(cc.srgb_encode(np.clip(colour / max(colour.max(), 1e-9), 0, 1)), 0, 1)),
                      "linear_rgb": np.round(colour * intensity, 6).tolist()})
    overlaps = sum(1 for a, b in zip(cues, cues[1:]) if b["time"] - b["rise"] < a["time"] + a["hold"] + a["fall"])
    report = {"light_track": track, "base": base, "combine": mode, "cues": len(cues), "overlapping_pairs": overlaps}
    if args.fps:
        fps = finite(args.fps, "fps", 1, 1000)
        last = max(t for t in times)
        frames = []
        for n in range(int(math.ceil(last * fps)) + 1):
            t = n / fps
            intensity, colour = combined(cues, t, base, mode)
            rgb = colour * intensity * 2.0 ** args.exposure
            frames.append({"frame": n, "time": round(t, 6), "intensity": round(intensity, 6),
                           "linear_rgb": np.round(rgb, 6).tolist(),
                           "display_hex": to_hex(cc.srgb_encode(np.clip(rgb, 0, 1)))})
        report["frames"] = frames
        if args.strip:
            strip = np.zeros((48, len(frames) * 4, 3))
            for k, f in enumerate(frames):
                strip[:, k * 4:(k + 1) * 4] = cc.srgb_encode(np.clip(np.array(f["linear_rgb"]), 0, 1))
            report["strip"] = write_image(args.strip, strip, force=args.force)
    return report


# ---------------------------------------------------------------- command line
def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--self-test", action="store_true")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("transition", help="sample a colour transition")
    p.add_argument("--spec", help="JSON with keys, space, hue, easing, steps, premultiplied")
    p.add_argument("--start")
    p.add_argument("--end")
    p.add_argument("--space")
    p.add_argument("--hue", choices=("shorter", "longer", "increasing", "decreasing"))
    p.add_argument("--easing")
    p.add_argument("--steps", type=int)
    p.add_argument("--swatch", help="PNG strip of the samples")
    p.add_argument("--css", help="CSS file: @property/@keyframes and gradients")
    p.add_argument("--name", default="transition", help="CSS custom property / animation name")
    p.add_argument("--output", required=True)
    p.add_argument("--force", action="store_true")

    p = sub.add_parser("palette", help="two-colour transition in sRGB or linear light (earlier interface)")
    p.add_argument("--start", required=True)
    p.add_argument("--end", required=True)
    p.add_argument("--space", choices=("srgb", "linear"), default="linear")
    p.add_argument("--steps", type=int, default=16)
    p.add_argument("--output", required=True)
    p.add_argument("--force", action="store_true")

    p = sub.add_parser("gradient", help="SVG with animated gradient stops")
    p.add_argument("--spec", help="JSON with palettes, times, positions, space, hue, easing, samples, angle, "
                                  "duration, repeat, alternate, width, height")
    p.add_argument("--start", help="comma-separated stop colours")
    p.add_argument("--end")
    p.add_argument("--space")
    p.add_argument("--hue", choices=("shorter", "longer", "increasing", "decreasing"))
    p.add_argument("--easing")
    p.add_argument("--samples", type=int)
    p.add_argument("--angle", type=float)
    p.add_argument("--duration", type=float)
    p.add_argument("--width", type=int)
    p.add_argument("--height", type=int)
    p.add_argument("--output", required=True)
    p.add_argument("--report")
    p.add_argument("--force", action="store_true")

    p = sub.add_parser("light-cues", help="expand light events into an intensity and colour track")
    p.add_argument("--input", required=True)
    p.add_argument("--base", type=float, default=0.0)
    p.add_argument("--rise", type=float, default=0.2)
    p.add_argument("--hold", type=float, default=0.4)
    p.add_argument("--fall", type=float, default=0.35)
    p.add_argument("--ease", default="linear", help="CSS easing keyword or cubic-bezier list as JSON")
    p.add_argument("--combine", choices=("max", "sum"), default="max")
    p.add_argument("--fps", type=float, help="also sample every frame")
    p.add_argument("--exposure", type=float, default=0.0, help="stops applied to per-frame display values")
    p.add_argument("--strip", help="PNG strip of the per-frame light colour (needs --fps)")
    p.add_argument("--output", required=True)
    p.add_argument("--force", action="store_true")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    if not args.command:
        parser.error("choose transition, palette, gradient or light-cues, or pass --self-test")
    try:
        if args.command == "light-cues" and isinstance(args.ease, str) and args.ease.startswith("["):
            args.ease = json.loads(args.ease)
        if args.command == "transition":
            if not args.spec and not (args.start and args.end):
                raise ValueError("give --spec or --start and --end")
            emit_json(transition(args), args.output, args.force)
        elif args.command == "palette":
            emit_json(palette(args), args.output, args.force)
        elif args.command == "light-cues":
            emit_json(light_cues(args), args.output, args.force)
        else:
            emit_json(gradient(args), args.report, args.force)
    except (ValueError, KeyError, FileExistsError, FileNotFoundError, OSError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    return 0


# ---------------------------------------------------------------- self-test
def self_test():
    import tempfile
    import xml.etree.ElementTree as ET
    parser = build_parser()
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        mid_srgb = palette(parser.parse_args(["palette", "--start", "#000000", "--end", "#ffffff", "--space", "srgb",
                                              "--steps", "3", "--output", str(root / "p.json")]))["samples"][1]["color"]
        mid_linear = palette(parser.parse_args(["palette", "--start", "#000000", "--end", "#ffffff", "--space",
                                                "linear", "--steps", "3", "--output", str(root / "p.json")]))["samples"][1]["color"]
        assert mid_srgb == "#808080" and mid_linear == "#bcbcbc", (mid_srgb, mid_linear)

        args = parser.parse_args(["transition", "--start", "#ff0000", "--end", "#0000ff", "--space", "oklch",
                                  "--steps", "5", "--css", str(root / "t.css"), "--swatch", str(root / "t.png"),
                                  "--output", str(root / "t.json")])
        report = transition(args)
        hues = [s["values"][2] for s in report["samples"]]
        assert len(report["samples"]) == 5 and hues[0] < 40 and hues[-1] > 250, hues   # shorter way: through magenta
        css = (root / "t.css").read_text(encoding="utf-8")
        assert "@keyframes transition" in css and "in oklch" in css and (root / "t.png").exists()

        args = parser.parse_args(["gradient", "--start", "#ff0000,#00ff00,#0000ff", "--end", "#000000,#ffffff,#808080",
                                  "--duration", "2", "--output", str(root / "g.svg")])
        report = gradient(args)
        tree = ET.parse(root / "g.svg")
        ns = {"s": "http://www.w3.org/2000/svg"}
        stops = tree.getroot().findall(".//s:stop", ns)
        assert len(stops) == 3 and report["space"] == "srgb"
        animate = stops[0].find("s:animate", ns)
        values, key_times = animate.get("values").split(";"), animate.get("keyTimes").split()
        assert len(values) == len(key_times) == 3 and values[0] == "#ff0000" and values[-1] == "#000000"
        spec = {"palettes": [["#e63946", "#f1faee"], ["#1d3557", "#a8dadc"], ["#e63946", "#f1faee"]],
                "positions": [[0, 1], [0.2, 0.8], [0, 1]], "space": "oklch", "samples": 6, "alternate": False,
                "repeat": "indefinite", "angle": 90}
        (root / "g.json").write_text(json.dumps(spec), encoding="utf-8")
        report = gradient(parser.parse_args(["gradient", "--spec", str(root / "g.json"), "--output", str(root / "g2.svg")]))
        svg = (root / "g2.svg").read_text(encoding="utf-8")
        assert 'attributeName="offset"' in svg and 'repeatCount="indefinite"' in svg and report["palettes"] == 3

        cues = {"cues": [{"time": 1.0, "intensity": 2.0, "colour": "3200K", "rise": 0.5, "hold": 0.5, "fall": 0.5},
                         {"time": 1.6, "stops": 0.0, "colour": "#88aaff", "rise": 0.4, "hold": 0.2, "fall": 0.4}],
                "base": 0.1}
        (root / "cues.json").write_text(json.dumps(cues), encoding="utf-8")
        args = parser.parse_args(["light-cues", "--input", str(root / "cues.json"), "--fps", "24", "--strip",
                                  str(root / "strip.png"), "--output", str(root / "track.json")])
        report = light_cues(args)
        peak = max(k["intensity"] for k in report["light_track"])
        assert abs(peak - 2.0) < 1e-9 and report["light_track"][0]["intensity"] == 0.1
        assert report["overlapping_pairs"] == 1 and len(report["frames"]) == int(math.ceil(2.2 * 24)) + 1   # last cue ends at 1.6 + 0.2 + 0.4 s
        args.combine, args.force = "sum", True
        summed = light_cues(args)
        at = {k["time"]: k["intensity"] for k in summed["light_track"]}
        assert at[1.4] > 2.0, at[1.4]                     # both cues lift the level where they overlap
        warm = next(k for k in report["light_track"] if k["time"] == 1.0)["linear_rgb"]
        assert warm[0] > warm[2]
    print("colour_light_builder self-test: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Plan, extract and compare a colour script: beat-by-beat key value, palette, temperature, accent and rest.

Subcommands
  plan      render a planned colour script (JSON beats) as a strip, checking it as a sequence: how far each
            beat moves from the last, whether rests or neutral passages break up constant novelty, whether
            the accent is reserved for the beats that need it, and whether a drift moves in one direction.
  extract   measure finished frames beat by beat (beats from a shot list, every N frames, or one per frame):
            area-weighted Oklab palette, key value and spread, cast (warm/cool), chroma, neutral passages,
            and where named motif colours recur; renders the measured strip.
  compare   extract against a plan: per beat differences in key, chroma and cast, and whether the planned
            accent actually appears.
  thumbs    a contact sheet of beat thumbnails beside their value groups (posterised Oklab lightness) and a
            squint (blur) version, so hierarchy and mass read before detail.
  --self-test

Lightness, chroma and hue are Oklab/OkLCh (L 0..1, chroma about 0..0.37, hue in degrees); colour
differences are Oklab distance. Frames are read with --encoding auto (.hdr/.npy linear, others sRGB).
Requires numpy and Pillow.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

import _colour_core as cc
from _colour_io import emit_json, finding, finite, list_frames, overall, parse_hex, write_image
from image_tone_ops import gaussian_blur
from light_pass_mix import contact_sheet, load_linear
from _schema_check import require_valid

TEMPERATURE_HUE = {"warm": 70.0, "cool": 250.0}


# ---------------------------------------------------------------- colour helpers
def lch_to_srgb(l_value, chroma, hue):
    """OkLCh -> encoded sRGB, mapped into gamut by the CSS Color 4 method when needed."""
    lch, _ = cc.gamut_map(np.array([l_value, chroma, hue], float), "srgb", "css4")
    return np.clip(cc.convert(lch, "oklch", "srgb"), 0, 1)


def hex_to_oklab(text):
    rgb, _ = parse_hex(text)
    return cc.linear_srgb_to_oklab(cc.srgb_decode(np.asarray(rgb)))


def downsample(lin, width=256):
    """Block-average to at most `width` pixels wide: palette statistics do not need full resolution."""
    factor = max(1, lin.shape[1] // width)
    h, w = lin.shape[0] // factor * factor, lin.shape[1] // factor * factor
    return lin[:h, :w].reshape(h // factor, factor, w // factor, factor, 3).mean(axis=(1, 3))


def kmeans(points, k, seed=0, iterations=12):
    """k-means++ seeded, Lloyd iterations; returns (centres, labels). Deterministic for a seed."""
    rng = np.random.default_rng(seed)
    k = min(k, len(points))
    centres = [points[rng.integers(len(points))]]
    for _ in range(k - 1):
        d = np.min([np.sum((points - c) ** 2, axis=1) for c in centres], axis=0)
        total = d.sum()
        centres.append(points[rng.choice(len(points), p=d / total)] if total > 0 else points[rng.integers(len(points))])
    centres = np.array(centres)
    for _ in range(iterations):
        labels = np.argmin(((points[:, None, :] - centres[None]) ** 2).sum(-1), axis=1)
        moved = np.array([points[labels == j].mean(axis=0) if np.any(labels == j) else centres[j] for j in range(k)])
        if np.allclose(moved, centres, atol=1e-7):
            break
        centres = moved
    labels = np.argmin(((points[:, None, :] - centres[None]) ** 2).sum(-1), axis=1)
    return centres, labels


# ---------------------------------------------------------------- plan
KEY_WORDS = {"low": 0.3, "mid": 0.55, "high": 0.8}


def load_plan(path):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    require_valid(data, "colour-script-plan.schema.json")
    beats = data.get("beats") if isinstance(data, dict) else None
    if not beats:
        raise ValueError("a plan needs a non-empty 'beats' list")
    accent = data.get("accent")
    out = []
    for index, beat in enumerate(beats):
        key = beat.get("key", "mid")
        key = KEY_WORDS[key] if isinstance(key, str) else finite(float(key), "key", 0, 1)
        neutral = bool(beat.get("neutral", False))
        chroma = 0.0 if neutral and "chroma" not in beat else finite(float(beat.get("chroma", 0.06)), "chroma", 0, 0.4)
        temperature = beat.get("temperature", "neutral")
        if temperature == "neutral":          # no cast at all; give a hue in degrees for a colour that is
            hue, chroma = 0.0, 0.0            # neither warm nor cool
        else:
            hue = TEMPERATURE_HUE[temperature] if isinstance(temperature, str) else finite(float(temperature), "hue")
        beat_accent = beat.get("accent", False)
        if beat_accent is True:
            if not accent:
                raise ValueError(f"beat {index} uses the global accent but the plan has no 'accent'")
            beat_accent = accent
        out.append({"index": index, "name": beat.get("name", f"beat {index + 1}"),
                    "duration": int(beat.get("duration", 24)), "key": key, "chroma": chroma, "hue": hue,
                    "neutral": neutral, "rest": bool(beat.get("rest", False)) or neutral,
                    "accent": beat_accent or None, "departure": bool(beat.get("departure", False)),
                    "lasting": bool(beat.get("lasting", False)), "intent": beat.get("intent", "")})
    return out, data


def base_oklab(beat):
    lch = np.array([beat["key"], beat["chroma"], beat["hue"]])
    mapped, _ = cc.gamut_map(lch, "srgb", "css4")
    return cc.from_polar(mapped)


def check_plan(beats, data, args):
    found, steps = [], []
    colours = [base_oklab(b) for b in beats]
    for a, b in zip(colours, colours[1:]):
        steps.append(round(float(np.linalg.norm(b - a)), 4))
    run = 0
    for i, step in enumerate(steps, start=1):
        run = run + 1 if (step > args.change and not beats[i]["rest"]) else 0
        if run == args.max_run:
            found.append(finding("WARN", "constant-novelty", f"{run} strong changes in a row end at "
                                 f"'{beats[i]['name']}' with no rest or neutral beat; later events lose contrast",
                                 beat=i))
    accented = [b for b in beats if b["accent"]]
    if beats and len(accented) / len(beats) > args.accent_share:
        found.append(finding("WARN", "accent-overused", f"the accent appears in {len(accented)} of {len(beats)} "
                             "beats; reserve it so it still marks what it is for"))
    for b in beats:
        if b["neutral"] and b["chroma"] > 0.03:
            found.append(finding("WARN", "neutral-not-neutral", f"'{b['name']}' is marked neutral but plans chroma "
                                 f"{b['chroma']}", beat=b["index"]))
    for i, b in enumerate(beats):
        if not b["departure"]:
            continue
        before = [colours[j] for j in range(max(0, i - 3), i) if not beats[j]["departure"]]
        if not before:
            continue
        baseline = np.mean(before, axis=0)
        if np.linalg.norm(colours[i] - baseline) < args.change:
            found.append(finding("WARN", "departure-too-small", f"'{b['name']}' is marked as a departure but sits "
                                 f"within {args.change} of the established baseline", beat=i))
        if i + 1 < len(beats) and not b["lasting"] and np.linalg.norm(colours[i + 1] - baseline) > args.change:
            found.append(finding("WARN", "departure-did-not-return", f"after '{b['name']}' the script does not "
                                 "return to its baseline; mark the departure lasting if it is a change of state",
                                 beat=i + 1))
    drift = data.get("drift")
    if drift:
        lo, hi = int(drift["from"]), int(drift["to"])
        channel = drift.get("channel", "key")
        values = [beats[k]["key"] if channel == "key" else beats[k]["chroma"] if channel == "chroma"
                  else float(base_oklab(beats[k])[2]) for k in range(lo, hi + 1)]   # temperature: Oklab b
        sign = 1 if drift.get("direction", "more") in ("lighter", "more", "warmer") else -1
        deltas = np.diff(values) * sign
        if np.any(deltas < -1e-6):
            found.append(finding("WARN", "drift-reverses", f"the {channel} drift from beat {lo} to {hi} reverses "
                                 "direction; a drift the audience should only gradually notice moves one way"))
        elif deltas.size and deltas.max() > 2.5 * max(deltas.mean(), 1e-9):
            found.append(finding("WARN", "drift-jumps", f"one step of the {channel} drift is far larger than the "
                                 "others; it will read as an event rather than a drift"))
    return steps, found


def render_strip(columns, path, force, height=120, px_per_frame=2.0, min_width=14):
    """columns: list of dicts with 'width_frames', 'stripes' [(srgb, share)], 'key' (0..1 L), 'accent'
    (srgb or None), 'label'. Writes one labelled PNG strip."""
    from PIL import Image, ImageDraw
    widths = [max(min_width, int(round(c["width_frames"] * px_per_frame))) for c in columns]
    label_h = 16
    image = Image.new("RGB", (sum(widths) + len(widths) + 1, height + label_h + 2), (20, 20, 20))
    draw = ImageDraw.Draw(image)
    x = 1
    body = int(height * 0.75)
    for c, w in zip(columns, widths):
        y = 0
        for k, (rgb, share) in enumerate(c["stripes"]):
            h = body - y if k == len(c["stripes"]) - 1 else int(round(body * share))
            draw.rectangle([x, y, x + w - 1, y + max(h, 1) - 1], fill=tuple(int(round(v * 255)) for v in rgb))
            y += h
        key_grey = int(round(float(np.clip(cc.convert(np.array([c["key"], 0, 0]), "oklab", "srgb")[0], 0, 1)) * 255))
        draw.rectangle([x, body, x + w - 1, height - 1], fill=(key_grey,) * 3)
        if c.get("accent") is not None:
            draw.rectangle([x + w // 3, body - 8, x + 2 * w // 3, body - 2],
                           fill=tuple(int(round(v * 255)) for v in c["accent"]))
        draw.text((x + 1, height + 2), str(c["label"])[: max(1, w // 6)], fill=(220, 220, 220))
        x += w + 1
    return write_image(path, np.asarray(image, dtype=np.float64) / 255.0, force=force)


def plan(args):
    beats, data = load_plan(args.plan)
    steps, found = check_plan(beats, data, args)
    columns = []
    for b in beats:
        base = lch_to_srgb(b["key"], b["chroma"], b["hue"])
        accent = np.asarray(parse_hex(b["accent"])[0]) if b["accent"] else None
        columns.append({"width_frames": b["duration"], "stripes": [(base, 1.0)], "key": b["key"],
                        "accent": accent, "label": b["name"]})
    strip = render_strip(columns, args.out, args.force, px_per_frame=args.px_per_frame)
    return {"plan": str(args.plan), "beats": [{k: v for k, v in b.items()} for b in beats],
            "steps_delta_e_ok": steps, "strip": strip,
            "findings": found or [finding("PASS", "plan-reads", "changes, rests, accent and drift are consistent")],
            "status": overall(found) if found else "PASS"}


# ---------------------------------------------------------------- extract and compare
def beat_ranges(frame_count, args, plan_beats=None):
    """[(name, first, last_exclusive)] from plan durations, a beats JSON, --every N, or one per frame."""
    if plan_beats is not None:
        ranges, start = [], 0
        for b in plan_beats:
            ranges.append((b["name"], start, min(frame_count, start + b["duration"])))
            start += b["duration"]
        if start != frame_count:
            raise ValueError(f"plan durations add up to {start} frames but there are {frame_count}")
        return ranges
    if args.beats:
        data = json.loads(Path(args.beats).read_text(encoding="utf-8"))
        items = data.get("beats", data) if isinstance(data, dict) else data
        ranges = [(b.get("name", f"beat {i + 1}"), int(b["start"]), int(b["end"])) for i, b in enumerate(items)]
        for name, first, last in ranges:
            if not 0 <= first < last <= frame_count:
                raise ValueError(f"beat {name!r} range {first}..{last} is outside 0..{frame_count}")
        return ranges
    step = max(1, int(args.every))
    return [(f"{s}-{min(frame_count, s + step) - 1}", s, min(frame_count, s + step)) for s in range(0, frame_count, step)]


def measure_beat(pixels_lab, k, motifs):
    """Palette and tone statistics of one beat's Oklab pixels."""
    centres, labels = kmeans(pixels_lab, k)
    shares = np.bincount(labels, minlength=len(centres)) / len(labels)
    order = np.argsort(-shares)
    chroma = np.hypot(pixels_lab[:, 1], pixels_lab[:, 2])
    mean_ab = pixels_lab[:, 1:].mean(axis=0)
    palette = [{"oklab": np.round(centres[j], 4).tolist(), "share": round(float(shares[j]), 4),
                "srgb": "#" + "".join(f"{int(round(v * 255)):02x}" for v in
                                      np.clip(cc.convert(centres[j], "oklab", "srgb"), 0, 1))} for j in order]
    recurrence = {name: round(float(np.mean(np.linalg.norm(pixels_lab - colour, axis=1) < 0.06)), 4)
                  for name, colour in motifs.items()}
    return {"palette": palette, "key": round(float(np.median(pixels_lab[:, 0])), 4),
            "spread_10_90": round(float(np.percentile(pixels_lab[:, 0], 90) - np.percentile(pixels_lab[:, 0], 10)), 4),
            "mean_chroma": round(float(chroma.mean()), 4),
            "cast": {"a": round(float(mean_ab[0]), 4), "b": round(float(mean_ab[1]), 4),
                     "hue_deg": round(float(math.degrees(math.atan2(mean_ab[1], mean_ab[0])) % 360), 1),
                     "strength": round(float(np.hypot(*mean_ab)), 4)},
            "neutral": bool(chroma.mean() < 0.03), "motif_share": recurrence}


def extract_beats(args, plan_beats=None):
    frames = list_frames(args.frames, args.pattern)
    ranges = beat_ranges(len(frames), args, plan_beats)
    motifs = {name: hex_to_oklab(value) for name, value in
              (item.split("=", 1) for item in (args.motif or []))}
    rng = np.random.default_rng(0)
    beats = []
    for name, first, last in ranges:
        samples = []
        per_frame = max(500, 30000 // max(1, last - first))
        for path in frames[first:last]:
            lin, _, _ = load_linear(path, args.encoding)
            lab = cc.linear_srgb_to_oklab(np.clip(downsample(lin), 0, None)).reshape(-1, 3)
            samples.append(lab[rng.choice(len(lab), size=min(per_frame, len(lab)), replace=False)])
        stats = measure_beat(np.concatenate(samples), args.palette, motifs)
        beats.append({"name": name, "frames": [first, last], **stats})
    return beats, frames


def extracted_strip(beats, path, force, px_per_frame):
    columns = []
    for b in beats:
        stripes = sorted(((np.clip(cc.convert(np.array(p["oklab"]), "oklab", "srgb"), 0, 1), p["share"])
                          for p in b["palette"]), key=lambda s: -float(cc.linear_srgb_to_oklab(cc.srgb_decode(s[0]))[0]))
        columns.append({"width_frames": b["frames"][1] - b["frames"][0], "stripes": stripes, "key": b["key"],
                        "accent": None, "label": b["name"]})
    return render_strip(columns, path, force, px_per_frame=px_per_frame)


def extract(args):
    beats, frames = extract_beats(args)
    strip = extracted_strip(beats, args.out, args.force, args.px_per_frame)
    keys = [b["key"] for b in beats]
    found = []
    steps = [round(float(abs(b - a)), 4) for a, b in zip(keys, keys[1:])]
    if len(beats) > 3 and not any(b["neutral"] for b in beats) and min(b["mean_chroma"] for b in beats) > 0.06:
        found.append(finding("WARN", "no-neutral-passage", "every beat is strongly coloured; there is no quieter "
                             "passage for later colour events to stand out against"))
    return {"frames": len(frames), "beats": beats, "key_steps": steps, "strip": strip,
            "findings": found or [finding("PASS", "measured", "beats measured")],
            "status": overall(found) if found else "PASS"}


def compare(args):
    plan_beats, data = load_plan(args.plan)
    args.motif = list(args.motif or []) + [f"{k}={v}" for k, v in (data.get("motifs") or {}).items()]
    beats, frames = extract_beats(args, plan_beats)
    rows, found = [], []
    for planned, actual in zip(plan_beats, beats):
        row = {"beat": planned["name"], "key_plan": planned["key"], "key_actual": actual["key"],
               "key_delta": round(actual["key"] - planned["key"], 4),
               "chroma_plan": planned["chroma"], "chroma_actual": actual["mean_chroma"],
               "motif_share": actual["motif_share"]}
        if planned["chroma"] > 0.02 and actual["cast"]["strength"] > 0.01:
            row["cast_hue_delta_deg"] = round(((actual["cast"]["hue_deg"] - planned["hue"] + 180) % 360) - 180, 1)
        if abs(row["key_delta"]) > args.key_tolerance:
            found.append(finding("WARN", "key-off-plan", f"'{planned['name']}' is {row['key_delta']:+.2f} L from its "
                                 "planned key", beat=planned["index"]))
        if abs(row.get("cast_hue_delta_deg", 0)) > 60:
            found.append(finding("WARN", "temperature-off-plan", f"'{planned['name']}' is cast toward hue "
                                 f"{actual['cast']['hue_deg']} deg, far from the planned temperature",
                                 beat=planned["index"]))
        accent_hex = planned["accent"] or (args.accent if args.accent else None)
        if accent_hex:
            share = measure_accent(args, frames[actual["frames"][0]:actual["frames"][1]], hex_to_oklab(accent_hex))
            row["accent_share"] = share
            if planned["accent"] and share < 0.003:
                found.append(finding("WARN", "accent-missing", f"the planned accent is barely present in "
                                     f"'{planned['name']}'", beat=planned["index"]))
            if not planned["accent"] and share > 0.01:
                found.append(finding("WARN", "accent-unplanned", f"the accent colour covers {share:.1%} of "
                                     f"'{planned['name']}', where the plan reserves it", beat=planned["index"]))
        rows.append(row)
    strip = extracted_strip(beats, args.out, args.force, args.px_per_frame)
    return {"plan": str(args.plan), "comparison": rows, "strip": strip,
            "findings": found or [finding("PASS", "on-plan", "every beat is within tolerance of the plan")],
            "status": overall(found) if found else "PASS"}


def measure_accent(args, frames, accent_lab):
    hits, total = 0, 0
    for path in frames:
        lin, _, _ = load_linear(path, args.encoding)
        lab = cc.linear_srgb_to_oklab(np.clip(downsample(lin), 0, None)).reshape(-1, 3)
        hits += int(np.sum(np.linalg.norm(lab - accent_lab, axis=1) < 0.08))
        total += len(lab)
    return round(hits / max(total, 1), 5)


# ---------------------------------------------------------------- thumbnails, value groups, squint
def thumbs(args):
    frames = list_frames(args.frames, args.pattern)
    ranges = beat_ranges(len(frames), args)
    picks = [(name, frames[(first + last - 1) // 2]) for name, first, last in ranges]
    images = [np.clip(downsample(load_linear(path, args.encoding)[0], args.width), 0, None) for _, path in picks]
    lightness = [cc.linear_srgb_to_oklab(img)[..., 0] for img in images]
    groups = max(2, int(args.values))
    every = np.concatenate([l.ravel() for l in lightness])
    edges = np.quantile(every, np.linspace(0, 1, groups + 1)[1:-1])       # shared by all beats, so they compare
    grouped = np.digitize(every, edges)
    levels = np.array([np.median(every[grouped == g]) if np.any(grouped == g) else 0.0 for g in range(groups)])
    tiles, labels, rows = [], [], []
    for (name, path), img, light in zip(picks, images, lightness):
        index = np.digitize(light, edges)
        flat = levels[index]
        squint = gaussian_blur(light, max(1.0, light.shape[1] / args.squint))
        flat_rgb = cc.convert(np.stack([flat, np.zeros_like(flat), np.zeros_like(flat)], -1), "oklab", "srgb")
        squint_rgb = cc.convert(np.stack([squint, np.zeros_like(squint), np.zeros_like(squint)], -1), "oklab", "srgb")
        tiles += [cc.srgb_encode(np.clip(img, 0, 1)), np.clip(flat_rgb, 0, 1), np.clip(squint_rgb, 0, 1)]
        labels += [f"{name}", f"{name} values", f"{name} squint"]
        shares = np.bincount(index.ravel(), minlength=groups) / index.size
        rows.append({"beat": name, "frame": path.name, "value_group_shares": np.round(shares, 4).tolist(),
                     "dominant_group": int(shares.argmax()), "dominant_share": round(float(shares.max()), 4)})
    sheet = contact_sheet(tiles, labels, args.out, args.force, frames, tile_width=args.width, columns=3)
    found = [finding("WARN", "one-value-dominates", f"'{r['beat']}' is {r['dominant_share']:.0%} one value group; "
                     "the hierarchy may rest on texture rather than masses") for r in rows if r["dominant_share"] > 0.8]
    return {"beats": rows, "value_group_edges_l": np.round(edges, 4).tolist(), "sheet": sheet,
            "findings": found or [finding("PASS", "values-read", "value groups are shared out")],
            "status": overall(found) if found else "PASS"}


# ---------------------------------------------------------------- command line
def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--self-test", action="store_true")
    sub = parser.add_subparsers(dest="command")

    def common(p):
        p.add_argument("--report")
        p.add_argument("--force", action="store_true")

    def plan_checks(p):
        p.add_argument("--change", type=float, default=0.12, help="Oklab dE that counts as a strong change")
        p.add_argument("--max-run", type=int, default=4, help="strong changes in a row before a rest is due")
        p.add_argument("--accent-share", type=float, default=0.3, help="most beats the accent may appear in")

    def frame_options(p):
        p.add_argument("--frames", required=True)
        p.add_argument("--pattern", default="*")
        p.add_argument("--encoding", choices=("auto", "srgb", "linear"), default="auto")

    p = sub.add_parser("plan")
    p.add_argument("--plan", required=True, help="plan JSON (assets/colour-script-plan.schema.json)")
    p.add_argument("--out", required=True, help="PNG strip of the planned beats")
    p.add_argument("--px-per-frame", type=float, default=2.0, help="strip width per frame of beat duration")
    plan_checks(p)
    common(p)

    for name in ("extract", "compare", "thumbs"):
        p = sub.add_parser(name)
        frame_options(p)
        p.add_argument("--out", required=True, help="PNG contact sheet" if name == "thumbs" else "PNG measured strip")
        if name != "compare":
            p.add_argument("--beats", help="JSON list of {name, start, end} frame ranges (end exclusive)")
            p.add_argument("--every", type=int, default=1, help="frames per beat when there is no --beats")
        if name == "thumbs":
            p.add_argument("--values", type=int, default=3, help="number of value groups")
            p.add_argument("--squint", type=float, default=40.0, help="blur sigma = width / squint")
            p.add_argument("--width", type=int, default=240, help="thumbnail width in pixels")
        else:
            p.add_argument("--palette", type=int, default=5, help="palette colours measured per beat")
            p.add_argument("--motif", action="append", help="name=#hex colour to track across beats")
            p.add_argument("--px-per-frame", type=float, default=2.0, help="strip width per frame")
        if name == "compare":
            p.add_argument("--plan", required=True, help="plan JSON; its durations cut the frames into beats")
            p.add_argument("--accent", help="#hex accent to look for where the plan names none")
            p.add_argument("--key-tolerance", type=float, default=0.08, help="largest key difference, in Oklab L")
        common(p)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    handlers = {"plan": plan, "extract": extract, "compare": compare, "thumbs": thumbs}
    if args.command not in handlers:
        parser.error("choose plan, extract, compare or thumbs, or pass --self-test")
    try:
        result = handlers[args.command](args)
    except (ValueError, KeyError, FileExistsError, FileNotFoundError, OSError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    emit_json(result, args.report, args.force)
    return 0 if result["status"] != "FAIL" else 1


# ---------------------------------------------------------------- self-test
def self_test():
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)

        def run_plan(beats, name, extra=None, **flags):
            body = {"beats": beats, **(extra or {})}
            (root / f"{name}.json").write_text(json.dumps(body), encoding="utf-8")
            argv = ["plan", "--plan", str(root / f"{name}.json"), "--out", str(root / f"{name}.png")]
            for key, value in flags.items():
                argv += [f"--{key.replace('_', '-')}", str(value)]
            return plan(build_parser().parse_args(argv))

        jumpy = [{"key": k, "chroma": 0.12, "temperature": t} for k, t in
                 ((0.3, "cool"), (0.8, "warm"), (0.3, "cool"), (0.8, "warm"), (0.3, "cool"), (0.8, "warm"))]
        assert any(f["code"] == "constant-novelty" for f in run_plan(jumpy, "jumpy")["findings"])
        rested = jumpy[:3] + [{"key": 0.5, "neutral": True, "rest": True}] + jumpy[3:]
        assert run_plan(rested, "rested")["status"] == "PASS"
        accents = [{"key": 0.5, "chroma": 0.05, "temperature": "warm", "accent": True} for _ in range(4)]
        assert any(f["code"] == "accent-overused" for f in run_plan(accents, "acc", {"accent": "#e8432e"})["findings"])
        base = {"key": 0.5, "chroma": 0.04, "temperature": "cool"}
        stuck = [base, base, base, {"key": 0.8, "chroma": 0.15, "temperature": "warm", "departure": True},
                 {"key": 0.8, "chroma": 0.15, "temperature": "warm"}]
        assert any(f["code"] == "departure-did-not-return" for f in run_plan(stuck, "stuck")["findings"])
        drift = [{"key": k, "chroma": 0.05, "temperature": "cool"} for k in (0.4, 0.45, 0.5, 0.48, 0.55)]
        result = run_plan(drift, "drift", {"drift": {"from": 0, "to": 4, "channel": "key", "direction": "lighter"}})
        assert any(f["code"] == "drift-reverses" for f in result["findings"])
        example = json.loads((Path(__file__).resolve().parent.parent / "assets" /
                              "colour-script-plan.schema.json").read_text(encoding="utf-8"))["examples"][0]
        result = run_plan(example["beats"], "example", {k: v for k, v in example.items() if k != "beats"})
        assert result["status"] == "PASS", result["findings"]

        # three measured beats: cool dark, neutral grey, warm light with a small red accent
        frames = root / "frames"
        frames.mkdir()
        h, w = 48, 64
        beat_colours = [lch_to_srgb(0.35, 0.10, 250), lch_to_srgb(0.6, 0.0, 0), lch_to_srgb(0.8, 0.10, 70)]
        accent = "#e8432e"
        for b, colour in enumerate(beat_colours):
            for f in range(4):
                image = np.ones((h, w, 3)) * colour
                if b == 2:
                    image[20:28, 30:38] = parse_hex(accent)[0]
                write_image(frames / f"f{b * 4 + f:03d}.png", image)
        args = build_parser().parse_args(["extract", "--frames", str(frames), "--every", "4", "--out",
                                          str(root / "measured.png"), "--motif", f"accent={accent}"])
        measured = extract(args)["beats"]
        assert measured[0]["key"] < measured[1]["key"] < measured[2]["key"]
        assert measured[1]["neutral"] and not measured[0]["neutral"]
        assert 200 < measured[0]["cast"]["hue_deg"] < 300 and 30 < measured[2]["cast"]["hue_deg"] < 110, measured
        assert measured[2]["motif_share"]["accent"] > 0.01 and measured[0]["motif_share"]["accent"] == 0
        good = {"beats": [{"name": "cool", "duration": 4, "key": 0.35, "chroma": 0.1, "temperature": "cool"},
                          {"name": "rest", "duration": 4, "key": 0.6, "neutral": True},
                          {"name": "warm", "duration": 4, "key": 0.8, "chroma": 0.1, "temperature": "warm",
                           "accent": accent}]}
        (root / "good.json").write_text(json.dumps(good), encoding="utf-8")
        args = build_parser().parse_args(["compare", "--frames", str(frames), "--plan", str(root / "good.json"),
                                          "--out", str(root / "cmp.png")])
        assert compare(args)["status"] == "PASS"
        good["beats"][0]["key"] = 0.6
        (root / "bad.json").write_text(json.dumps(good), encoding="utf-8")
        args.plan = str(root / "bad.json")
        args.force = True
        assert any(f["code"] == "key-off-plan" for f in compare(args)["findings"])
        args = build_parser().parse_args(["thumbs", "--frames", str(frames), "--every", "4", "--out",
                                          str(root / "thumbs.png")])
        result = thumbs(args)
        assert len(result["beats"]) == 3 and (root / "thumbs.png").exists()
    print("colour_script self-test: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())

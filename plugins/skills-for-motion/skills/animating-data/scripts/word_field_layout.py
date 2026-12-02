#!/usr/bin/env python3
"""Lay out a weighted word field and render it, with stable positions for animated updates.

Input JSON:
  {"words": [{"text": "latency", "weight": 42}, ...], "size": [640, 360],
   "rule": "area" | "linear", "min_size": 12, "max_size": 64, "padding": 2, "seed": 7,
   "font": "path/to/font.ttf" (optional; Pillow's bundled font otherwise), "colour": "#24292f",
   "background": "#ffffff", "previous": {...an earlier layout from this tool...}}

  * Weight to size is explicit: "area" makes a word's ink area roughly proportional to its weight
    (size grows with the square root), "linear" makes the font size proportional. Both map the
    lightest word to min_size and the heaviest to max_size.
  * Each word is drawn in the actual font and its real ink mask (not its box) is used for
    collision, grown by the padding.
  * Words are placed heaviest first along an elliptical Archimedean spiral from the centre; the
    seed only rotates where the spiral starts, so a layout is reproducible.
  * With "previous", every word that persists is tried at its old position first, so an update
    animates as changes rather than a full reshuffle. Moved words are reported.
  * Words that cannot fit are listed as omitted, never silently dropped.

Outputs: --png (the rendered field) and --layout (positions, sizes, ink boxes, moved, omitted).
Word size is a weak quantitative channel: show exact values elsewhere when they matter.

Usage: word_field_layout.py --input words.json --png field.png --layout layout.json [--force]
       word_field_layout.py --self-test
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _data_io import emit_json, finding, finite, load_json, overall, run_cli, save_png, write_text  # noqa: E402


def _font(path, size):
    from PIL import ImageFont
    if path:
        return ImageFont.truetype(path, size)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        raise ValueError("this Pillow has no scalable default font; give a TrueType font path")


def word_mask(text, font):
    """The word's ink as a boolean array and the offset from the drawing origin to the array's corner."""
    import numpy as np
    from PIL import Image, ImageDraw
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    x0, y0, x1, y1 = probe.textbbox((0, 0), text, font=font)
    w, h = max(1, x1 - x0), max(1, y1 - y0)
    img = Image.new("L", (w, h), 0)
    ImageDraw.Draw(img).text((-x0, -y0), text, fill=255, font=font)
    return np.asarray(img) > 96, (x0, y0)


def dilate(mask, r):
    import numpy as np
    if r <= 0:
        return mask
    h, w = mask.shape
    out = np.zeros((h + 2 * r, w + 2 * r), bool)
    for dy in range(2 * r + 1):
        for dx in range(2 * r + 1):
            if (dx - r) ** 2 + (dy - r) ** 2 <= r * r:
                out[dy:dy + h, dx:dx + w] |= mask
    return out


def sizes(words, rule, lo, hi):
    ws = [finite(w["weight"], f"weight of {w['text']!r}", minimum=0) for w in words]
    f = (lambda x: math.sqrt(x)) if rule == "area" else (lambda x: x)
    a, b = f(min(ws)), f(max(ws))
    return [int(round(lo + (hi - lo) * ((f(x) - a) / (b - a) if b > a else 1.0))) for x in ws]


def layout(spec):
    import numpy as np
    W, H = (int(v) for v in spec.get("size", [640, 360]))
    words = spec["words"]
    texts = [w["text"] for w in words]
    if len(set(texts)) != len(texts):
        raise ValueError("each word may appear once; merge duplicates and sum their weights first")
    rule = spec.get("rule", "area")
    if rule not in ("area", "linear"):
        raise ValueError("rule must be area or linear")
    fs = sizes(words, rule, int(spec.get("min_size", 12)), int(spec.get("max_size", 64)))
    pad = int(spec.get("padding", 2))
    seed = int(spec.get("seed", 0))
    prev = {p["text"]: p for p in (spec.get("previous") or {}).get("placed", [])}
    occ = np.zeros((H, W), bool)
    order = sorted(range(len(words)), key=lambda i: (-words[i]["weight"], texts[i]))
    placed, omitted, moved = [], [], []
    start = (seed * 2.399963) % (2 * math.pi)
    for i in order:
        font = _font(spec.get("font"), fs[i])
        ink, origin = word_mask(texts[i], font)
        grown = dilate(ink, pad)
        gh, gw = grown.shape

        def fits(x, y):
            if x < 0 or y < 0 or x + gw > W or y + gh > H:
                return False
            return not (occ[y:y + gh, x:x + gw] & grown).any()
        spot = None
        old = prev.get(texts[i])
        if old and fits(old["x"], old["y"]):
            spot = (old["x"], old["y"])
        else:
            cx, cy = W / 2 - gw / 2, H / 2 - gh / 2
            t = 0.0
            while t < 400 * math.pi:
                r = 2.0 * t
                x = int(round(cx + r * math.cos(t + start) * (W / H)))
                y = int(round(cy + r * math.sin(t + start)))
                if fits(x, y):
                    spot = (x, y)
                    break
                if r * min(W / H, 1) > max(W, H):
                    break
                t += 0.1 if r < 50 else 2.0 / max(r, 1)
            if old:
                moved.append(texts[i])
        if spot is None:
            omitted.append({"text": texts[i], "weight": words[i]["weight"], "font_size": fs[i]})
            continue
        x, y = spot
        occ[y:y + gh, x:x + gw] |= grown
        placed.append({"text": texts[i], "weight": words[i]["weight"], "font_size": fs[i], "x": x, "y": y,
                       "ink_box": [x + pad, y + pad, x + pad + ink.shape[1], y + pad + ink.shape[0]],
                       "draw_at": [x + pad - origin[0], y + pad - origin[1]]})
    findings = []
    if omitted:
        findings.append(finding("WARN", "omitted", f"{len(omitted)} words did not fit: {[o['text'] for o in omitted]}; "
                                "list them beside the field or enlarge the canvas"))
    if moved:
        findings.append(finding("WARN", "moved", f"{moved} could not keep their previous positions; their move is part of "
                                "the update"))
    return {"size": [W, H], "rule": rule, "padding": pad, "seed": seed, "placed": placed, "omitted": omitted,
            "moved": moved, "kept_position": [p["text"] for p in placed if p["text"] in prev and p["text"] not in moved],
            "findings": findings}


def render(spec, lay):
    from PIL import Image, ImageDraw
    W, H = lay["size"]
    bg = spec.get("background", "#ffffff")
    img = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(img)
    for p in lay["placed"]:
        d.text(tuple(p["draw_at"]), p["text"], fill=spec.get("colour", "#24292f"), font=_font(spec.get("font"), p["font_size"]))
    return img


def _self_test():
    import numpy as np
    words = [{"text": t, "weight": w} for t, w in (("latency", 90), ("errors", 60), ("deploys", 40), ("queue", 30),
                                                    ("retries", 22), ("cache", 15), ("timeouts", 9), ("disk", 6), ("cpu", 4))]
    spec = {"words": words, "size": [360, 200], "min_size": 12, "max_size": 48, "seed": 3}
    lay = layout(spec)
    assert not lay["omitted"] and len(lay["placed"]) == 9
    # no two words' ink overlaps and all lie on the canvas
    img = render(spec, lay)
    acc = np.zeros((200, 360), int)
    for p in lay["placed"]:
        ink, _ = word_mask(p["text"], _font(None, p["font_size"]))
        x0, y0 = p["ink_box"][:2]
        acc[y0:y0 + ink.shape[0], x0:x0 + ink.shape[1]] += ink
    assert acc.max() <= 1, "inked words overlap"
    sz = {p["text"]: p["font_size"] for p in lay["placed"]}
    assert sz["latency"] == 48 and sz["cpu"] == 12 and sz["errors"] > sz["deploys"]
    # stability: an update keeps every word that still fits where it was
    upd = {**spec, "words": [w if w["text"] != "cache" else {"text": "cache", "weight": 15} for w in words]
           + [{"text": "alerts", "weight": 5}], "previous": lay}
    lay2 = layout(upd)
    assert set(lay2["kept_position"]) == {p["text"] for p in lay["placed"]}, lay2["moved"]
    # a canvas too small omits words and says so
    tiny = layout({**spec, "size": [120, 40]})
    assert tiny["omitted"] and tiny["findings"]
    assert np.asarray(img).min() < 100
    return {"tool": "word_field_layout", "status": "PASS",
            "checked": ["area rule sizes", "ink masks never overlap", "on canvas", "stable update", "omitted reported"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--input")
    parser.add_argument("--png", help="write the rendered field")
    parser.add_argument("--layout", help="write the layout JSON (use it as 'previous' for the next update)")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        emit_json(_self_test())
        return 0
    if not args.input or not (args.png or args.layout):
        parser.error("give --input and at least one of --png or --layout")
    spec = load_json(args.input)
    if isinstance(spec.get("previous"), str):
        spec["previous"] = load_json(spec["previous"])
    lay = layout(spec)
    out = {"tool": "word_field_layout", "status": overall(lay["findings"]), **{k: lay[k] for k in ("omitted", "moved", "findings")},
           "placed": len(lay["placed"])}
    if args.png:
        out["png"] = save_png(render(spec, lay), args.png, args.force, [args.input])
    if args.layout:
        out["layout"] = write_text(args.layout, json.dumps(lay, indent=1) + "\n", args.force, [args.input])
    emit_json(out)
    return 0


if __name__ == "__main__":
    run_cli(main)

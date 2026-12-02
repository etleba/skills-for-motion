#!/usr/bin/env python3
"""Simulate colour-vision deficiencies on palettes, stills and animation frames, and find the colours that collide.

Models, all run in linear sRGB and clipped to the gamut:
- brettel1997: Brettel, Vienot and Mollon 1997, complete dichromacy projected on two half-planes of cone space
  (protan, deutan, tritan). The reference model for tritan.
- vienot1999: the single-plane simplification for protan and deutan. It is faster and close to Brettel for those two;
  it is not a tritan model and is refused for tritan.
- machado2009: Machado, Oliveira and Fernandes 2009 severity matrices, severity 0 (typical) to 1 (dichromacy),
  covering anomalous trichromacy as well. Its tritan matrices are the authors' shift approximation.
Severity below 1 for brettel1997 and vienot1999 blends the dichromat result with the original in linear light; that is a
heuristic, not a measured severity model. A simulation is a model of a viewer, not a viewer: it finds distinctions
that are lost and does not prove that anything is readable. Fix collisions with a second cue (shape, label, position,
pattern) or a revised palette, then repeat the real reading task.

Commands:
  cvd_simulate.py palette --colours "#e69f00,#56b4e9,#009e73" [--names a,b,c] [--background "#ffffff"]
        [--model brettel1997|vienot1999|machado2009|all] [--severity 1.0] [--min-delta-e 10] [--output r.json [--force]]
  cvd_simulate.py image SOURCE --output sheet.png [--types protan,deutan,tritan] [--model ...] [--severity 1.0] [--frames 0,5,9] [--force]
  cvd_simulate.py matrix --type deutan --model machado2009 [--severity 0.6]
  cvd_simulate.py --self-test
The palette report gives, for typical vision and each deficiency, the CIEDE2000 difference and luminance difference of every pair
(and of every colour against the background), and lists pairs under --min-delta-e. The default 10 suits small marks and
moving elements; use a smaller figure only for large flat areas. Exit codes: 0 PASS or WARN, 1 FAIL (a collision in a palette
that was asked to be distinct), 2 invalid input or refused overwrite.
"""
from __future__ import annotations

import argparse
import itertools
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _access_colour import (MODELS, brettel_planes, decode, delta_e2000, encode, hex_to_rgb, lab, luminance, rgb_to_hex,  # noqa: E402
                            simulate_rgb, vienot_matrix, _interp_machado)
from _access_io import emit_json, finding, finite, open_timeline, overall, save_image  # noqa: E402

TYPES = ("protan", "deutan", "tritan")


def _variants(model, severity):
    """The (label, model, type) simulations to run."""
    models = MODELS if model == "all" else (model,)
    out = []
    for m in models:
        for kind in TYPES:
            if m == "vienot1999" and kind == "tritan":
                continue
            out.append((f"{kind}/{m}", m, kind))
    return out


def palette_report(colours, names=None, background=None, model="brettel1997", severity=1.0, min_de=10.0):
    import numpy as np
    if len(colours) < 2:
        raise ValueError("a palette needs at least two colours")
    names = names or [rgb_to_hex(c) for c in colours]
    if len(names) != len(colours):
        raise ValueError("--names must match --colours in count")
    base = np.array(colours, dtype=np.float64)
    seen = {"typical": base}
    for label, m, kind in _variants(model, severity):
        seen[label] = np.stack([simulate_rgb(c, kind, m, severity) for c in base])
    results, findings = {}, []
    for label, rgbs in seen.items():
        labs = lab(np.rint(rgbs))
        lums = [luminance(tuple(np.rint(c))) for c in rgbs]
        pairs = []
        for i, j in itertools.combinations(range(len(colours)), 2):
            de = float(delta_e2000(labs[i], labs[j]))
            pairs.append({"pair": [names[i], names[j]], "delta_e2000": round(de, 2), "luminance_difference": round(abs(lums[i] - lums[j]), 3)})
            if de < min_de and label != "typical":
                typical = float(delta_e2000(lab(base[i]), lab(base[j])))
                if typical >= min_de:
                    findings.append(finding("WARN", "collides-under-simulation",
                                            f"{names[i]} and {names[j]} are {de:.1f} apart under {label} (typical {typical:.1f}); add a second cue or change a colour",
                                            simulation=label, delta_e2000=round(de, 2), typical_delta_e2000=round(typical, 2), pair=[names[i], names[j]]))
            elif de < min_de and label == "typical":
                findings.append(finding("FAIL", "collides-for-typical-vision", f"{names[i]} and {names[j]} are only {de:.1f} apart even for typical vision",
                                        delta_e2000=round(de, 2), pair=[names[i], names[j]]))
        entry = {"colours": [rgb_to_hex(np.rint(c)) for c in rgbs], "pairs": pairs, "closest_pair": min(pairs, key=lambda p: p["delta_e2000"])}
        if background is not None:
            bg_seen = np.array(background, dtype=np.float64) if label == "typical" else None
            if label != "typical":
                _, m, kind = next(v for v in _variants(model, severity) if v[0] == label)
                bg_seen = simulate_rgb(np.array(background, dtype=np.float64), kind, m, severity)
            against = []
            for k, rgb in enumerate(rgbs):
                de = float(delta_e2000(lab(np.rint(rgb)), lab(np.rint(bg_seen))))
                against.append({"colour": names[k], "delta_e2000_vs_background": round(de, 2)})
                if de < min_de / 2 and label != "typical":
                    findings.append(finding("WARN", "close-to-background-under-simulation", f"{names[k]} is {de:.1f} from the background under {label}",
                                            simulation=label, delta_e2000=round(de, 2)))
            entry["against_background"] = against
        results[label] = entry
    return {"tool": "cvd_simulate", "mode": "palette", "model": model, "severity": severity, "min_delta_e2000": min_de,
            "names": names, "results": results, "findings": findings, "status": overall(findings),
            "notes": ["a simulation is a model of a viewer; it finds lost distinctions and does not prove readability",
                      "tritan: brettel1997 is the reference; machado2009 tritan is a shift approximation; vienot1999 does not support it"]}


def simulate_array(array, kind, model="brettel1997", severity=1.0):
    import numpy as np
    return np.rint(simulate_rgb(array.astype(np.float64), kind, model, severity)).astype(np.uint8)


def sheet(frames_rgb, types, model, severity, labels):
    """Rows of [original | simulations] for each frame, with captions, as a Pillow image."""
    import numpy as np
    from PIL import Image, ImageDraw
    cols = ["original"] + [f"{t} ({model}{'' if severity >= 0.999 else f' {severity:g}'})" for t in types]
    h, w = frames_rgb[0].shape[:2]
    pad, cap = 8, 16
    canvas = Image.new("RGB", (pad + len(cols) * (w + pad), pad + len(frames_rgb) * (h + cap + pad)), (236, 236, 236))
    draw = ImageDraw.Draw(canvas)
    for r, (frame, label) in enumerate(zip(frames_rgb, labels)):
        tiles = [frame] + [simulate_array(frame, t, model, severity) for t in types]
        for c, tile in enumerate(tiles):
            x, y = pad + c * (w + pad), pad + r * (h + cap + pad)
            canvas.paste(Image.fromarray(tile), (x, y + cap))
            draw.text((x, y), f"{cols[c]}  {label}", fill=(20, 20, 20))
    return canvas


def _self_test():
    import numpy as np
    m = _interp_machado("deutan", 1.0)
    direct = np.array([0.367322, 0.860646, -0.227968])
    assert np.allclose(m[0], direct, atol=1e-6), m
    assert np.allclose(_interp_machado("protan", 0.0), np.eye(3), atol=1e-6)
    mid = _interp_machado("deutan", 0.55)
    assert np.allclose(mid, 0.5 * (_interp_machado("deutan", 0.5) + _interp_machado("deutan", 0.6)), atol=1e-9)
    for kind in TYPES:
        grey = simulate_rgb(np.array([128.0, 128.0, 128.0]), kind, "brettel1997")
        assert np.allclose(grey, 128, atol=1.5), (kind, grey)
        white = simulate_rgb(np.array([255.0, 255.0, 255.0]), kind, "brettel1997")
        assert np.allclose(white, 255, atol=1.5), (kind, white)
    try:
        simulate_rgb(np.array([1.0, 2.0, 3.0]), "tritan", "vienot1999")
        raise AssertionError("vienot tritan should be refused")
    except ValueError:
        pass
    report = palette_report([hex_to_rgb("#cf222e"), hex_to_rgb("#2da44e"), hex_to_rgb("#0969da")], ["fail", "pass", "info"], hex_to_rgb("#ffffff"),
                            "brettel1997", 1.0, 10.0)
    collisions = [f for f in report["findings"] if f["code"] == "collides-under-simulation"]
    assert any(f["details"]["pair"] == ["fail", "pass"] and f["details"]["simulation"].startswith("deutan") for f in collisions), report["findings"]
    assert report["results"]["typical"]["closest_pair"]["delta_e2000"] > 20
    return {"status": "PASS", "checks": ["Machado deutan matrix row", "severity interpolation", "grey and white preserved by Brettel",
                                          "Vienot tritan refused", "red/green status pair collides under deutan"],
            "fail_pass_deutan": next(p for p in report["results"]["deutan/brettel1997"]["pairs"] if p["pair"] == ["fail", "pass"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", nargs="?", choices=["palette", "image", "matrix"])
    parser.add_argument("source", nargs="?", help="image, animated image, video or frame folder (image command)")
    parser.add_argument("--colours", help="comma-separated #rrggbb values (palette command)")
    parser.add_argument("--names")
    parser.add_argument("--background")
    parser.add_argument("--model", choices=list(MODELS) + ["all"], default="brettel1997")
    parser.add_argument("--type", choices=list(TYPES), help="matrix command")
    parser.add_argument("--types", default="protan,deutan,tritan")
    parser.add_argument("--severity", type=float, default=1.0)
    parser.add_argument("--min-delta-e", type=float, default=10.0)
    parser.add_argument("--frames", help="frame indexes for the image command, e.g. 0,5,9 (default: first frame)")
    parser.add_argument("--fps", type=float)
    parser.add_argument("--output")
    parser.add_argument("--pretty", action="store_true", help="accepted for compatibility; reports are always indented")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            emit_json(_self_test())
            return 0
        if not args.command:
            parser.error("choose palette, image or matrix, or --self-test")
        severity = finite(args.severity, "--severity", 0, 1)
        if args.command == "matrix":
            import numpy as np
            if not args.type:
                parser.error("matrix needs --type")
            if args.model == "machado2009":
                data = {"linear_srgb_matrix": _interp_machado(args.type, severity).tolist()}
            elif args.model == "vienot1999":
                data = {"linear_srgb_matrix": vienot_matrix(args.type).tolist()}
            elif args.model == "brettel1997":
                h1, h2, sep = brettel_planes(args.type)
                data = {"lms_projection_plane_1": h1.tolist(), "lms_projection_plane_2": h2.tolist(), "separation_normal": sep.tolist()}
            else:
                raise ValueError("choose one model for matrix")
            emit_json({"tool": "cvd_simulate", "mode": "matrix", "model": args.model, "type": args.type, "severity": severity, **data}, args.output, args.force)
            return 0
        if args.command == "palette":
            if not args.colours:
                parser.error("palette needs --colours")
            colours = [hex_to_rgb(c) for c in args.colours.split(",")]
            names = args.names.split(",") if args.names else None
            report = palette_report(colours, names, hex_to_rgb(args.background) if args.background else None, args.model, severity, args.min_delta_e)
            emit_json(report, args.output, args.force)
            return 1 if report["status"] == "FAIL" else 0
        if not (args.source and args.output):
            parser.error("image needs SOURCE and --output")
        if args.model == "all":
            raise ValueError("choose one model for images")
        from _access_io import composite_over
        timeline = open_timeline(args.source, fps=args.fps, durations=None, analysis_width=None)
        wanted = [int(v) for v in args.frames.split(",")] if args.frames else [0]
        picked, labels = [], []
        for index, (t, d, rgba) in enumerate(timeline):
            if index in wanted:
                picked.append(composite_over(rgba, (255, 255, 255)))
                labels.append(f"frame {index} @ {t:.0f} ms")
            if index >= max(wanted):
                break
        if not picked:
            raise ValueError(f"none of the frames {wanted} exist")
        types = [t for t in args.types.split(",") if t]
        for t in types:
            if t not in TYPES:
                raise ValueError(f"unknown type {t!r}")
            if args.model == "vienot1999" and t == "tritan":
                raise ValueError("vienot1999 does not support tritan; remove it from --types or use brettel1997")
        written = save_image(sheet(picked, types, args.model, severity, labels), args.output, args.force, sources=[args.source])
        emit_json({"tool": "cvd_simulate", "mode": "image", "model": args.model, "severity": severity, "types": types, "frames": wanted,
                   "output": written, "status": "PASS"})
        return 0
    except (ValueError, FileExistsError, FileNotFoundError, RuntimeError) as exc:
        sys.stderr.write(f"cvd_simulate: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

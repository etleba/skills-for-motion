#!/usr/bin/env python3
"""Show a frame under the conditions that stress recognition, measure what a target keeps, and test it against its neighbours.

variants   builds a contact sheet of one or more frames: as delivered; at a small output size (shown enlarged by nearest neighbour so the
           pixels can be seen); with reduced contrast (50% and 25%, scaled about mid-grey in encoded sRGB); with a Gaussian blur for reduced acuity
           (sigma in pixels, or from --acuity 20/80 with --ppd pixels per degree: sigma = half the minimum angle of resolution); greyscale; protan,
           deutan and tritan (Brettel); and peripheral (blur growing with distance from --fixation). With --target X,Y,W,H it also measures the
           target against the ring around it in each variant (luminance ratio and CIEDE2000) and says how much of the original separation is kept.
crowding   asks what stops a target being recognised among its neighbours. It reports the target against its surround (low contrast), the nearest
           other content and how many target widths away it is (spacing), the best match between the target and any similar-sized patch nearby (flanker
           similarity, normalised cross-correlation) and, with --ecc-deg and --ppd, whether the nearest neighbour is inside Bouma's rule of thumb (a
           critical spacing of about half the eccentricity). Confusion by similar neighbours, crowding by close ones, and plain low contrast are
           different failures with different fixes: change similarity, spacing, or contrast.
These are simulations and screening measurements on pixels, not tests with people. The blur model, the contrast scaling and Bouma's rule are rough;
use them to find what to look at and repeat the real recognition task after a fix.

Usage:
  recognition_stress_sheet.py variants SOURCE --output sheet.png [--frames 0,10] [--target X,Y,W,H] [--small-width 48] [--blur 1,2,4 | --acuity 20/80 --ppd 40]
        [--fixation X,Y] [--report r.json] [--force]
  recognition_stress_sheet.py crowding SOURCE --target X,Y,W,H [--frame 0] [--ecc-deg 5 --ppd 40] [--output r.json [--force]]
  recognition_stress_sheet.py --self-test
Regions are in source pixels. Exit codes: 0 PASS or WARN, 1 FAIL (target indistinguishable from its surround in the delivered frame), 2 invalid input.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _access_colour import delta_e2000, lab, luminance, simulate_rgb, wcag_ratio_from_luminance  # noqa: E402
from _access_io import composite_over, emit_json, finding, open_timeline, overall, save_image, write_text  # noqa: E402


def parse_box(text, name):
    parts = [int(float(v)) for v in str(text).replace("x", ",").split(",")]
    if len(parts) != 4 or parts[2] <= 0 or parts[3] <= 0:
        raise ValueError(f"{name} must be X,Y,W,H with positive width and height")
    return tuple(parts)


def blur(arr, sigma):
    from PIL import Image, ImageFilter
    return __import__("numpy").asarray(Image.fromarray(arr).filter(ImageFilter.GaussianBlur(sigma)), dtype="uint8")


def small_then_enlarged(arr, width):
    from PIL import Image
    h, w = arr.shape[:2]
    height = max(1, round(h * width / w))
    small = Image.fromarray(arr).resize((width, height), Image.LANCZOS)
    return __import__("numpy").asarray(small.resize((w, h), Image.NEAREST), dtype="uint8")


def reduce_contrast(arr, k):
    import numpy as np
    return np.clip(128 + k * (arr.astype(np.float64) - 128), 0, 255).astype(np.uint8)


def greyscale(arr):
    import numpy as np
    lum = (0.2126 * arr[..., 0] + 0.7152 * arr[..., 1] + 0.0722 * arr[..., 2])[..., None]
    from _access_colour import decode, encode
    y = encode(decode(arr.astype(np.float64)) @ np.array([0.2126, 0.7152, 0.0722]))
    return np.repeat(np.rint(y)[..., None], 3, axis=2).astype(np.uint8)


def peripheral(arr, fixation, sigmas=(0, 1.5, 3, 6, 10)):
    import numpy as np
    h, w = arr.shape[:2]
    stack = [arr.astype(np.float64)] + [blur(arr, s).astype(np.float64) for s in sigmas[1:]]
    yy, xx = np.mgrid[0:h, 0:w]
    ecc = np.hypot(xx - fixation[0], yy - fixation[1]) / max(1.0, 0.5 * math.hypot(w, h)) * (len(stack) - 1)
    ecc = np.clip(ecc, 0, len(stack) - 1 - 1e-9)
    lo = ecc.astype(int)
    frac = (ecc - lo)[..., None]
    out = np.zeros_like(stack[0])
    for i in range(len(stack) - 1):
        m = (lo == i)[..., None]
        out += m * ((1 - frac) * stack[i] + frac * stack[i + 1])
    return np.rint(out).astype(np.uint8)


def target_separation(arr, box):
    """Luminance ratio and CIEDE2000 between the target's median colour and the median colour of a ring around it."""
    import numpy as np
    x, y, w, h = box
    H, W = arr.shape[:2]
    pad_x, pad_y = max(2, w // 2), max(2, h // 2)
    x0, y0, x1, y1 = max(0, x - pad_x), max(0, y - pad_y), min(W, x + w + pad_x), min(H, y + h + pad_y)
    mask = np.ones((y1 - y0, x1 - x0), bool)
    mask[y - y0:y - y0 + h, x - x0:x - x0 + w] = False
    ring = arr[y0:y1, x0:x1][mask]
    inside = arr[y:y + h, x:x + w].reshape(-1, 3)
    # the target colour is the inside pixels furthest from the ring colour, so an outline or glyph is measured, not its padding
    ring_c = np.median(ring, axis=0)
    dist = np.abs(inside.astype(np.float64) - ring_c).sum(axis=1)
    pick = inside[dist >= np.percentile(dist, 75)]
    target_c = np.median(pick, axis=0)
    ratio = wcag_ratio_from_luminance(luminance(tuple(target_c)), luminance(tuple(ring_c)))
    de = float(delta_e2000(lab(target_c), lab(ring_c)))
    return {"luminance_ratio": round(float(ratio), 2), "delta_e2000": round(de, 1), "target_rgb": [int(v) for v in target_c], "surround_rgb": [int(v) for v in ring_c]}


def make_variants(arr, small_width, sigmas, fixation, target=None):
    out = [("as delivered", arr), (f"small output {small_width}px wide, enlarged", small_then_enlarged(arr, small_width)),
           ("contrast 50%", reduce_contrast(arr, 0.5)), ("contrast 25%", reduce_contrast(arr, 0.25))]
    for s in sigmas:
        out.append((f"blur sigma {s:g}px", blur(arr, s)))
    out.append(("greyscale (luminance only)", greyscale(arr)))
    for kind in ("protan", "deutan", "tritan"):
        out.append((f"{kind} (Brettel 1997)", __import__("numpy").rint(simulate_rgb(arr.astype(float), kind, "brettel1997")).astype("uint8")))
    out.append(("peripheral (blur grows from fixation)", peripheral(arr, fixation)))
    return out


def build_sheet(items, tile_cols=3):
    from PIL import Image, ImageDraw
    import numpy as np
    h, w = items[0][1][0][1].shape[:2]
    pad, cap = 8, 16
    rows_per_frame = math.ceil(len(items[0][1]) / tile_cols)
    sheet_rows = rows_per_frame * len(items)
    canvas = Image.new("RGB", (pad + tile_cols * (w + pad), pad + sheet_rows * (h + cap + pad)), (236, 236, 236))
    draw = ImageDraw.Draw(canvas)
    r = 0
    for label, variants in items:
        for index, (name, tile) in enumerate(variants):
            row, col = divmod(index, tile_cols)
            x, y = pad + col * (w + pad), pad + (r + row) * (h + cap + pad)
            canvas.paste(Image.fromarray(tile), (x, y + cap))
            draw.text((x, y), f"{label}: {name}", fill=(20, 20, 20))
        r += rows_per_frame
    return canvas


def crowding(arr, box, ecc_deg=None, ppd=None):
    import numpy as np
    x, y, w, h = box
    H, W = arr.shape[:2]
    if x < 0 or y < 0 or x + w > W or y + h > H:
        raise ValueError(f"--target {box} is outside the {W}x{H} picture")
    sep = target_separation(arr, box)
    gray = (0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]).astype(np.float64)
    patch = gray[y:y + h, x:x + w]
    pz = patch - patch.mean()
    pn = math.sqrt((pz ** 2).sum()) + 1e-9
    zone = 2 * max(w, h)
    best, best_at = -1.0, None
    for yy in range(max(0, y - zone), min(H - h, y + zone) + 1, max(1, h // 8)):
        for xx in range(max(0, x - zone), min(W - w, x + zone) + 1, max(1, w // 8)):
            if abs(xx - x) < w * 0.5 and abs(yy - y) < h * 0.5:
                continue
            c = gray[yy:yy + h, xx:xx + w]
            cz = c - c.mean()
            ncc = float((pz * cz).sum() / (pn * (math.sqrt((cz ** 2).sum()) + 1e-9)))
            if ncc > best:
                best, best_at = ncc, (xx, yy)
    # other content: pixels around the target that differ from the surround colour
    ring_c = np.array(sep["surround_rgb"], dtype=np.float64)
    y0, y1, x0, x1 = max(0, y - zone), min(H, y + h + zone), max(0, x - zone), min(W, x + w + zone)
    region = arr[y0:y1, x0:x1].astype(np.float64)
    other = np.abs(region - ring_c).sum(axis=2) > 60
    yy, xx = np.mgrid[y0:y1, x0:x1]
    outside = (xx < x) | (xx >= x + w) | (yy < y) | (yy >= y + h)
    dx = np.maximum(np.maximum(x - xx, xx - (x + w - 1)), 0)
    dy = np.maximum(np.maximum(y - yy, yy - (y + h - 1)), 0)
    dist = np.hypot(dx, dy)
    candidates = other & outside
    nearest = float(dist[candidates].min()) if candidates.any() else None
    size = max(w, h)
    result = {"target_vs_surround": sep, "nearest_other_content_px": None if nearest is None else round(nearest, 1),
              "nearest_other_content_in_target_sizes": None if nearest is None else round(nearest / size, 2),
              "best_flanker_similarity_ncc": round(best, 3), "best_flanker_at": list(best_at) if best_at else None}
    findings = []
    if sep["luminance_ratio"] < 3.0 and sep["delta_e2000"] < 10:
        findings.append(finding("FAIL", "low-contrast", f"the target is {sep['luminance_ratio']}:1 and {sep['delta_e2000']} CIEDE2000 from its surround; raise the separation before looking at spacing",
                                **sep))
    if best >= 0.7:
        findings.append(finding("WARN", "similar-flankers", f"a neighbouring patch matches the target at {best:.2f} correlation; differentiate their shapes, sizes or colours, not only their spacing",
                                best_at=best_at, ncc=round(best, 3)))
    if nearest is not None and nearest < 0.25 * size:
        findings.append(finding("WARN", "tight-spacing", f"other content sits {nearest:.1f}px ({nearest / size:.2f} target sizes) from the target; widen the gap or separate the layers"))
    if ecc_deg is not None and ppd is not None and nearest is not None:
        critical = 0.5 * ecc_deg * ppd
        centre = nearest + size / 2
        result["bouma_critical_spacing_px"] = round(critical, 1)
        result["nearest_centre_spacing_px"] = round(centre, 1)
        if centre < critical:
            findings.append(finding("WARN", "inside-crowding-zone", f"the nearest neighbour is {centre:.0f}px from the target's centre, inside {critical:.0f}px (half the {ecc_deg} degree eccentricity); "
                                    "expect crowding when this is viewed off-centre. Move things apart, enlarge the target or bring it toward fixation"))
    result.update({"tool": "recognition_stress_sheet", "mode": "crowding", "findings": findings, "status": overall(findings),
                   "notes": ["Bouma's rule (critical spacing about half the eccentricity) is a rule of thumb for peripheral viewing, not a clinical measure",
                             "normalised cross-correlation finds visually similar shapes of the same size, not similar meanings"]})
    return result


def _letter_scene(gap=4, flank=True):
    import numpy as np
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (120, 60), (235, 235, 235))
    d = ImageDraw.Draw(img)
    d.polygon([(54, 40), (60, 14), (66, 40)], outline=(30, 30, 30), width=3)
    d.line([(56, 32), (64, 32)], fill=(30, 30, 30), width=2)
    if flank:
        for off in (-(12 + gap), 12 + gap):
            d.polygon([(54 + off, 40), (60 + off, 14), (66 + off, 40)], outline=(30, 30, 30), width=3)
            d.line([(56 + off, 32), (64 + off, 32)], fill=(30, 30, 30), width=2)
    return np.asarray(img, dtype=np.uint8)


def _self_test():
    import numpy as np
    scene = _letter_scene()
    out = crowding(scene, (50, 12, 20, 30), 5.0, 8.0)
    assert out["best_flanker_similarity_ncc"] > 0.7 and any(f["code"] == "similar-flankers" for f in out["findings"]), out
    assert any(f["code"] == "inside-crowding-zone" for f in out["findings"]), out["findings"]
    alone = crowding(_letter_scene(flank=False), (50, 12, 20, 30), 5.0, 8.0)
    assert alone["status"] == "PASS" and alone["nearest_other_content_px"] is None, alone
    faint = np.full((60, 120, 3), 200, np.uint8)
    faint[14:40, 54:66] = 196
    assert crowding(faint, (50, 12, 20, 30))["status"] == "FAIL"
    variants = make_variants(scene, 24, [1, 3], (60, 30))
    names = [n for n, _ in variants]
    assert len(variants) == 11 and all(t.shape == scene.shape for _, t in variants), names
    sep0 = target_separation(scene, (50, 12, 20, 30))
    sep1 = target_separation(variants[3][1], (50, 12, 20, 30))
    assert sep1["delta_e2000"] < sep0["delta_e2000"] * 0.5, (sep0, sep1)
    return {"status": "PASS", "checks": ["flanked letter: similar flankers and inside the crowding zone", "letter alone passes", "near-invisible target FAIL",
                                          "eleven variants of equal size", "25% contrast keeps under half the separation"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", nargs="?", choices=["variants", "crowding"])
    parser.add_argument("source", nargs="?")
    parser.add_argument("--frames", default="0")
    parser.add_argument("--frame", type=int, default=0)
    parser.add_argument("--target")
    parser.add_argument("--small-width", type=int, default=48)
    parser.add_argument("--blur", help="comma-separated Gaussian sigmas in pixels")
    parser.add_argument("--acuity", help="Snellen fraction such as 20/80 (rough model; needs --ppd)")
    parser.add_argument("--ppd", type=float, help="pixels per degree of visual angle at the viewing distance")
    parser.add_argument("--ecc-deg", type=float, help="eccentricity of the target from fixation in degrees (crowding)")
    parser.add_argument("--fixation", help="X,Y of fixation for the peripheral variant (default: picture centre)")
    parser.add_argument("--fps", type=float)
    parser.add_argument("--output", help="the sheet PNG (variants) or the JSON report (crowding)")
    parser.add_argument("--report", help="JSON report path for variants")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            emit_json(_self_test())
            return 0
        if not (args.command and args.source):
            parser.error("give a command and SOURCE, or --self-test")
        wanted = [int(v) for v in args.frames.split(",")] if args.command == "variants" else [args.frame]
        timeline = open_timeline(args.source, fps=args.fps, analysis_width=None)
        frames = {}
        for index, (t, d, rgba) in enumerate(timeline):
            if index in wanted:
                frames[index] = (t, composite_over(rgba, (255, 255, 255)))
            if index >= max(wanted):
                break
        if not frames:
            raise ValueError(f"none of the frames {wanted} exist")
        box = parse_box(args.target, "--target") if args.target else None
        if args.command == "crowding":
            if not box:
                parser.error("crowding needs --target")
            if (args.ecc_deg is None) != (args.ppd is None):
                raise ValueError("give both --ecc-deg and --ppd for Bouma's rule, or neither")
            report = crowding(frames[wanted[0]][1], box, args.ecc_deg, args.ppd)
            report["frame"] = wanted[0]
            emit_json(report, args.output, args.force, sources=[args.source])
            return 1 if report["status"] == "FAIL" else 0
        if not args.output:
            parser.error("variants needs --output sheet.png")
        sigmas = [float(v) for v in args.blur.split(",")] if args.blur else [1.0, 2.0, 4.0]
        if args.acuity:
            num, _, den = args.acuity.partition("/")
            if not args.ppd:
                raise ValueError("--acuity needs --ppd")
            mar_arcmin = float(den) / float(num)
            sigmas = [round(mar_arcmin / 60.0 * args.ppd / 2.0, 3)]
        items, rows, findings = [], [], []
        for index in sorted(frames):
            t, arr = frames[index]
            fix = tuple(int(float(v)) for v in args.fixation.split(",")) if args.fixation else (arr.shape[1] // 2, arr.shape[0] // 2)
            variants = make_variants(arr, args.small_width, sigmas, fix, box)
            items.append((f"frame {index} @ {t:.0f} ms", variants))
            if box:
                base = target_separation(arr, box)
                for name, tile in variants:
                    sep = target_separation(tile, box)
                    kept = round(100 * sep["delta_e2000"] / base["delta_e2000"], 0) if base["delta_e2000"] else None
                    rows.append({"frame": index, "variant": name, **sep, "separation_kept_pct": kept})
                    if name != "as delivered" and kept is not None and kept < 50 and not name.startswith("greyscale"):
                        findings.append(finding("WARN", "separation-lost", f"frame {index}, {name}: the target keeps {kept:.0f}% of its colour separation from the surround "
                                                f"({sep['luminance_ratio']}:1); check the real task and add a shape, value or size cue", frame=index, variant=name))
        sheet_path = save_image(build_sheet(items), args.output, args.force, sources=[args.source])
        report = {"tool": "recognition_stress_sheet", "mode": "variants", "sheet": sheet_path, "frames": sorted(frames), "variants": [n for n, _ in items[0][1]],
                  "blur_sigmas_px": sigmas, "target_measurements": rows, "findings": findings, "status": overall(findings),
                  "notes": ["simulations: look at the sheet, then repeat the real recognition task with the cue or colour changed"]}
        if args.report:
            import json
            write_text(args.report, json.dumps(report, indent=2) + "\n", args.force, sources=[args.source])
        emit_json(report)
        return 0
    except (ValueError, FileExistsError, FileNotFoundError, RuntimeError) as exc:
        sys.stderr.write(f"recognition_stress_sheet: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

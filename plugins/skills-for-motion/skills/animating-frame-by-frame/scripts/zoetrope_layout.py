#!/usr/bin/env python3
"""Physical cyclic animation displays: plan the rates and the strobing, and lay out printable strips and discs.

Subcommands:
  plan   for a zoetrope (slotted drum), phenakistoscope (slotted disc seen in a mirror), praxinoscope (mirror
         drum, no slits) or strobe zoetrope (models on a turntable lit by a strobe): the turning speed for a
         target frame rate, the strip length and frame pitch, the slit width for a chosen shutter fraction,
         whether the figure stays in place (slits = frames) or walks round (slits = frames + 1 or - 1), the
         strobe pulse that keeps motion blur under --max-blur-mm, and the flash rate. A slit or strobe viewer
         flashes once per frame, far above three a second: that is allowed only for a stated, warned context
         (--warned-context "venue signage and opt-in viewing"), otherwise the plan FAILs and names the
         alternatives (a praxinoscope, which does not strobe, or showing the cycle as video).
  strip  a print-ready zoetrope or praxinoscope strip: the frames in order, each fitted into its cell of one
         pitch by the band height, with cutting ticks at the cell edges, small frame numbers, an optional glue
         tab, at --dpi with the dpi stored and an sRGB profile embedded when Pillow can make one.
  disc   a print-ready phenakistoscope disc: frames around a ring, each turned so its top faces outward and
         mirrored (it is seen reflected), slits at the rim between them, frame 1 at the top and the rest
         anticlockwise; spinning the disc clockwise, seen from the picture side, plays them forward.

Usage:
  zoetrope_layout.py plan --device zoetrope|phenakistoscope|praxinoscope|strobe --frames 12 --fps 12
      [--slits 12] [--diameter-mm 300] [--shutter 0.15] [--radius-mm 150] [--max-blur-mm 1.0]
      [--warned-context "..."]
  zoetrope_layout.py strip --frames dir/ --output strip.png --diameter-mm 300 --band-mm 60 [--dpi 300]
      [--tab-mm 10] [--force]
  zoetrope_layout.py disc --frames dir/ --output disc.png --diameter-mm 280 [--slits N] [--dpi 300] [--force]
  zoetrope_layout.py --self-test
A plan is arithmetic; the optics need a built prototype seen from the real viewing position before scaling up.
Requires Pillow and numpy for strip and disc.
"""
from __future__ import annotations

import argparse
import io
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

from _fbf_io import emit_json, fail_report, finding, finite, list_frames, overall, write_bytes  # noqa: E402

TOOL = "zoetrope_layout"
MM_PER_INCH = 25.4


def plan(device, frames, fps, slits=None, diameter_mm=None, shutter=0.15, radius_mm=None, max_blur_mm=1.0,
         warned_context=None):
    if frames < 2:
        raise ValueError("a cycle needs at least two frames")
    fps = finite(fps, "fps", 0.1, 120)
    out = {"tool": TOOL, "operation": "plan", "device": device, "frames": frames, "fps": fps,
           "cycle_seconds": round(frames / fps, 4)}
    findings = []
    if device in ("zoetrope", "phenakistoscope"):
        slits = slits or frames
        rps = fps / slits
        out.update(slits=slits, revolutions_per_second=round(rps, 4), rpm=round(rps * 60, 2), flash_rate_hz=round(fps, 3))
        drift = slits - frames
        out["figure"] = ("stays in place" if drift == 0 else
                         f"moves {'against' if drift > 0 else 'with'} the spin by one frame pitch per slit")
        if abs(drift) > 1:
            findings.append(finding("WARN", "slit-count", f"{slits} slits for {frames} frames: the figure jumps by "
                                    f"{abs(drift)} pitches per view and breaks up. Use slits = frames, or frames +/- 1 "
                                    "for a walking figure"))
        if diameter_mm:
            d = finite(diameter_mm, "diameter_mm", 10)
            circumference = math.pi * d
            pitch = circumference / slits
            shutter = finite(shutter, "shutter", 0.01, 0.5)
            out.update(circumference_mm=round(circumference, 2), frame_pitch_mm=round(circumference / frames, 2),
                       slit_pitch_mm=round(pitch, 2), slit_width_mm=round(shutter * pitch, 2), shutter_fraction=shutter)
            if shutter > 0.25:
                findings.append(finding("WARN", "wide-slit", "a slit over a quarter of its pitch lets each view smear "
                                        "into the next: narrow it and add light, since brightness falls with the slit"))
        strobing = True
    elif device == "strobe":
        r = finite(radius_mm or 150, "radius_mm", 1)
        rps = fps / frames
        speed = 2 * math.pi * r * rps                                # mm per second at the models' radius
        pulse = finite(max_blur_mm, "max_blur_mm", 0.01) / speed
        out.update(revolutions_per_second=round(rps, 4), rpm=round(rps * 60, 2), strobe_hz=round(fps, 3),
                   flash_rate_hz=round(fps, 3), rim_speed_mm_s=round(speed, 1),
                   max_pulse_ms=round(pulse * 1000, 4), duty_cycle=round(pulse * fps, 5))
        out["note"] = ("the strobe must be locked to the turntable (one flash per model step, from an encoder or a "
                       "synchronised controller); a free-running strobe drifts and the figures crawl")
        strobing = True
    elif device == "praxinoscope":
        if diameter_mm:
            d = finite(diameter_mm, "diameter_mm", 10)
            out.update(circumference_mm=round(math.pi * d, 2), frame_pitch_mm=round(math.pi * d / frames, 2),
                       mirror_ring_diameter_mm=round(d / 2, 2),
                       mirror_face_width_mm=round(d / 2 * math.sin(math.pi / frames), 2))
        rps = fps / frames
        out.update(revolutions_per_second=round(rps, 4), rpm=round(rps * 60, 2), flash_rate_hz=0.0,
                   note="mirrors at half the strip's radius replace the slits: brighter, and no strobing")
        strobing = False
    else:
        raise ValueError("device must be zoetrope, phenakistoscope, praxinoscope or strobe")
    if strobing and out["flash_rate_hz"] > 3:
        if warned_context:
            out["warned_context"] = warned_context
            findings.append(finding("WARN", "strobe-in-warned-context", f"the viewer flashes {out['flash_rate_hz']} times "
                                    f"a second, accepted for this stated, warned context: {warned_context}. Keep the "
                                    "warning at the point of viewing and an unstrobed way to see the work"))
        else:
            findings.append(finding("FAIL", "strobe-flash-rate", f"the viewer flashes {out['flash_rate_hz']} times a "
                                    "second, above three. Strobed physical work is allowed only for a stated, warned "
                                    "context (give --warned-context); otherwise use a praxinoscope, which does not "
                                    "strobe, or show the cycle as video screened for flashing"))
    if fps < 8:
        findings.append(finding("WARN", "slow-cycle", "under about 8 views a second the views read as separate pictures, "
                                "not motion: spin faster or add frames"))
    findings = findings or [finding("PASS", "planned", "rates planned; build a small prototype and view it from the "
                                    "real position before scaling up")]
    out.update(findings=findings, status=overall(findings))
    return out


def _png(image, dpi):
    buf = io.BytesIO()
    kwargs = {"dpi": (dpi, dpi)}
    try:
        from PIL import ImageCms
        kwargs["icc_profile"] = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        profiled = True
    except Exception:  # Pillow built without LittleCMS
        profiled = False
    image.save(buf, format="PNG", **kwargs)
    return buf.getvalue(), profiled


def _fit(im, w, h):
    from PIL import Image
    im = im.convert("RGBA")
    scale = min(w / im.width, h / im.height)
    im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.Resampling.LANCZOS)
    cell = Image.new("RGBA", (w, h), (255, 255, 255, 255))
    cell.alpha_composite(im, ((w - im.width) // 2, (h - im.height) // 2))
    return cell


def strip(paths, output, diameter_mm, band_mm, dpi=300, tab_mm=0.0, force=False):
    from PIL import Image, ImageDraw
    px = dpi / MM_PER_INCH
    n = len(paths)
    length = math.pi * finite(diameter_mm, "diameter_mm", 10)
    pitch_px = length / n * px
    band_px = round(finite(band_mm, "band_mm", 5) * px)
    margin = round(4 * px)
    total_w = round(length * px + tab_mm * px)
    sheet = Image.new("RGB", (total_w, band_px + 2 * margin), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    for i, p in enumerate(paths):
        x0 = round(i * pitch_px)
        x1 = round((i + 1) * pitch_px)
        with Image.open(p) as im:
            cell = _fit(im, x1 - x0, band_px)
        sheet.paste(cell.convert("RGB"), (x0, margin))
        draw.line([(x0, 0), (x0, margin // 2)], fill=(0, 0, 0))
        draw.line([(x0, band_px + margin * 3 // 2), (x0, band_px + 2 * margin)], fill=(0, 0, 0))
        draw.text((x0 + 3, band_px + margin + 1), str(i + 1), fill=(90, 90, 90))
    if tab_mm:
        draw.rectangle([round(length * px), margin, total_w - 1, margin + band_px], outline=(150, 150, 150))
        draw.text((round(length * px) + 3, margin + 3), "glue", fill=(150, 150, 150))
    data, profiled = _png(sheet, dpi)
    write_bytes(output, data, force, paths)
    return {"tool": TOOL, "operation": "strip", "output": str(output), "frames": n, "size_px": list(sheet.size),
            "length_mm": round(length, 2), "pitch_mm": round(length / n, 3), "dpi": dpi, "srgb_profile": profiled,
            "status": "PASS" if profiled else "WARN",
            "findings": [finding("PASS", "strip-written", "print at 100% scale, check one pitch with a ruler, then cut "
                                 "and glue")] if profiled else
                        [finding("WARN", "no-profile", "no sRGB profile embedded; set the print colour handling by hand")]}


def disc(paths, output, diameter_mm, slits=None, dpi=300, force=False):
    from PIL import Image, ImageDraw, ImageOps
    px = dpi / MM_PER_INCH
    n = len(paths)
    slits = slits or n
    size = round(finite(diameter_mm, "diameter_mm", 40) * px)
    c = size / 2
    sheet = Image.new("RGB", (size, size), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    draw.ellipse([1, 1, size - 2, size - 2], outline=(0, 0, 0), width=max(1, round(0.3 * px)))
    ring_r = 0.62 * c
    cell = round(min(2 * math.pi * ring_r / n * 0.9, 0.4 * c))
    for i, p in enumerate(paths):
        with Image.open(p) as im:
            frame = ImageOps.mirror(_fit(im, cell, cell))            # seen in a mirror, so drawn reversed
        angle = 360.0 * i / n                                         # anticlockwise from the top
        rot = frame.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True, fillcolor=(255, 255, 255, 0))
        theta = math.radians(90 + angle)
        x, y = c + ring_r * math.cos(theta), c - ring_r * math.sin(theta)
        sheet.paste(rot.convert("RGB"), (round(x - rot.width / 2), round(y - rot.height / 2)), rot)
    slit_w = 2 * math.pi * 0.9 * c / slits * 0.15
    for k in range(slits):
        theta = math.radians(90 + 360.0 * (k + 0.5) / slits)
        ux, uy = math.cos(theta), -math.sin(theta)
        vx, vy = -uy, ux
        r0, r1 = 0.82 * c, 0.97 * c
        corners = [(c + ux * r + vx * s, c + uy * r + vy * s) for r, s in
                   ((r0, -slit_w / 2), (r1, -slit_w / 2), (r1, slit_w / 2), (r0, slit_w / 2))]
        draw.polygon(corners, fill=(0, 0, 0))
    draw.ellipse([c - 0.02 * c, c - 0.02 * c, c + 0.02 * c, c + 0.02 * c], outline=(0, 0, 0))
    data, profiled = _png(sheet, dpi)
    write_bytes(output, data, force, paths)
    findings = [finding("PASS", "disc-written", "frame 1 at the top, the rest anticlockwise; spin clockwise (seen from "
                        "the pictures) in front of a mirror and look through the slits; print a small test first")]
    if slits != n and abs(slits - n) > 1:
        findings = [finding("WARN", "slit-count", "slits differ from frames by more than one; the figure will break up")]
    return {"tool": TOOL, "operation": "disc", "output": str(output), "frames": n, "slits": slits, "size_px": [size, size],
            "dpi": dpi, "srgb_profile": profiled, "findings": findings, "status": overall(findings)}


# ---------------------------------------------------------------- self-test
def self_test():
    from PIL import Image, ImageDraw
    z = plan("zoetrope", 12, 12, diameter_mm=300, shutter=0.15)
    assert z["status"] == "FAIL" and abs(z["rpm"] - 60) < 1e-9 and abs(z["slit_pitch_mm"] - 78.54) < 0.01, z
    ok = plan("zoetrope", 12, 12, diameter_mm=300, warned_context="gallery wall label and opt-in viewing")
    assert ok["status"] == "WARN" and ok["warned_context"]
    walk = plan("zoetrope", 12, 12, slits=13, warned_context="x")
    assert "moves" in walk["figure"]
    pr = plan("praxinoscope", 12, 12, diameter_mm=300)
    assert pr["status"] == "PASS" and pr["flash_rate_hz"] == 0 and pr["mirror_ring_diameter_mm"] == 150
    st = plan("strobe", 24, 24, radius_mm=150, max_blur_mm=1.0, warned_context="ticketed, warned room")
    assert abs(st["rim_speed_mm_s"] - 942.5) < 0.1 and abs(st["max_pulse_ms"] - 1.061) < 0.01, st
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        frames = root / "f"
        frames.mkdir()
        for i in range(8):
            im = Image.new("RGB", (60, 60), (255, 255, 255))
            ImageDraw.Draw(im).ellipse([10 + 4 * i, 20, 26 + 4 * i, 36], fill=(200, 30, 30))
            im.save(frames / f"z{i:02d}.png")
        paths = list_frames(frames, "*.png")
        s = strip(paths, root / "strip.png", 100, 20, dpi=150, tab_mm=8)
        with Image.open(root / "strip.png") as im:
            assert abs(im.info["dpi"][0] - 150) < 0.5
            expected = round((math.pi * 100 + 8) * 150 / 25.4)
            assert abs(im.width - expected) <= 1, (im.width, expected)
        d = disc(paths, root / "disc.png", 120, dpi=150)
        assert d["status"] == "PASS" and d["size_px"][0] == round(120 * 150 / 25.4)
        try:
            disc(paths, root / "disc.png", 120, dpi=150)
            raise AssertionError("existing output must not be replaced without --force")
        except FileExistsError:
            pass
        assert s["frames"] == 8
    return {"tool": TOOL, "self_test": "PASS", "checks": ["zoetrope rates", "strobe refused without warned context",
                                                          "warned context accepted", "walking figure", "praxinoscope",
                                                          "strobe pulse", "strip size and dpi", "disc", "refuse overwrite"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in tests")
    sub = parser.add_subparsers(dest="cmd")
    p = sub.add_parser("plan")
    p.add_argument("--device", required=True, choices=("zoetrope", "phenakistoscope", "praxinoscope", "strobe"))
    p.add_argument("--frames", type=int, required=True)
    p.add_argument("--fps", type=float, required=True)
    p.add_argument("--slits", type=int)
    p.add_argument("--diameter-mm", type=float)
    p.add_argument("--shutter", type=float, default=0.15, help="slit width as a fraction of the slit pitch")
    p.add_argument("--radius-mm", type=float, help="radius of the models on a strobe turntable")
    p.add_argument("--max-blur-mm", type=float, default=1.0)
    p.add_argument("--warned-context", help="the stated, warned viewing context that accepts strobing")
    for name in ("strip", "disc"):
        p = sub.add_parser(name)
        p.add_argument("--frames", required=True)
        p.add_argument("--pattern", default="*")
        p.add_argument("--output", required=True)
        p.add_argument("--diameter-mm", type=float, required=True)
        p.add_argument("--dpi", type=int, default=300)
        p.add_argument("--force", action="store_true")
        if name == "strip":
            p.add_argument("--band-mm", type=float, required=True)
            p.add_argument("--tab-mm", type=float, default=0.0)
        else:
            p.add_argument("--slits", type=int)
    args = parser.parse_args(argv)
    if args.self_test:
        emit_json(self_test())
        return 0
    if not args.cmd:
        parser.error("choose plan, strip or disc, or --self-test")
    try:
        if args.cmd == "plan":
            report = plan(args.device, args.frames, args.fps, args.slits, args.diameter_mm, args.shutter,
                          args.radius_mm, args.max_blur_mm, args.warned_context)
        elif args.cmd == "strip":
            report = strip(list_frames(args.frames, args.pattern), args.output, args.diameter_mm, args.band_mm,
                           args.dpi, args.tab_mm, args.force)
        else:
            report = disc(list_frames(args.frames, args.pattern), args.output, args.diameter_mm, args.slits,
                          args.dpi, args.force)
        emit_json(report)
    except (ValueError, OSError, KeyError) as exc:
        emit_json(fail_report(TOOL, exc))
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())

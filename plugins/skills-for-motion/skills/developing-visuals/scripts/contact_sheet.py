#!/usr/bin/env python3
"""Contact sheets, representative-frame selection and sequence profiles from real frames or video.

Subcommands
  sheet    Lay out images (or frames sampled from a video) as a labelled contact sheet. Every cell is scaled
           once, with its scale reported; an index file maps each cell back to its original file (and time).
           Unreadable inputs are listed, not dropped. A sheet gives overview; it cannot show pacing or
           final-size reading.
  select   Choose representative frames: the first and last, the quietest, the densest, the biggest change
           (transition) and the harshest tonal extreme, then frames that are farthest from those chosen on
           tone, contrast, detail, colour and change. Each chosen frame carries its reasons. The chosen
           frames are copied to --outdir with a selection file.
  profile  Per-frame lightness, contrast, colour, detail and change through a sequence, drawn as a chart and a
           colour strip, with flags for a sequence in which every frame is a climax or no frame is neutral.

Video input (--video FILE with --every SECONDS or --fps N) needs ffmpeg; without it the video route is NOT RUN
and the error says so. Frame times are from the sampling rate. Exit 0 for PASS or WARN, 1 for FAIL, 2 for
unusable input.

Usage
  contact_sheet.py sheet inputs... [--video clip.mp4 --every 1.0] [--cols 6] [--cell 240x160] [--same-scale]
        --output sheet.png --index index.json [--force]
  contact_sheet.py select frames/ [--count 8] --outdir picks/ [--sheet picks.png]
  contact_sheet.py profile frames/ --chart profile.png [--strip colour-strip.png] [--fps 24]
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _vd_core as core  # noqa: E402


# ---------------------------------------------------------------- inputs
def video_frames(video, outdir, every=None, fps=None, max_frames=240):
    ffmpeg = core.find_ffmpeg()
    if not ffmpeg:
        raise ValueError("NOT RUN: ffmpeg was not found on PATH or in imageio-ffmpeg; supply image frames instead")
    rate = (1.0 / every) if every else (fps or 2.0)
    cmd = [ffmpeg, "-v", "error", "-y", "-i", str(video), "-vf", f"fps={rate:g},scale='min(960,iw)':-2", "-frames:v", str(max_frames), str(Path(outdir) / "f%05d.png")]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    if r.returncode != 0:
        raise ValueError(f"ffmpeg failed: {r.stderr.strip()[:300]}")
    files = sorted(Path(outdir).glob("f*.png"), key=core.natural_key)
    if not files:
        raise ValueError("ffmpeg produced no frames")
    return [(p, i / rate) for i, p in enumerate(files)], ffmpeg


def gather(args, workdir):
    items, notes = [], {}
    if getattr(args, "video", None):
        frames, ffmpeg = video_frames(args.video, workdir, getattr(args, "every", None), getattr(args, "fps", None))
        items += [(p, t, str(args.video)) for p, t in frames]
        notes["ffmpeg"] = ffmpeg
    for p in core.expand_inputs(args.inputs) if args.inputs else []:
        items.append((p, None, str(p)))
    if not items:
        raise ValueError("no images or video given")
    return items, notes


def frame_features(path):
    lstar, rgb, _ = core.load_lstar(path, max_side=480)
    lab = core.lab_from_rgb(rgb)
    short = min(lstar.shape)
    fine = lstar - core.gaussian(lstar, max(0.8, 0.0035 * short))
    mid = core.gaussian(lstar, max(1.0, 0.004 * short)) - core.gaussian(lstar, max(2.0, 0.02 * short))
    small = np.asarray(core.array_to_image(core.lstar_to_gray(lstar)).resize((48, 32)), dtype=np.float64)
    return {"mean_L": float(lstar.mean()), "contrast": float(lstar.std()), "chroma": float(np.hypot(lab[..., 1], lab[..., 2]).mean()),
            "detail": float(np.sqrt((fine ** 2).mean() + (mid ** 2).mean())), "clipped": float(((lstar > 98) | (lstar < 2)).mean()),
            "mean_rgb": [float(v) for v in (rgb.reshape(-1, 3).mean(axis=0) * 255)], "thumb": small}


def with_change(feats):
    out, prev = [], None
    for f in feats:
        out.append({**f, "change": 0.0 if prev is None else float(np.abs(f["thumb"] - prev["thumb"]).mean() / 255 * 100)})
        prev = f
    return out


# ---------------------------------------------------------------- sheet
def cmd_sheet(args):
    from PIL import Image
    findings, cells, index, unreadable = [], [], [], []
    with tempfile.TemporaryDirectory() as work:
        items, notes = gather(args, work)
        for i, (p, t, origin) in enumerate(items):
            try:
                im = core.open_rgba(p)
            except Exception as exc:
                unreadable.append({"file": str(p), "error": str(exc)[:120]})
                continue
            cells.append((im, f"{len(cells):02d} {Path(p).name}" if t is None else f"{len(cells):02d} t={t:.2f}s"))
            index.append({"cell": len(cells) - 1, "source": origin, "file": str(p) if t is None else None, "time_s": t, "native_size": list(im.size)})
        if not cells:
            raise ValueError("none of the inputs could be read")
        cw, ch = args.cell
        scale_floor = None
        if args.same_scale:
            scale_floor = min(min(cw / im.width, ch / im.height, 1.0) for im, _ in cells)
            cells = [(im.resize((max(1, round(im.width * scale_floor)), max(1, round(im.height * scale_floor))), Image.LANCZOS), lab) for im, lab in cells]
        sheet, placements = core.contact_sheet(cells, args.cols, args.cell, title=args.title)
        for ix, pl in zip(index, placements):
            ix["preview_scale"] = pl["scale"] if scale_floor is None else round(scale_floor, 4)
        smallest = min(ix["preview_scale"] for ix in index)
        if smallest < 0.25:
            findings.append(core.finding("WARN", "small-preview", f"the smallest preview is {smallest:.0%} of native size",
                                         "a contact sheet shows overview, not final-size reading; open the originals to judge detail, and play the sequence to judge pacing"))
        if unreadable:
            findings.append(core.finding("WARN", "unreadable-input", f"{len(unreadable)} input(s) could not be read", "they are listed in the report; repair or replace them"))
        core.save_image(sheet, args.output, args.force)
        report = {"tool": "contact_sheet", "command": "sheet", "output": str(Path(args.output).resolve()), "cells": len(index), "columns": args.cols,
                  "cell_size": list(args.cell), "index": index, "unreadable": unreadable, "findings": findings, "status": core.status_of(findings), **notes}
        if args.index:
            core.write_text(args.index, json.dumps({"sheet": report["output"], "index": index, "unreadable": unreadable}, indent=2) + "\n", args.force)
            report["index_file"] = str(Path(args.index).resolve())
    return report


# ---------------------------------------------------------------- select
def pick_frames(feats, count, keep_ends=True):
    n = len(feats)
    count = min(count, n)
    chosen, reasons = [], {}

    def add(i, why):
        if i not in chosen and len(chosen) < count:
            chosen.append(i)
        if i in chosen:
            reasons.setdefault(i, []).append(why)
    if keep_ends:
        add(0, "first")
        add(n - 1, "last")
    add(int(np.argmin([f["detail"] for f in feats])), "quietest")
    add(int(np.argmax([f["detail"] for f in feats])), "densest")
    if n > 1:
        add(int(np.argmax([f["change"] for f in feats])), "largest change (transition)")
    add(int(np.argmax([f["clipped"] + abs(f["mean_L"] - 50) / 100 for f in feats])), "harshest tonal extreme")
    keys = ["mean_L", "contrast", "chroma", "detail", "change"]
    arr = np.array([[f[k] for k in keys] for f in feats])
    z = (arr - arr.mean(axis=0)) / np.where(arr.std(axis=0) < 1e-9, 1.0, arr.std(axis=0))
    while len(chosen) < count:
        far = [(min(np.linalg.norm(z[i] - z[j]) for j in chosen), i) for i in range(n) if i not in chosen]
        if not far:
            break
        d, i = max(far)
        add(i, f"most different from those chosen (distance {d:.2f})")
    return sorted(chosen), reasons


def cmd_select(args):
    findings = []
    with tempfile.TemporaryDirectory() as work:
        items, notes = gather(args, work)
        if len(items) < 3:
            raise ValueError("select needs at least three frames")
        feats = with_change([frame_features(p) for p, _, _ in items])
        chosen, reasons = pick_frames(feats, args.count, not args.no_ends)
        outdir = Path(args.outdir)
        rows, tiles = [], []
        for rank, i in enumerate(chosen):
            p, t, origin = items[i]
            safe = "_".join(reasons[i][0].split()[:2]).replace("(", "").replace(")", "")
            dest = outdir / f"{rank + 1:02d}_{safe}_{Path(p).stem}{Path(p).suffix}"
            core.write_bytes(dest, Path(p).read_bytes(), args.force)
            f = feats[i]
            rows.append({"order": rank + 1, "index": i, "time_s": t, "source": origin, "copied_to": str(dest.resolve()), "reasons": reasons[i],
                         "mean_L": round(f["mean_L"], 2), "contrast": round(f["contrast"], 2), "detail": round(f["detail"], 3), "chroma": round(f["chroma"], 2), "change": round(f["change"], 3)})
            tiles.append((core.open_rgba(p), f"{rank + 1:02d} #{i}" + (f" t={t:.2f}s" if t is not None else "") + f" {reasons[i][0][:18]}"))
        if args.count >= len(items):
            findings.append(core.finding("WARN", "selected-everything", "the count equals or exceeds the number of frames", "lower --count; a sample is useful only when it leaves frames out"))
        report = {"tool": "contact_sheet", "command": "select", "frames_considered": len(items), "selected": rows, "findings": findings, "status": core.status_of(findings),
                  "note": "Frames were chosen by measured tone, contrast, detail, colour and change. Key states are not the same thing as the temporal sample rate: judge timing in playback.", **notes}
        if args.sheet:
            sheet, _ = core.contact_sheet(tiles, min(4, len(tiles)), (260, 175), title="Representative frames")
            core.save_image(sheet, args.sheet, args.force)
            report["sheet"] = str(Path(args.sheet).resolve())
    return report


# ---------------------------------------------------------------- profile
def draw_chart(rows, size=(900, 520)):
    from PIL import Image, ImageDraw
    w, h = size
    img = Image.new("RGB", (w, h), (250, 250, 250))
    d = ImageDraw.Draw(img)
    font = core.get_font(12)
    series = [("detail", (200, 60, 50)), ("contrast", (50, 90, 200)), ("chroma", (40, 150, 90)), ("change", (140, 90, 190)), ("mean_L", (80, 80, 80))]
    left, top, right, bottom = 70, 20, w - 20, h - 40
    d.rectangle((left, top, right, bottom), outline=(180, 180, 180))
    n = len(rows)
    for name, colour in series:
        v = np.array([r[name] for r in rows], dtype=np.float64)
        top_v = max(float(v.max()), 1e-9)
        pts = [(left + (right - left) * (i / max(n - 1, 1)), bottom - (bottom - top) * float(v[i] / top_v)) for i in range(n)]
        d.line(pts, fill=colour, width=2)
        d.text((right - 120, top + 4 + 14 * [s[0] for s in series].index(name)), f"{name} (max {top_v:.1f})", fill=colour, font=font)
    d.text((left, bottom + 8), "frame order (left to right); each series is scaled to its own maximum", fill=(60, 60, 60), font=font)
    return img


def cmd_profile(args):
    findings = []
    with tempfile.TemporaryDirectory() as work:
        items, notes = gather(args, work)
        if len(items) < 4:
            raise ValueError("profile needs at least four frames")
        feats = with_change([frame_features(p) for p, _, _ in items])
        fps = args.fps
        rows = []
        for i, f in enumerate(feats):
            t = items[i][1] if items[i][1] is not None else (i / fps if fps else None)
            rows.append({"frame": i, "time_s": None if t is None else round(t, 3), "mean_L": round(f["mean_L"], 2), "contrast": round(f["contrast"], 2),
                         "chroma": round(f["chroma"], 2), "detail": round(f["detail"], 3), "clipped": round(f["clipped"], 4), "change": round(f["change"], 3),
                         "mean_rgb": [round(v) for v in f["mean_rgb"]]})
        det = np.array([r["detail"] for r in rows])
        chroma = np.array([r["chroma"] for r in rows])
        climax = float((det >= 0.8 * det.max()).mean()) if det.max() > 0 else 0.0
        order = np.argsort(det)[::-1]
        valley = False
        if len(rows) >= 6:
            a, b = sorted(order[:2])
            valley = bool(det[a:b + 1].min() <= 0.5 * det.max()) if b - a > 1 else False
        if len(rows) >= 6 and climax > 0.6:
            findings.append(core.finding("WARN", "every-frame-a-climax", f"{climax:.0%} of frames carry at least 80% of the peak detail",
                                         "density should follow communication and emotional structure; quiet frames give the peaks meaning"))
        elif len(rows) >= 6 and not valley and climax > 0.3:
            findings.append(core.finding("WARN", "no-recovery", "no quiet passage separates the two densest frames", "add a recovery passage before the next peak"))
        if len(rows) >= 8 and chroma.max() > 0 and float((chroma <= 0.25 * chroma.max()).mean()) == 0.0:
            findings.append(core.finding("WARN", "no-neutral-passage", "no frame is close to neutral in colour",
                                         "include neutral recovery passages so colour peaks stay meaningful; confirm the colour script as a timed strip, not as separate frames"))
        report = {"tool": "contact_sheet", "command": "profile", "frames": rows, "peak_detail_fraction_of_frames": round(climax, 3), "quiet_valley_between_peaks": valley,
                  "findings": findings, "status": core.status_of(findings),
                  "interpretation_boundary": "The profile plots measured image statistics. It is a diagnostic of rhythm and density, not of story value; review the sequence at speed.", **notes}
        if args.chart:
            core.save_image(draw_chart(rows), args.chart, args.force)
            report["chart"] = str(Path(args.chart).resolve())
        if args.strip:
            from PIL import Image
            strip = Image.new("RGB", (len(rows) * max(4, 900 // len(rows)), 120))
            bw = strip.width // len(rows)
            for i, r in enumerate(rows):
                strip.paste(tuple(r["mean_rgb"]), (i * bw, 0, (i + 1) * bw, 120))
            core.save_image(strip, args.strip, args.force)
            report["strip"] = str(Path(args.strip).resolve())
    return report


# ---------------------------------------------------------------- self-test
def self_test():
    from PIL import Image, ImageDraw
    checks = 0
    rng = np.random.default_rng(4)
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        frames = td / "frames"
        frames.mkdir()
        detail = [0, 1, 2, 8, 20, 4, 1, 0, 15, 25]
        for i, dv in enumerate(detail):
            base = np.full((90, 160, 3), 120.0)
            base[:, :, 0] += 10 * i
            base += rng.normal(0, dv, (90, 160, 1)) if dv else 0
            Image.fromarray(np.clip(base, 0, 255).astype(np.uint8)).save(frames / f"f{i:02d}.png")
        (frames / "bad.png").write_bytes(b"not an image")
        ns = argparse.Namespace(inputs=[str(frames)], video=None, every=None, fps=None, cols=4, cell=(120, 80), same_scale=False, title="t", output=str(td / "s.png"),
                                index=str(td / "i.json"), force=False)
        rep = cmd_sheet(ns)
        assert rep["cells"] == 10 and len(rep["unreadable"]) == 1 and rep["status"] == "WARN"
        idx = json.loads((td / "i.json").read_text())["index"]
        assert Path(idx[3]["file"]).name == "f03.png"
        checks += 3
        (frames / "bad.png").unlink()
        sel = cmd_select(argparse.Namespace(inputs=[str(frames)], video=None, every=None, fps=None, count=5, no_ends=False, outdir=str(td / "picks"), sheet=str(td / "p.png"), force=False))
        by_index = {r["index"]: r["reasons"] for r in sel["selected"]}
        reasons = {x for r in sel["selected"] for x in r["reasons"]}
        assert {"first", "last", "quietest", "densest"} <= reasons and len(list((td / "picks").glob("*.png"))) == 5
        assert "densest" in by_index[9] and "first" in by_index[0] and len(by_index) == 5
        checks += 3
        flat = td / "flat"
        flat.mkdir()
        for i in range(10):
            Image.fromarray(np.clip(np.full((90, 160, 3), 120.0) + rng.normal(0, 12, (90, 160, 1)), 0, 255).astype(np.uint8)).save(flat / f"f{i:02d}.png")
        pf = cmd_profile(argparse.Namespace(inputs=[str(flat)], video=None, every=None, fps=24.0, chart=str(td / "c.png"), strip=str(td / "st.png"), force=False))
        assert any(f["code"] == "every-frame-a-climax" for f in pf["findings"]) and (td / "c.png").exists() and pf["frames"][1]["time_s"] == round(1 / 24, 3)
        pv = cmd_profile(argparse.Namespace(inputs=[str(frames)], video=None, every=None, fps=None, chart=None, strip=None, force=False))
        assert not any(f["code"] == "every-frame-a-climax" for f in pv["findings"]) and pv["quiet_valley_between_peaks"]
        checks += 3
        try:
            cmd_sheet(ns)
            raise AssertionError("existing sheet was overwritten")
        except FileExistsError:
            checks += 1
        ffmpeg = core.find_ffmpeg()
        if ffmpeg:
            clip = td / "clip.mp4"
            r = subprocess.run([ffmpeg, "-v", "error", "-y", "-framerate", "5", "-i", str(frames / "f%02d.png"), "-pix_fmt", "yuv420p", str(clip)], capture_output=True, text=True)
            if r.returncode == 0:
                vs = cmd_select(argparse.Namespace(inputs=[], video=str(clip), every=0.4, fps=None, count=4, no_ends=False, outdir=str(td / "vpicks"), sheet=None, force=False))
                assert len(vs["selected"]) == 4 and vs["selected"][0]["time_s"] is not None
                checks += 1
    print('{"self_test": "PASS", "checks": %d}' % checks)


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = ap.add_subparsers(dest="command")

    def common(p, video=True):
        p.add_argument("inputs", nargs="*", help="images, folders or patterns")
        if video:
            p.add_argument("--video", help="video to sample (needs ffmpeg)")
            p.add_argument("--every", type=float, help="sample one frame every N seconds")
            p.add_argument("--fps", type=float, help="sample rate in frames per second (default 2); also the time base for image sequences in profile")
        p.add_argument("--report", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing output files")
    s = sub.add_parser("sheet", help="labelled contact sheet with an index")
    common(s)
    s.add_argument("--cols", type=int, default=6)
    s.add_argument("--cell", type=core.parse_size, default=(240, 160), help="cell size WxH")
    s.add_argument("--same-scale", action="store_true", help="draw every image at one scale factor so relative sizes are kept")
    s.add_argument("--title")
    s.add_argument("--output", required=True)
    s.add_argument("--index", help="write the cell-to-original index here")
    sel = sub.add_parser("select", help="representative frames with reasons")
    common(sel)
    sel.add_argument("--count", type=int, default=8)
    sel.add_argument("--no-ends", action="store_true", help="do not force the first and last frames")
    sel.add_argument("--outdir", required=True)
    sel.add_argument("--sheet")
    pr = sub.add_parser("profile", help="tone, density and colour through a sequence")
    common(pr)
    pr.add_argument("--chart", help="write the profile chart here (PNG)")
    pr.add_argument("--strip", help="write the colour strip here (PNG)")
    return ap


def main(argv=None):
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    if not args.command:
        ap.error("choose sheet, select or profile (or --self-test)")
    try:
        report = {"sheet": cmd_sheet, "select": cmd_select, "profile": cmd_profile}[args.command](args)
        core.emit_json(report, args.report, args.force)
        return core.exit_code(report)
    except (ValueError, FileNotFoundError, FileExistsError, OSError, subprocess.TimeoutExpired) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

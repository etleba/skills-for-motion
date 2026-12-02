#!/usr/bin/env python3
"""Render a staged chart transition to frames that can be inspected.

Reads a chart-transition spec (assets/chart-transition.schema.json), plans it with
transition_plan.py (or checks the authored "schedule" it carries, or uses --plan), then draws
every frame with Pillow:

  * bars, points or lines from the real before and after rows, keyed by identity;
  * axes that rescale in their own stage, old ticks fading out and new ticks fading in at the
    positions the moving scale gives them;
  * intervals carried through every stage (whiskers on bars and points, a band on lines),
    moving only between their real before and after bounds;
  * missing values drawn as their declared kind (no data, suppressed, redacted, n/a, pending,
    unavailable) with a hatched marker at the baseline: a value that becomes missing fades
    where it stands and never drops to zero;
  * optional value labels interpolated in their own format and landing exactly, ghost ticks at
    the before values (chart.comparison = "ghost"), and the before/after state labels.

Outputs (each refuses to overwrite without --force):
  --frames-dir DIR   frame_00000.png ... at --fps (default 30)
  --sheet PNG        contact sheet of the first frame, every stage start and end, and the last frame
  --final PNG        the settled comparison still (the static and reduced-motion equivalent)
  --report JSON      plan, findings and per-frame mark values with pixel geometry and scales,
                     the input frame_value_readback.py uses to check the delivered pixels
  --video MP4        H.264 via imageio-ffmpeg's bundled ffmpeg (NOT RUN when it is missing)

Mark colours (chart.colour, chart.colours by key or series) should differ from the interval,
ghost and missing colours so frames can be read back by colour.

Usage:
  chart_transition_render.py SPEC.json --frames-dir out/frames --sheet out/sheet.png --report out/report.json
  chart_transition_render.py --self-test
"""
from __future__ import annotations

import argparse
import math
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _chart_model as cm  # noqa: E402
from _data_io import emit_json, finding, load_json, overall, prepare_dir, run_cli, save_png, write_text  # noqa: E402
from _schema_check import require_valid  # noqa: E402
from transition_plan import make_plan  # noqa: E402

BG, INK, GRID, AXIS = (255, 255, 255), (31, 35, 40), (228, 231, 235), (87, 96, 106)
MARK = "#2f6db5"
INTERVAL, GHOST, MISSING = (36, 41, 47), (140, 149, 159), (140, 149, 159)


def hex_rgb(text):
    text = text.lstrip("#")
    return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))


def _font(size):
    from PIL import ImageFont
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _hatch(draw, box, colour, alpha, spacing):
    x0, y0, x1, y1 = box
    if x1 <= x0 or y1 <= y0:
        return
    c = x0 - y1
    while c < x1 - y0:
        # the line x - y = c clipped to the box
        pts = []
        for x, y in ((c + y0, y0), (c + y1, y1), (x0, x0 - c), (x1, x1 - c)):
            if x0 - 1e-6 <= x <= x1 + 1e-6 and y0 - 1e-6 <= y <= y1 + 1e-6:
                pts.append((x, y))
        if len(pts) >= 2:
            pts.sort()
            draw.line([pts[0], pts[-1]], fill=colour + (int(255 * alpha),), width=max(1, int(spacing / 5)))
        c += spacing


def _alpha(colour, a):
    return colour + (max(0, min(255, int(round(255 * a)))),)


def _text(img, draw, xy, text, colour, font, anchor, alpha):
    """Draw text at an opacity. Pillow's ImageDraw ignores the alpha of a text fill, so the glyphs are
    drawn into a small mask, the mask is scaled by the opacity and the colour is pasted through it."""
    from PIL import Image, ImageDraw
    if not text or alpha <= 0.004:
        return
    if alpha >= 0.996:
        draw.text(xy, text, fill=colour + (255,), font=font, anchor=anchor)
        return
    x0, y0, x1, y1 = draw.textbbox(xy, text, font=font, anchor=anchor)
    x0, y0, x1, y1 = int(math.floor(x0)), int(math.floor(y0)), int(math.ceil(x1)), int(math.ceil(y1))
    if x1 <= x0 or y1 <= y0:
        return
    mask = Image.new("L", (x1 - x0, y1 - y0), 0)
    ImageDraw.Draw(mask).text((xy[0] - x0, xy[1] - y0), text, fill=255, font=font, anchor=anchor)
    mask = mask.point(lambda v: int(round(v * alpha)))
    img.paste(Image.new("RGB", mask.size, colour), (x0, y0), mask)


def draw_frame(model, state, scale=2):
    """Draw one frame state; returns an RGB Pillow image at the chart's size."""
    from PIL import Image, ImageDraw
    ch, s = model.chart, scale
    W, H = model.width, model.height
    img = Image.new("RGB", (W * s, H * s), BG)
    d = ImageDraw.Draw(img, "RGBA")
    left, top, right, bottom = model.plot
    small, normal = _font(11 * s), _font(13 * s)
    ydom = state["y_domain"]
    yscale = ch["y"]["scale"]
    # gridlines and y ticks
    yt = state["y_ticks"]
    def hrule(y_out, colour, alpha):
        # a one-pixel rule on a whole output row, so the downsample keeps it crisp and in its own colour
        row = int(math.floor(y_out))
        d.rectangle([left * s, row * s, right * s - 1, (row + 1) * s - 1], fill=_alpha(colour, alpha))
    for tk, label in zip(yt, cm.tick_labels([tk["value"] for tk in yt], yscale)):
        y = tk["px"] * s
        hrule(min(tk["px"], bottom - 1), GRID, tk["opacity"])
        _text(img, d, ((left - 6) * s, y), label, AXIS, small, "rm", tk["opacity"])
    xt = state["x_ticks"]
    for tk, label in zip(xt, cm.tick_labels([tk["value"] for tk in xt], ch["x"]["scale"])):
        x = tk["px"] * s
        d.line([(x, bottom * s), (x, (bottom + 4) * s)], fill=_alpha(AXIS, tk["opacity"]), width=s)
        _text(img, d, (x, (bottom + 7) * s), label, AXIS, small, "mt", tk["opacity"])
    # baseline: zero when the domain contains it
    base_val = 0.0 if cm.contains(ydom, 0.0) and yscale != "log" else ydom[0]
    base_px = cm.project(base_val, ydom, bottom, top, yscale) * s
    colours = ch.get("colours", {})

    def colour_of(mk):
        return hex_rgb(mk.get("colour") or colours.get(mk["key"]) or colours.get(str(mk.get("series"))) or ch.get("colour", MARK))
    fmt = model.fmt
    if ch["type"] == "bar":
        for mk in state["marks"]:
            g = mk.get("geometry")
            if not g:
                continue
            x0, x1 = (g["cx"] - g["width"] / 2) * s, (g["cx"] + g["width"] / 2) * s
            col = colour_of(mk)
            if mk["value"] is not None and mk["opacity"] > 0.001:
                y_top = g["top"] * s
                ya, yb = sorted((y_top, g["base"] * s))
                d.rectangle([x0, ya, x1, yb], fill=_alpha(col, mk["opacity"]))
                if mk["partial"]:
                    _hatch(d, (x0, ya, x1, yb), (255, 255, 255), 0.6 * mk["opacity"], 6 * s)
                if ch.get("labels") and mk["value_label_opacity"] > 0.05:
                    text = cm.format_value(round(mk["value"]) if fmt.get("integer") else mk["value"], fmt)
                    label_y = ya
                    if mk["upper"] is not None and mk["interval_opacity"] > 0.001:
                        label_y = min(ya, cm.project(mk["upper"], ydom, bottom, top, yscale) * s)
                    _text(img, d, ((x0 + x1) / 2, label_y - 3 * s), text, INK, small, "mb", mk["value_label_opacity"])
            if mk["missing"] and mk["missing_opacity"] > 0.001:
                hb = (x0, g["base"] * s - 10 * s, x1, g["base"] * s)
                d.rectangle(hb, outline=_alpha(MISSING, mk["missing_opacity"]), width=s)
                _hatch(d, hb, MISSING, mk["missing_opacity"], 4 * s)
                _text(img, d, ((x0 + x1) / 2, g["base"] * s - 12 * s), cm.MISSING_LABEL[mk["missing"]], AXIS, small, "mb",
                      mk["missing_opacity"])
            if mk.get("ghost") and mk["opacity"] > 0.001:
                gy = cm.project(mk["ghost"]["value"], ydom, bottom, top, yscale) * s
                d.line([(x0, gy), (x1, gy)], fill=_alpha(GHOST, mk["ghost"]["opacity"]), width=2 * s)
            if mk["lower"] is not None and mk["interval_opacity"] > 0.001:
                yl = cm.project(mk["lower"], ydom, bottom, top, yscale) * s
                yu = cm.project(mk["upper"], ydom, bottom, top, yscale) * s
                cx = g["cx"] * s
                op = mk["interval_opacity"]
                d.line([(cx, yl), (cx, yu)], fill=_alpha(INTERVAL, op), width=s)
                for yy in (yl, yu):
                    d.line([(cx - 4 * s, yy), (cx + 4 * s, yy)], fill=_alpha(INTERVAL, op), width=s)
            _text(img, d, (g["cx"] * s, (bottom + 7) * s), str(mk["label"]), INK, small, "mt", mk["label_opacity"])
    else:
        series = {}
        for mk in state["marks"]:
            series.setdefault(mk.get("series") or "_", []).append(mk)
        for name, pts in series.items():
            pts = [p for p in pts if p.get("geometry")]
            pts.sort(key=lambda p: p["x_value"])
            col = colour_of(pts[0]) if pts else hex_rgb(MARK)
            if ch["type"] == "line":
                # interval band between consecutive points that both have bounds
                for a, b in zip(pts, pts[1:]):
                    if a["lower"] is not None and b["lower"] is not None and a["value"] is not None and b["value"] is not None:
                        op = min(a["interval_opacity"], b["interval_opacity"])
                        if op > 0.001:
                            poly = [(a["geometry"]["cx"] * s, cm.project(a["upper"], ydom, bottom, top, yscale) * s),
                                    (b["geometry"]["cx"] * s, cm.project(b["upper"], ydom, bottom, top, yscale) * s),
                                    (b["geometry"]["cx"] * s, cm.project(b["lower"], ydom, bottom, top, yscale) * s),
                                    (a["geometry"]["cx"] * s, cm.project(a["lower"], ydom, bottom, top, yscale) * s)]
                            d.polygon(poly, fill=_alpha(tuple(int(c * 0.25 + 255 * 0.75) for c in col), op))
                for a, b in zip(pts, pts[1:]):
                    if a["value"] is None or b["value"] is None:
                        continue
                    op = min(a["opacity"], b["opacity"])
                    if op > 0.001:
                        d.line([(a["geometry"]["cx"] * s, a["geometry"]["cy"] * s),
                                (b["geometry"]["cx"] * s, b["geometry"]["cy"] * s)], fill=_alpha(col, op), width=int(2.5 * s))
            for p in pts:
                g = p["geometry"]
                if p["value"] is not None and p["opacity"] > 0.001:
                    r = (5 if ch["type"] == "point" else 2.5) * s
                    if p["lower"] is not None and p["interval_opacity"] > 0.001 and ch["type"] == "point":
                        yl = cm.project(p["lower"], ydom, bottom, top, yscale) * s
                        yu = cm.project(p["upper"], ydom, bottom, top, yscale) * s
                        d.line([(g["cx"] * s, yl), (g["cx"] * s, yu)], fill=_alpha(INTERVAL, p["interval_opacity"]), width=s)
                    d.ellipse([g["cx"] * s - r, g["cy"] * s - r, g["cx"] * s + r, g["cy"] * s + r], fill=_alpha(col, p["opacity"]))
                if p["missing"] and p["missing_opacity"] > 0.001:
                    r = 4 * s
                    cx, cy = g["cx"] * s, base_px - 6 * s
                    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=_alpha(MISSING, p["missing_opacity"]), width=s)
    hrule(base_px / s, AXIS, 1.0)
    # state labels: before fades to after with the value stage
    lb, la = model.meta["before"].get("label"), model.meta["after"].get("label")
    if lb or la:
        p = state.get("value_progress", 0.0)
        if lb:
            _text(img, d, (right * s, (top - 12) * s), lb, INK, normal, "rb", 1 - p if la else 1.0)
        if la:
            _text(img, d, (right * s, (top - 12) * s), la, INK, normal, "rb", p)
    if ch.get("title"):
        _text(img, d, (left * s, (top - 12) * s), ch["title"], INK, normal, "lb", 1.0)
    if model.interval:
        kb = model.changes["interval"]["before"]
        ka = model.changes["interval"]["after"]
        pu = state.get("interval_label_progress", 1.0)
        for info, op in ((kb, 1 - pu), (ka, pu)):
            if info["present"] and info["kind"] and op > 0.01:
                lvl = f"{round(info['level'] * 100):g}% " if info.get("level") else ""
                _text(img, d, (left * s, (bottom + 26) * s), f"{lvl}{info['kind']} interval", AXIS, small, "lt", op)
    if s != 1:
        from PIL import Image as _I
        img = img.resize((W, H), _I.Resampling.LANCZOS)
    return img


def _decorate(model, schedule, state):
    by = {x["id"]: x for x in schedule}
    t = state["t"]
    if "values" in by:
        v = by["values"]
        state["value_progress"] = 0.0 if t < v["start"] else 1.0 if t >= v["end"] else (t - v["start"]) / max(v["end"] - v["start"], 1e-9)
    else:
        state["value_progress"] = 1.0 if t > 0 else 0.0
    if "uncertainty" in by:
        u = by["uncertainty"]
        state["interval_label_progress"] = 0.0 if t < u["start"] else 1.0 if t >= u["end"] else (t - u["start"]) / max(u["end"] - u["start"], 1e-9)
    return state


def _frame_record(model, state, scale_note):
    marks = []
    for mk in state["marks"]:
        rec = {"key": mk["key"], "value": mk["value"] if mk["opacity"] > 1e-3 else None, "missing": mk["missing"],
               "opacity": mk["opacity"], "missing_opacity": mk["missing_opacity"], "label_opacity": mk["label_opacity"],
               "lower": mk["lower"], "upper": mk["upper"], "interval_opacity": mk["interval_opacity"]}
        if mk.get("geometry"):
            rec["geometry"] = {k: round(v, 4) for k, v in mk["geometry"].items()}
        if mk.get("x_value") is not None:
            rec["x_value"] = mk["x_value"]
        marks.append(rec)
    return {"t": state["t"], "y_domain": state["y_domain"], "x_domain": state["x_domain"],
            "active_stages": state["active_stages"], "marks": marks}


def render(spec, fps=30.0, plan=None, scale=2):
    model, report = make_plan(spec, fps=max(fps, 60.0)) if plan is None else (cm.load(spec), plan)
    if plan is not None:
        cm.prepare_layouts(model)
    schedule = report["schedule"]
    total = report["total"]
    n = max(1, int(round(total * fps)) + 1)
    times = [min(i / fps, total) for i in range(n)]
    if times[-1] < total - 1e-9:
        times.append(total)
    states = [_decorate(model, schedule, cm.frame_state(model, schedule, t)) for t in times]
    return model, report, states


def _sheet(model, schedule, report, scale):
    from PIL import Image, ImageDraw
    marks = {0.0, report["total"]}
    for s in schedule:
        marks.add(s["start"])
        marks.add(s["end"])
    times = sorted(round(t, 6) for t in marks)
    cells = []
    for t in times:
        st = _decorate(model, schedule, cm.frame_state(model, schedule, t))
        img = draw_frame(model, st, scale)
        active = [s["id"] for s in schedule if s["start"] <= t < s["end"]]
        ended = [s["id"] for s in schedule if abs(s["end"] - t) < 1e-9]
        if active:
            caption = "in " + ", ".join(active)
        elif ended:
            caption = "after " + ", ".join(ended)
        else:
            caption = "settled" if t >= report["total"] - 1e-9 and t > 0 else "start"
        cells.append((img, f"t={t:.2f}s  {caption}"))
    cw = min(model.width, 400)
    ratio = cw / model.width
    chh = int(model.height * ratio)
    cols = min(4, len(cells))
    rows = math.ceil(len(cells) / cols)
    sheet = Image.new("RGB", (cols * (cw + 12) + 12, rows * (chh + 34) + 12), (246, 248, 250))
    dr = ImageDraw.Draw(sheet)
    font = _font(12)
    for i, (img, cap) in enumerate(cells):
        x, y = 12 + (i % cols) * (cw + 12), 12 + (i // cols) * (chh + 34)
        sheet.paste(img.resize((cw, chh), Image.Resampling.LANCZOS), (x, y))
        dr.text((x, y + chh + 6), cap, fill=INK, font=font)
    return sheet


def _video(frames_dir, fps, out, force):
    try:
        import imageio_ffmpeg
    except ImportError:
        return finding("WARN", "video-not-run", "NOT RUN: imageio-ffmpeg is not installed; frames were written instead")
    target = Path(out).resolve()
    if target.exists() and not force:
        raise FileExistsError(f"output exists: {target}; pass --force to replace it")
    exe = imageio_ffmpeg.get_ffmpeg_exe()
    cmd = [exe, "-y", "-loglevel", "error", "-framerate", f"{fps:g}", "-i", str(Path(frames_dir) / "frame_%05d.png"),
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2", str(target)]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        return finding("FAIL", "video-failed", f"ffmpeg failed: {r.stderr[-400:]}")
    return finding("PASS", "video-written", f"wrote {target} with {exe}", path=str(target))


def _self_test():
    import numpy as np
    spec = {"chart": {"type": "bar", "key": "id", "y": {"field": "v"}, "labels": True, "format": {"integer": True},
                      "comparison": "ghost", "interval": {"lower": "lo", "upper": "hi", "kind": "confidence", "level": 0.9},
                      "width": 320, "height": 200},
            "before": {"label": "2023", "rows": [{"id": "a", "v": 10, "lo": 8, "hi": 12}, {"id": "b", "v": 20, "lo": 17, "hi": 23},
                                                {"id": "c", "v": 30, "lo": 26, "hi": 34}]},
            "after": {"label": "2024", "rows": [{"id": "a", "v": 55, "lo": 50, "hi": 60}, {"id": "b", "v": None, "missing": "suppressed"},
                                               {"id": "d", "v": 15, "lo": 12, "hi": 18}]}}
    model, report, states = render(spec, fps=20, scale=1)
    assert report["status"] in ("PASS", "WARN"), report["findings"]
    last = {m["key"]: m for m in states[-1]["marks"]}
    assert last["a"]["value"] == 55 and last["b"]["value"] is None and last["b"]["missing"] == "suppressed"
    assert last["c"]["opacity"] == 0 and last["d"]["opacity"] == 1
    # the suppressed bar never shows a value below its last known one on the way out
    seen_b = [m["value"] for st in states for m in st["marks"] if m["key"] == "b" and m["value"] is not None and m["opacity"] > 0]
    assert min(seen_b) == 20, seen_b
    img = draw_frame(model, states[-1], scale=1)
    arr = np.asarray(img)
    assert img.size == (320, 200)
    blue = np.all(np.abs(arr.astype(int) - np.array(hex_rgb(MARK))) <= 2, axis=2)
    assert blue.sum() > 500, "bars must be drawn in the mark colour"
    first = np.asarray(draw_frame(model, states[0], scale=1))
    assert not np.array_equal(first, arr), "the first and last frames must differ"
    # a merge and a split: the parts' labels and the whole's label take turns, never sharing a frame
    ms = {"chart": {"type": "bar", "key": "r", "y": {"field": "n"}, "labels": True, "format": {"integer": True},
                    "width": 320, "height": 200},
          "before": {"rows": [{"r": "N", "n": 14}, {"r": "S", "n": 9}, {"r": "E", "n": 22}]},
          "after": {"rows": [{"r": "N+S", "n": 25}, {"r": "E1", "n": 12}, {"r": "E2", "n": 13}]},
          "mapping": [{"kind": "merge", "sources": ["N", "S"], "target": "N+S"},
                      {"kind": "split", "source": "E", "targets": ["E1", "E2"]}]}
    _, ms_report, ms_states = render(ms, fps=30, scale=1)
    assert ms_report["status"] in ("PASS", "WARN"), ms_report["findings"]
    for st in ms_states:
        lab = {m["key"]: m["label_opacity"] for m in st["marks"]}
        assert not (max(lab["N"], lab["S"]) > 0.001 and lab["N+S"] > 0.001), f"merge labels overlap at t={st['t']}"
        assert not (lab["E"] > 0.001 and max(lab["E1"], lab["E2"]) > 0.001), f"split labels overlap at t={st['t']}"
    fin = {m["key"]: m for m in ms_states[-1]["marks"]}
    assert fin["N+S"]["label_opacity"] == 1 and fin["N"]["label_opacity"] == 0 and fin["E2"]["value"] == 13
    # text opacity is honoured (Pillow's own text fill ignores alpha)
    from PIL import Image, ImageDraw
    probe = Image.new("RGB", (80, 30), BG)
    pd = ImageDraw.Draw(probe, "RGBA")
    _text(probe, pd, (40, 15), "WWW", (0, 0, 0), _font(20), "mm", 0.5)
    darkest = int(np.asarray(probe).min())
    assert 110 <= darkest <= 145, f"half-opacity black text should reach about 128, got {darkest}"
    _text(probe, pd, (40, 15), "WWW", (0, 0, 0), _font(20), "mm", 0.0)
    tmp = Path(tempfile.mkdtemp(prefix="ctr_"))
    try:
        sheet = _sheet(model, report["schedule"], report, 1)
        assert sheet.size[0] > 320
        out = prepare_dir(tmp / "frames")
        save_png(img, out / "frame_00000.png")
        try:
            save_png(img, out / "frame_00000.png")
            raise AssertionError("overwrite must be refused")
        except FileExistsError:
            pass
        try:
            prepare_dir(tmp / "frames")
            raise AssertionError("a folder with frames must not be reused without --force")
        except FileExistsError:
            pass
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return {"tool": "chart_transition_render", "status": "PASS", "frames": len(states),
            "stages": [s["id"] for s in report["schedule"]], "also_checked": "merge and split labels never share a frame"}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("spec", nargs="?", help="chart-transition JSON")
    parser.add_argument("--plan", help="use the schedule from this transition_plan.py output instead of planning")
    parser.add_argument("--frames-dir", help="write frame_00000.png ... here")
    parser.add_argument("--sheet", help="write a contact sheet of stage boundaries")
    parser.add_argument("--final", help="write the settled last frame")
    parser.add_argument("--report", help="write the plan and per-frame values")
    parser.add_argument("--video", help="encode the frames to H.264 MP4 (needs --frames-dir and imageio-ffmpeg)")
    parser.add_argument("--fps", type=float, default=30.0)
    parser.add_argument("--scale", type=int, default=2, choices=(1, 2, 3, 4), help="supersampling factor (default 2)")
    parser.add_argument("--force", action="store_true", help="replace existing outputs")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        emit_json(_self_test())
        return 0
    if not args.spec:
        parser.error("give a spec or --self-test")
    if not any((args.frames_dir, args.sheet, args.final, args.report)):
        parser.error("choose at least one output: --frames-dir, --sheet, --final or --report")
    spec = load_json(args.spec)
    require_valid(spec, "chart-transition.schema.json")
    plan = load_json(args.plan) if args.plan else None
    model, report, states = render(spec, args.fps, plan, args.scale)
    findings = list(report["findings"])
    outputs = {}
    if args.frames_dir:
        folder = prepare_dir(args.frames_dir, args.force)
        for i, st in enumerate(states):
            save_png(draw_frame(model, st, args.scale), folder / f"frame_{i:05d}.png")
        outputs["frames_dir"], outputs["frames"] = str(folder), len(states)
        if args.video:
            findings.append(_video(folder, args.fps, args.video, args.force))
    elif args.video:
        parser.error("--video needs --frames-dir")
    if args.sheet:
        outputs["sheet"] = save_png(_sheet(model, report["schedule"], report, args.scale), args.sheet, args.force, [args.spec])
    if args.final:
        outputs["final"] = save_png(draw_frame(model, states[-1], args.scale), args.final, args.force, [args.spec])
    summary = {"tool": "chart_transition_render", "status": overall(findings), "chart": model.chart["type"],
               "fps": args.fps, "total": report["total"], "schedule": report["schedule"], "changes": report["changes"],
               "findings": findings, "outputs": outputs,
               "canvas": {"width": model.width, "height": model.height, "plot": list(model.plot),
                          "y_scale": model.chart["y"]["scale"], "x_scale": model.chart["x"]["scale"],
                          "mark_colour": model.chart.get("colour", MARK), "colours": model.chart.get("colours", {})}}
    if args.report:
        full = {**summary, "frames": [_frame_record(model, st, None) for st in states]}
        outputs["report"] = write_text(args.report, __import__("json").dumps(full, indent=1) + "\n", args.force, [args.spec])
    emit_json(summary)
    return 1 if summary["status"] == "FAIL" else 0


if __name__ == "__main__":
    run_cli(main)

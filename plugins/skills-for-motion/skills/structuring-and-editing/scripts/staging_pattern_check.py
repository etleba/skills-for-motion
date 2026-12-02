#!/usr/bin/env python3
"""Compare thumbnail frames together to expose repeated staging and unintended focal patterns that a
full-screen, one-at-a-time review hides.

For every frame it measures a coarse value layout (the picture reduced to a small grid of tones) and a focal
point (the centre of mass of local contrast, a stand-in for where the eye is drawn). It then reports runs of
consecutive frames with almost the same layout, the same layout recurring far apart, the eye travelling a long
way between neighbours, the same screen spot holding the focus shot after shot, and how many frames put their
focus in the middle third. With --sheet it writes the thumbnails side by side with each focal point marked and
repeated runs outlined, so the pattern can be seen as well as counted.

Layout similarity is the correlation of the tone grids; the focal point is a contrast centroid, not a model of
attention. Both are leads for review at sequence speed. Thresholds are the caller's. Exit 0 for PASS or WARN,
1 for FAIL, 2 for unusable input. Needs numpy and Pillow.
"""
from __future__ import annotations

import argparse
import json
import math
import tempfile
from pathlib import Path

from _narrative_io import InputError, emit, exit_code, finding, guard_output, main_guard, status_of, write_bytes_atomic

TOOL = "staging_pattern_check"
EXT = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}


def libs():
    try:
        import numpy as np
        from PIL import Image
        return np, Image
    except Exception as exc:
        raise InputError("this tool needs numpy and Pillow (NOT RUN without them)") from exc


def measure(im, grid=(16, 9), work=160):
    np, Image = libs()
    g = im.convert("L")
    w, h = g.size
    s = work / max(w, h)
    g = g.resize((max(8, round(w * s)), max(8, round(h * s))), Image.LANCZOS)
    a = np.asarray(g, dtype=np.float64)
    gy, gx = np.gradient(a)
    mag = np.hypot(gx, gy)
    total = mag.sum()
    if total <= 1e-9:
        cy, cx = a.shape[0] / 2.0, a.shape[1] / 2.0
        py, px = cy, cx
        flat = True
    else:
        ys, xs = np.mgrid[0:a.shape[0], 0:a.shape[1]]
        cy, cx = float((mag * ys).sum() / total), float((mag * xs).sum() / total)
        # The focal point is the strongest smoothed contrast, not the mean: a frame with two separate subjects
        # has its mean between them, where nothing is.
        sigma = max(2.0, 0.05 * max(a.shape))
        r = np.arange(-int(3 * sigma), int(3 * sigma) + 1)
        k = np.exp(-(r ** 2) / (2 * sigma ** 2))
        k /= k.sum()
        sm = np.apply_along_axis(lambda v: np.convolve(v, k, mode="same"), 0, mag)
        sm = np.apply_along_axis(lambda v: np.convolve(v, k, mode="same"), 1, sm)
        py, px = np.unravel_index(int(np.argmax(sm)), sm.shape)
        flat = False
    # A light blur of about half a grid cell keeps a small shift of the same composition from reading as a new layout.
    from PIL import ImageFilter
    base = im.convert("L")
    base = base.filter(ImageFilter.GaussianBlur(radius=max(1.0, base.width / grid[0] * 0.5)))
    layout = np.asarray(base.resize(grid, Image.BOX), dtype=np.float64).ravel()
    return {"focal": ((px + 0.5) / a.shape[1], (py + 0.5) / a.shape[0]), "centroid": (cx / a.shape[1], cy / a.shape[0]), "layout": layout, "mean": float(a.mean()) / 255.0, "contrast": float(a.std()) / 255.0, "flat": flat}


def corr(a, b) -> float:
    np, _ = libs()
    da, db = a - a.mean(), b - b.mean()
    na, nb = float(np.linalg.norm(da)), float(np.linalg.norm(db))
    if na < 1e-9 and nb < 1e-9:
        return 1.0
    if na < 1e-9 or nb < 1e-9:
        return 0.0
    return float(da @ db / (na * nb))


def analyse(images, names, params) -> dict:
    np, _ = libs()
    n = len(images)
    if n < 2:
        raise InputError("need at least two frames to compare")
    ms = [measure(im) for im in images]
    repeat_corr = float(params.get("repeat_corr", 0.9))
    run_len = int(params.get("run_len", 3))
    jump = float(params.get("jump", 0.35))
    focal_eps = float(params.get("focal_eps", 0.08))
    findings: list[dict] = []
    consec = [corr(ms[i]["layout"], ms[i + 1]["layout"]) for i in range(n - 1)]
    runs, start = [], 0
    for i in range(1, n + 1):
        if i == n or consec[i - 1] < repeat_corr:
            if i - start >= run_len:
                runs.append((start, i - 1))
            start = i
    for a, b in runs:
        findings.append(finding("WARN", "repeated-staging", f"frames {a + 1} to {b + 1} ({names[a]} to {names[b]}) share almost the same tonal layout (each neighbour pair correlates at {repeat_corr} or more)",
                                "Vary the framing, scale, angle or tonal arrangement across the run, or confirm the sameness is the rhythm you want."))
    far = []
    for i in range(n):
        for j in range(i + 2, n):
            c = corr(ms[i]["layout"], ms[j]["layout"])
            if c >= repeat_corr and not any(a <= i and j <= b for a, b in runs):
                far.append({"a": names[i], "b": names[j], "correlation": round(c, 3), "apart": j - i})
    far.sort(key=lambda x: -x["correlation"])
    if far:
        findings.append(finding("WARN", "layout-recurs", f"{len(far)} pair(s) of non-adjacent frames share a layout, for example {far[0]['a']} and {far[0]['b']} ({far[0]['correlation']})",
                                "If the return is a deliberate rhyme, keep it; otherwise change one of them."))
    dist = lambda p, q: math.hypot(p[0] - q[0], p[1] - q[1])
    travel = [dist(ms[i]["focal"], ms[i + 1]["focal"]) for i in range(n - 1)]
    big = [i for i, t in enumerate(travel) if t > jump and not ms[i]["flat"] and not ms[i + 1]["flat"]]
    for i in big:
        findings.append(finding("WARN", "long-eye-jump", f"the focus moves {travel[i]:.2f} of the frame between {names[i]} and {names[i + 1]} (flag above {jump})",
                                "Check the cut for a deliberate surprise; otherwise bring the next focal point closer to where the eye already is."))
    holds, st = [], 0
    for i in range(1, n + 1):
        if i == n or travel[i - 1] > focal_eps:
            if i - st >= run_len:
                holds.append((st, i - 1))
            st = i
    for a, b in holds:
        c = ms[a]["focal"]
        findings.append(finding("WARN", "focus-stays-put", f"frames {a + 1} to {b + 1} keep the focus near ({c[0]:.2f}, {c[1]:.2f}) shot after shot",
                                "A fixed focal spot can be a signature or an accident; vary it, or settle it as the grammar."))
    mid = sum(1 for m in ms if 1 / 3 <= m["focal"][0] <= 2 / 3 and 1 / 3 <= m["focal"][1] <= 2 / 3 and not m["flat"])
    if n >= 4 and mid / n > float(params.get("centre_share", 0.8)):
        findings.append(finding("WARN", "everything-centred", f"{mid} of {n} frames put the focus in the middle ninth", "Use the rest of the frame, or confirm a centred grammar."))
    flat = [names[i] for i, m in enumerate(ms) if m["flat"]]
    if flat:
        findings.append(finding("WARN", "no-contrast", f"{', '.join(flat)} have no local contrast, so no focal point can be measured", "Check that the frames are not blank or exported at the wrong size."))
    rows = [{"n": i + 1, "frame": names[i], "focal": [round(m["focal"][0], 3), round(m["focal"][1], 3)], "contrast_centroid": [round(m["centroid"][0], 3), round(m["centroid"][1], 3)], "mean_tone": round(m["mean"], 3), "contrast": round(m["contrast"], 3),
             "layout_corr_with_next": round(consec[i], 3) if i < n - 1 else None, "eye_travel_to_next": round(travel[i], 3) if i < n - 1 else None} for i, m in enumerate(ms)]
    return {"tool": TOOL, "status": status_of(findings), "frames": n, "rows": rows, "repeated_runs": [{"from": names[a], "to": names[b]} for a, b in runs],
            "recurring_layouts": far[:12], "focus_holds": [{"from": names[a], "to": names[b]} for a, b in holds],
            "parameters": {"repeat_corr": repeat_corr, "run_len": run_len, "jump": jump, "focal_eps": focal_eps}, "findings": findings,
            "interpretation_boundary": "Layout correlation and contrast centroids locate patterns worth looking at. Whether a pattern is a fault is decided by watching the sequence at speed."}, ms, runs, holds


def contact(images, names, ms, runs, holds, cell=(256, 144)):
    np, Image = libs()
    from PIL import ImageDraw
    n = len(images)
    sheet = Image.new("RGB", (n * (cell[0] + 8) + 8, cell[1] + 44), (240, 240, 240))
    d = ImageDraw.Draw(sheet)
    in_run = {i for a, b in runs for i in range(a, b + 1)}
    in_hold = {i for a, b in holds for i in range(a, b + 1)}
    for i, im in enumerate(images):
        t = im.convert("RGB")
        t.thumbnail(cell, Image.LANCZOS)
        x = 8 + i * (cell[0] + 8)
        y = 8 + (cell[1] - t.height) // 2
        sheet.paste(t, (x + (cell[0] - t.width) // 2, y))
        fx, fy = ms[i]["focal"]
        cx, cy = x + (cell[0] - t.width) // 2 + fx * t.width, y + fy * t.height
        d.line((cx - 8, cy, cx + 8, cy), fill=(255, 0, 80), width=2)
        d.line((cx, cy - 8, cx, cy + 8), fill=(255, 0, 80), width=2)
        if i in in_run:
            d.rectangle((x - 3, 5, x + cell[0] + 3, cell[1] + 11), outline=(230, 150, 0), width=3)
        if i in in_hold:
            d.rectangle((x - 1, 7, x + cell[0] + 1, cell[1] + 9), outline=(0, 120, 255), width=2)
        d.text((x, cell[1] + 18), f"{i + 1:02d} {names[i][:28]}", fill=(20, 20, 20))
    d.text((8, cell[1] + 32), "red cross: focal point   orange: repeated layout run   blue: focus stays put", fill=(60, 60, 60))
    return sheet


def self_test() -> int:
    np, Image = libs()
    from PIL import ImageDraw
    def frame(cx, cy, bg=230, size=(160, 90), r=10):
        im = Image.new("L", size, bg)
        ImageDraw.Draw(im).ellipse((cx - r, cy - r, cx + r, cy + r), fill=20)
        return im.convert("RGB")
    imgs = [frame(40, 45), frame(42, 46), frame(41, 44), frame(120, 20), frame(30, 70), frame(125, 22)]
    names = [f"f{i + 1}" for i in range(6)]
    rep, ms, runs, holds = analyse(imgs, names, {"repeat_corr": 0.85})  # a 5 px shift of a 20 px dot correlates at 0.89
    codes = {f["code"] for f in rep["findings"]}
    assert rep["repeated_runs"] == [{"from": "f1", "to": "f3"}], rep["repeated_runs"]
    assert "repeated-staging" in codes and "focus-stays-put" in codes and "long-eye-jump" in codes, codes
    assert any(p["a"] == "f4" and p["b"] == "f6" for p in rep["recurring_layouts"]), rep["recurring_layouts"]
    # the focal point sits on the dot to within a few percent of the frame
    fx, fy = ms[3]["focal"]
    assert abs(fx - 120 / 160) < 0.06 and abs(fy - 20 / 90) < 0.08, ms[3]["focal"]
    varied = [frame(30, 20), frame(120, 70), frame(60, 45, r=25), frame(140, 15), frame(20, 75)]
    assert not [f for f in analyse(varied, [f"v{i}" for i in range(5)], {"jump": 0.9})[0]["findings"] if f["code"] in ("repeated-staging", "focus-stays-put")]
    blank = analyse([Image.new("RGB", (160, 90), 128)] * 2, ["b1", "b2"], {})[0]
    assert "no-contrast" in {f["code"] for f in blank["findings"]}
    d = Path(tempfile.mkdtemp(prefix="stage_"))
    try:
        sheet = contact(imgs, names, ms, runs, holds)
        assert sheet.height > 140 and sheet.width > 6 * 250
    finally:
        import shutil
        shutil.rmtree(d, ignore_errors=True)
    print(json.dumps({"tool": TOOL, "status": "PASS", "checked": ["repeated layout run", "recurring layout far apart", "focal point on a known dot", "long eye jump", "focus stays put", "varied set is quiet", "blank frames", "contact sheet"]}))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input_dir", nargs="?", help="folder of thumbnail frames, compared in file-name order")
    ap.add_argument("--pattern", default=None, help="glob inside the folder (default: all common image types)")
    ap.add_argument("--repeat-corr", type=float, default=0.9, help="layout correlation at or above which two frames count as the same staging (default 0.9)")
    ap.add_argument("--run-len", type=int, default=3, help="shortest run of similar neighbours to report (default 3)")
    ap.add_argument("--jump", type=float, default=0.35, help="flag a focal move longer than this fraction of the frame (default 0.35)")
    ap.add_argument("--focal-eps", type=float, default=0.08, help="focal points closer than this count as the same place (default 0.08)")
    ap.add_argument("--sheet", help="write a side-by-side sheet with focal points and runs marked (PNG)")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace --output / --sheet if they exist")
    ap.add_argument("--self-test", action="store_true", help="run the embedded fixtures")
    a = ap.parse_args()
    if a.self_test:
        return main_guard(self_test)
    if not a.input_dir:
        ap.error("input_dir is required unless --self-test is used")

    def run() -> int:
        np, Image = libs()
        d = Path(a.input_dir)
        files = sorted(d.glob(a.pattern)) if a.pattern else sorted(f for f in d.iterdir() if f.suffix.lower() in EXT)
        if len(files) < 2:
            raise InputError("need at least two frames")
        sheet_path = guard_output(a.sheet, a.force, [str(f) for f in files]) if a.sheet else None
        imgs = []
        for f in files:
            with Image.open(f) as im:
                imgs.append(im.convert("RGB"))
        params = {"repeat_corr": a.repeat_corr, "run_len": a.run_len, "jump": a.jump, "focal_eps": a.focal_eps}
        rep, ms, runs, holds = analyse(imgs, [f.stem for f in files], params)
        if sheet_path:
            sh = contact(imgs, [f.stem for f in files], ms, runs, holds)
            import io
            buf = io.BytesIO()
            sh.save(buf, format="PNG")
            write_bytes_atomic(sheet_path, buf.getvalue())
            rep["sheet"] = str(sheet_path)
        emit(rep, a.output, a.force, [str(f) for f in files])
        return exit_code(rep)

    return main_guard(run)


if __name__ == "__main__":
    raise SystemExit(main())

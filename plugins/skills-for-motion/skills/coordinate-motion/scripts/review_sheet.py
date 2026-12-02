#!/usr/bin/env python3
"""Make a review sheet from a render or from supplied footage: exact frames laid out in a grid, each
labelled with frame number, timecode at the media's exact rate, seconds and what it is. The sheet is how
a review sees the delivered pixels rather than the project file.

Choose the frames one way (they can be combined):
  --at 0 12 4.5s 00:00:02:10 ...   frames, seconds (with s or a decimal point) or SMPTE timecode
                                   (HH:MM:SS;FF is drop-frame)
  --count N                        N frames spread evenly from first to last
  --every N                        every Nth frame
  --lock lock.json                 each locked event (same lock file as cut_detect.py), labelled by id
  --cuts                           both sides of every cut found in the pixels: the last frame of the
                                   outgoing shot and the first of the incoming, side by side
  --cuts-from cuts.json            the same, from a cut_detect.py report already made

--view-width W renders each tile at the width the piece will actually be seen at (a phone feed is about
390 px wide), so judgement happens at real size; otherwise tiles are at most 480 px wide. --safe 0.9
draws a box at that fraction of the frame (title-safe) on every tile. --frames-dir DIR also writes each
chosen frame at full size as a PNG for close inspection.

Writes the sheet PNG and an index JSON beside it (same name, .json) listing each tile's frame,
timecode, label and grid cell.

Usage:
  review_sheet.py MEDIA --output sheet.png [--at ...] [--count N] [--every N] [--lock F] [--cuts]
                  [--cuts-from F] [--rate R] [--columns C] [--view-width W] [--safe F]
                  [--frames-dir DIR] [--force]
  review_sheet.py --self-test
Exit 0 when the sheet was made, 2 for unusable input. Needs Pillow; ffmpeg for video.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import _cm_core as core  # noqa: E402

TOOL = "review_sheet"


def choose(summary, rate, at=(), count=None, every=None, lock=None, cuts=None):
    """List of (frame, label, group) with group used to keep cut pairs on one row."""
    n = summary["frames"]
    picks = []
    for v in at or ():
        picks.append((core.parse_time(v, rate), f"at {v}", None))
    if count:
        if count == 1 or n == 1:
            picks.append((0, "first", None))
        else:
            for k in range(count):
                picks.append((round(k * (n - 1) / (count - 1)), f"{k + 1}/{count}", None))
    if every:
        picks += [(f, f"every {every}", None) for f in range(0, n, every)]
    if lock:
        offset = core.time_to_frame(lock.get("offset_s", 0), rate) if rate else 0
        for k, ev in enumerate(lock.get("events", [])):
            f = (int(ev["frame"]) if "frame" in ev else core.parse_time(f"{ev['time_s']}s", rate)) - offset
            picks.append((f, f"{ev.get('id', f'event-{k}')} ({ev.get('kind', 'cut')})", None))
    for k, c in enumerate(cuts or ()):
        f = int(c["frame"])
        picks.append((f - 1, f"cut {k + 1} out", f"cut{k}"))
        picks.append((f, f"cut {k + 1} in", f"cut{k}"))
    bad = [p for p in picks if not 0 <= p[0] < n]
    picks = [p for p in picks if 0 <= p[0] < n]
    return picks, bad


def layout(picks, columns):
    """Grid cells; a cut pair never splits across rows."""
    cells, r, c = [], 0, 0
    i = 0
    while i < len(picks):
        group = picks[i][2]
        span = 2 if group and i + 1 < len(picks) and picks[i + 1][2] == group else 1
        if c + span > columns:
            r, c = r + 1, 0
        for j in range(span):
            cells.append((r, c + j))
        c += span
        i += span
    return cells


def make_sheet(path, output, picks, rate, columns=4, view_width=None, safe=None, frames_dir=None, force=False):
    from PIL import Image, ImageDraw
    s = core.media_summary(path)
    tile_w = int(view_width) if view_width else min(480, s["width"])
    tile_h = max(1, round(s["height"] * tile_w / s["width"]))
    indices = [p[0] for p in picks]
    full = core.frames_at(path, indices)
    if len(full) != len(indices):
        raise RuntimeError(f"asked for {len(indices)} frames, decoded {len(full)}: the file's frame count and its "
                           "decoded frames disagree (run footage_probe.py)")
    cells = layout(picks, columns)
    rows = max(r for r, _ in cells) + 1
    cols = max(c for _, c in cells) + 1
    pad, label_h = 8, 40
    f_big, f_small = core.font(14), core.font(11)
    sheet = Image.new("RGB", (pad + cols * (tile_w + pad), pad + rows * (tile_h + label_h + pad)), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    tiles = []
    for (frame, label, group), im, (r, c) in zip(picks, full, cells):
        x = pad + c * (tile_w + pad)
        y = pad + r * (tile_h + label_h + pad)
        tile = im.resize((tile_w, tile_h), Image.LANCZOS) if im.size != (tile_w, tile_h) else im
        sheet.paste(tile, (x, y))
        if safe:
            mx, my = tile_w * (1 - safe) / 2, tile_h * (1 - safe) / 2
            draw.rectangle([x + mx, y + my, x + tile_w - mx, y + tile_h - my], outline=(255, 210, 0), width=1)
        tc = core.timecode(frame, rate) if rate else f"f{frame}"
        secs = f"{core.frame_to_time(frame, rate):.3f}s" if rate else ""
        draw.text((x, y + tile_h + 3), f"{tc}   f{frame}   {secs}", fill=(235, 235, 235), font=f_big)
        draw.text((x, y + tile_h + 21), label[:60], fill=(160, 200, 255), font=f_small)
        entry = {"frame": frame, "tc": tc, "time_s": round(core.frame_to_time(frame, rate), 4) if rate else None,
                 "label": label, "row": r, "column": c}
        if frames_dir:
            fp = Path(frames_dir) / f"f{frame:06d}.png"
            core.guard(fp, force, [path])
            fp.parent.mkdir(parents=True, exist_ok=True)
            im.save(fp)
            entry["full_frame"] = str(fp)
        tiles.append(entry)
    out = Path(output)
    core.guard(out, force, [path])
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    index = {"tool": TOOL, "media": str(path), "sheet": str(out), "rate": core.rate_label(rate),
             "media_size": [s["width"], s["height"]], "tile_size": [tile_w, tile_h],
             "view_width": view_width, "safe": safe, "tiles": tiles}
    core.write_text(out.with_suffix(".json"), json.dumps(index, indent=2) + "\n", force=force, inputs=[path])
    return index


def run(path, output, at=(), count=None, every=None, lock=None, cuts=False, cuts_from=None, rate=None,
        columns=4, view_width=None, safe=None, frames_dir=None, force=False):
    s = core.media_summary(path)
    rate = core.frac(rate) if rate else (s["rate"] or (core.frac(lock.get("rate")) if lock else core.frac(0)))
    cut_list = None
    if cuts_from:
        cut_list = json.loads(Path(cuts_from).read_text())["cuts"]
    elif cuts:
        import cut_detect
        cut_list = cut_detect.analyse(path, rate or None)["cuts"]
    if not (at or count or every or lock or cut_list is not None):
        count = 12
    picks, bad = choose(s, rate, at, count, every, lock, cut_list)
    findings = []
    if bad:
        findings.append(core.finding("WARN", "outside-media", f"{len(bad)} requested frame(s) fall outside the media's "
                                     f"{s['frames']} frames", frames=[b[0] for b in bad][:20]))
    if not picks:
        raise ValueError("no frames to show: every requested frame is outside the media" if bad else
                         "no frames chosen (and no cuts found)")
    index = make_sheet(path, output, picks, rate, columns, view_width, safe, frames_dir, force)
    findings.append(core.finding("PASS", "sheet-made", f"{len(picks)} frame(s) on {output}"))
    index.update({"findings": findings, "status": core.overall(findings)})
    return index


# ---------------------------------------------------------------- self-test
def self_test():
    import numpy as np
    from PIL import Image
    import cut_detect
    checks = []
    assert core.parse_time("00:00:01:05", "25") == 30
    assert core.parse_time("00:01:00;02", "30000/1001") == 1800
    assert core.timecode(core.parse_time("00:10:00;00", "30000/1001"), "30000/1001") == "00:10:00;00"
    assert core.parse_time("1.5s", "24") == 36 and core.parse_time("f7", None) == 7 and core.parse_time("2.0", "25") == 50
    checks.append("time parsing (frames, seconds, NDF and DF timecode round-trip)")
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        seq = t / "seq"
        cut_detect._synthetic(seq)
        rep = run(seq, t / "a.png", at=["0", "1.0s", "00:00:01:15"], rate="25", columns=3)
        assert [x["frame"] for x in rep["tiles"]] == [0, 25, 40], rep["tiles"]
        sheet = Image.open(t / "a.png")
        tw, th = rep["tile_size"]
        assert sheet.size == (8 + 3 * (tw + 8), 8 + (th + 40 + 8)), sheet.size
        tile = np.asarray(sheet.crop((8 + tw + 8, 8, 8 + 2 * tw + 8, 8 + th)).convert("L"), np.float64)
        src = np.asarray(Image.open(seq / "f_0025.png").convert("L").resize((tw, th)), np.float64)
        assert abs(tile.mean() - src.mean()) < 2, (tile.mean(), src.mean())
        assert json.loads((t / "a.json").read_text())["tiles"][2]["tc"] == "00:00:01:15"
        checks += ["frames at frames, seconds and timecode", "tile shows the right frame", "index JSON written"]
        rep = run(seq, t / "c.png", cuts=True, rate="25", columns=3)
        pairs = [(x["frame"], x["label"], x["row"], x["column"]) for x in rep["tiles"]]
        assert (19, "cut 1 out", 0, 0) in pairs and (20, "cut 1 in", 0, 1) in pairs, pairs
        assert all(c != 2 or not lbl.endswith("out") for _, lbl, _, c in pairs), "a cut pair split across rows"
        checks.append("cut pairs from pixels, never split across a row")
        try:
            run(seq, t / "a.png", count=4, rate="25")
            raise AssertionError("overwrite without --force must be refused")
        except ValueError:
            pass
        rep = run(seq, t / "a.png", count=4, rate="25", view_width=120, safe=0.9, frames_dir=t / "full", force=True)
        assert rep["tile_size"][0] == 120 and len(list((t / "full").glob("*.png"))) == 4
        checks += ["refuses to overwrite without --force", "view width, safe box and full frames"]
        ff = core.tool_path("ffmpeg")
        missing = core.missing_tools("ffmpeg", "ffprobe")
        if not missing:
            core.run([ff, "-v", "error", "-framerate", "30000/1001", "-i", str(seq / "f_%04d.png"), "-c:v", "libx264",
                      "-crf", "12", "-pix_fmt", "yuv420p", str(t / "v.mp4")])
            lock = {"rate": "30000/1001", "events": [{"id": "b", "frame": 21}, {"id": "late", "time_s": 1.5}]}
            rep = run(t / "v.mp4", t / "v.png", lock=lock, at=["00:00:01;10"])
            fr = {x["label"].split(" ")[0]: x for x in rep["tiles"]}
            assert fr["b"]["frame"] == 21 and fr["b"]["tc"] == "00:00:00;21", fr
            assert fr["late"]["frame"] == 45 and fr["at"]["frame"] == 40, fr
            v = np.asarray(core.frames_at(t / "v.mp4", [21])[0].convert("L"), np.float64).mean()
            p = np.asarray(Image.open(seq / "f_0021.png").convert("L"), np.float64).mean()
            assert abs(v - p) < 3, (v, p)
            checks.append("video at 30000/1001: lock events, drop-frame labels, exact frame decoded")
        else:
            checks.append(f"video path NOT RUN (no {' or '.join(missing)})")
    return {"tool": TOOL, "self_test": "PASS", "checks": checks}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("media", nargs="?")
    ap.add_argument("--output", help="sheet PNG path; the index JSON goes beside it")
    ap.add_argument("--at", nargs="+", default=[])
    ap.add_argument("--count", type=int)
    ap.add_argument("--every", type=int)
    ap.add_argument("--lock")
    ap.add_argument("--cuts", action="store_true")
    ap.add_argument("--cuts-from")
    ap.add_argument("--rate")
    ap.add_argument("--columns", type=int, default=4)
    ap.add_argument("--view-width", type=int)
    ap.add_argument("--safe", type=float)
    ap.add_argument("--frames-dir")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        core.emit(self_test())
        return 0
    if not a.media or not a.output:
        ap.error("give MEDIA and --output, or --self-test")
    try:
        lock = json.loads(Path(a.lock).read_text()) if a.lock else None
        rep = run(a.media, a.output, a.at, a.count, a.every, lock, a.cuts, a.cuts_from, a.rate, a.columns,
                  a.view_width, a.safe, a.frames_dir, a.force)
        core.emit(rep)
    except Exception as exc:
        core.emit(core.fail_report(TOOL, exc))
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

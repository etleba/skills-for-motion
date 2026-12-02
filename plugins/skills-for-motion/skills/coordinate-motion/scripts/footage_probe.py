#!/usr/bin/env python3
"""Inventory motion media before anyone judges it: video, audio, animated GIF/APNG/WebP, image
sequences and SVG, with exact frame rates, variable-frame-rate detection, colour tags and audio layout.

For each input it reports what the file really is, read from its own bytes (ffprobe for video and
audio, Pillow for images, the XML for SVG), and flags what changes how the project must treat it:
  - variable frame rate (timestamps that are not evenly spaced), which breaks frame-exact work;
  - frame rates that differ across the inventory, and rates that are approximations of an exact one;
  - odd dimensions under 4:2:0 chroma, non-square pixels, missing colour tags;
  - image sequences with numbering gaps, duplicate numbers or a size change part-way;
  - animated images: frame count, per-frame delays, loop count, alpha;
  - SVG: size, viewBox and whether it animates (SMIL elements or CSS keyframes).

Usage:
  footage_probe.py FILE_OR_FOLDER [...] [--md] [--output report.json or footage.md] [--force]
  footage_probe.py --self-test
Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input. Needs ffprobe for video and audio
(reported NOT RUN without it) and Pillow for images.
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import _cm_core as core  # noqa: E402

TOOL = "footage_probe"


def probe_video_or_audio(path):
    info = core.ffprobe(path)
    fmt = info.get("format", {})
    item = {"path": str(path), "container": fmt.get("format_name"), "bytes": int(fmt.get("size") or 0),
            "duration_s": round(float(fmt.get("duration") or 0), 4), "tags": fmt.get("tags", {}).get("timecode")}
    findings = []
    v = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    audio = [s for s in info.get("streams", []) if s.get("codec_type") == "audio"]
    if v:
        r = core.frac(v.get("r_frame_rate"))
        a = core.frac(v.get("avg_frame_rate"))
        timing = core.video_timing(path)
        sar = v.get("sample_aspect_ratio") or "1:1"
        item["video"] = {
            "codec": v.get("codec_name"), "profile": v.get("profile"), "width": v.get("width"), "height": v.get("height"),
            "rate": core.rate_label(a or r), "rate_exact": f"{(a or r).numerator}/{(a or r).denominator}" if (a or r) else None,
            "frames": timing["frames"], "vfr": timing["vfr"], "pix_fmt": v.get("pix_fmt"), "sar": sar,
            "alpha": bool(v.get("pix_fmt") and re.search(r"(yuva|rgba|argb|bgra|abgr|gbrap|ya)", v["pix_fmt"])),
            "colour": {k: v.get(k) for k in ("color_range", "color_space", "color_transfer", "color_primaries")},
            "timecode": (v.get("tags") or {}).get("timecode") or item.pop("tags", None),
        }
        item.pop("tags", None)
        if timing["vfr"]:
            findings.append(core.finding("WARN", "variable-frame-rate", f"{path.name} has unevenly spaced timestamps "
                                         f"({timing['irregular_intervals']} irregular intervals): conform it to a constant rate "
                                         "before frame-exact work, and record the conversion", path=str(path)))
        if r and a and r != a and not timing["vfr"]:
            findings.append(core.finding("WARN", "rate-disagrees", f"{path.name}: nominal rate {core.rate_label(r)} but "
                                         f"average {core.rate_label(a)}", path=str(path)))
        if (v.get("pix_fmt") or "").startswith(("yuv420", "yuvj420", "nv12")) and (int(v.get("width", 0)) % 2 or int(v.get("height", 0)) % 2):
            findings.append(core.finding("WARN", "odd-dimensions", f"{path.name} is {v.get('width')}x{v.get('height')} "
                                         "under 4:2:0 chroma: many encoders and players reject or pad odd sizes", path=str(path)))
        if sar not in ("1:1", "0:1", "N/A"):
            findings.append(core.finding("WARN", "non-square-pixels", f"{path.name} has sample aspect {sar}: "
                                         "frame measurements need the display aspect", path=str(path)))
        if not any(item["video"]["colour"].values()):
            findings.append(core.finding("WARN", "no-colour-tags", f"{path.name} carries no colour tags: players "
                                         "will guess the matrix, range and transfer", path=str(path)))
        item["kind"] = "video"
    else:
        item["kind"] = "audio"
    item["audio"] = [{"codec": s.get("codec_name"), "channels": s.get("channels"), "layout": s.get("channel_layout"),
                      "sample_rate": s.get("sample_rate")} for s in audio]
    return item, findings


def probe_animated(path):
    from PIL import Image, ImageSequence
    with Image.open(path) as im:
        durs = [fr.info.get("duration", 0) or 0 for fr in ImageSequence.Iterator(im)]  # read while iterating
        frames = durs
        loop = im.info.get("loop")
        alpha = im.mode in ("RGBA", "LA", "PA") or "transparency" in im.info
        item = {"path": str(path), "kind": "animated", "format": im.format, "width": im.width, "height": im.height,
                "frames": len(frames), "durations_ms": durs, "duration_s": round(sum(durs) / 1000, 4),
                "loop": loop, "loop_meaning": "forever" if loop == 0 else (f"{loop} extra plays" if loop else "plays once"),
                "alpha": bool(alpha), "bytes": path.stat().st_size}
    findings = []
    if any(0 <= d < 20 for d in durs):
        findings.append(core.finding("WARN", "very-short-delay", f"{path.name}: frame delays under 20 ms (stored in 10 ms "
                                     "ticks in GIF) are slowed to about 100 ms by most browsers", path=str(path),
                                     frames=[i for i, d in enumerate(durs) if d < 20][:20]))
    return item, findings


def probe_sequence(folder):
    from PIL import Image
    files = core.image_sequence(folder)
    item = {"path": str(folder), "kind": "sequence", "frames": len(files)}
    findings = []
    if not files:
        return item, [core.finding("FAIL", "empty-sequence", f"{folder} holds no images", path=str(folder))]
    numbers = []
    for f in files:
        m = re.search(r"(\d+)(?=\.[^.]+$)", f.name)
        numbers.append(int(m.group(1)) if m else None)
    nums = [n for n in numbers if n is not None]
    if nums:
        dup = sorted({n for n in nums if nums.count(n) > 1})
        missing = sorted(set(range(min(nums), max(nums) + 1)) - set(nums))
        item.update({"first": min(nums), "last": max(nums), "missing": missing[:50], "duplicates": dup[:50]})
        if missing:
            findings.append(core.finding("FAIL", "sequence-gap", f"{len(missing)} frame numbers missing in {folder}",
                                         missing=missing[:20], path=str(folder)))
        if dup:
            findings.append(core.finding("FAIL", "duplicate-numbers", f"frame numbers claimed twice in {folder}",
                                         numbers=dup[:20], path=str(folder)))
    sizes, modes = {}, set()
    for f in files:
        with Image.open(f) as im:
            sizes.setdefault(im.size, []).append(f.name)
            modes.add(im.mode)
    first = Image.open(files[0])
    item.update({"width": first.width, "height": first.height, "modes": sorted(modes),
                 "alpha": any(m in ("RGBA", "LA", "PA", "I;16") and m != "I;16" for m in modes)})
    first.close()
    if len(sizes) > 1:
        findings.append(core.finding("FAIL", "size-changed", f"{folder} mixes frame sizes "
                                     f"{sorted(f'{w}x{h}' for w, h in sizes)}", path=str(folder)))
    return item, findings


def probe_svg(path):
    text = path.read_text(encoding="utf-8", errors="replace")
    root = re.search(r"<svg\b[^>]*>", text, re.S)
    attrs = dict(re.findall(r'(\w[\w:-]*)\s*=\s*"([^"]*)"', root.group(0))) if root else {}
    smil = sorted(set(re.findall(r"<(animate(?:Transform|Motion)?|set)\b", text)))
    durs = re.findall(r'\bdur\s*=\s*"([^"]+)"', text)
    item = {"path": str(path), "kind": "svg", "width": attrs.get("width"), "height": attrs.get("height"),
            "viewBox": attrs.get("viewBox"), "smil": smil, "css_keyframes": "@keyframes" in text,
            "script": "<script" in text, "durations": sorted(set(durs))[:20], "bytes": path.stat().st_size,
            "external_refs": sorted(set(re.findall(r'(?:href|src)\s*=\s*"(https?://[^"]+)"', text)))[:10]}
    findings = []
    if not root:
        findings.append(core.finding("FAIL", "not-svg", f"{path.name} has no <svg> root", path=str(path)))
    if item["external_refs"]:
        findings.append(core.finding("WARN", "external-references", f"{path.name} loads external resources, which "
                                     "image hosts such as GitHub's proxy block", path=str(path)))
    if item["script"]:
        findings.append(core.finding("WARN", "script-in-svg", f"{path.name} contains <script>: it will not run when "
                                     "the SVG is shown as an image", path=str(path)))
    return item, findings


def content_signature(path, item):
    """Decoded thumbnails of the first, middle and last frames, compared by distance so re-encodes still match."""
    import numpy as np
    try:
        n = int((item.get("video") or {}).get("frames") or item.get("frames") or 1)
        idx = sorted({0, n // 2, max(0, n - 1)})
        ims = core.frames_at(path, idx, width=32)
        if len(ims) != len(idx):
            return None
        vec = np.concatenate([np.asarray(im.convert("L").resize((32, 18)), dtype=np.float32).ravel() for im in ims])
        return {"frames": n, "vec": vec}
    except Exception:
        return None


def same_picture(a, b, tol=6.0):
    return abs(a["frames"] - b["frames"]) <= 1 and float(abs(a["vec"] - b["vec"]).mean()) <= tol


def file_hash(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def expand(paths):
    """A folder holding only still images is one image sequence; any other folder is opened up into its
    media files, and its sub-folders are examined the same way."""
    out = []
    for raw in paths:
        p = Path(raw)
        if not p.is_dir():
            out.append(p)
            continue
        entries = sorted(p.iterdir(), key=lambda x: core.natural_key(x.name))
        files = [e for e in entries if e.is_file() and not e.name.startswith(".")]
        stills = [e for e in files if e.suffix.lower() in core.IMAGE_EXT and core.media_kind(e) == "image"]
        if files and len(stills) == len(files) and len(stills) > 1:
            out.append(p)
            continue
        known = core.VIDEO_EXT | core.AUDIO_EXT | core.IMAGE_EXT | core.ANIM_EXT | {".svg"}
        out += [e for e in files if e.suffix.lower() in known]
        out += expand([e for e in entries if e.is_dir() and not e.name.startswith(".")])
    return out


def probe(paths):
    items, findings = [], []
    paths = expand(paths)
    for raw in paths:
        p = Path(raw)
        if not p.exists():
            findings.append(core.finding("FAIL", "missing", f"{p} does not exist", path=str(p)))
            continue
        kind = core.media_kind(p)
        try:
            if kind in ("video", "audio"):
                if not core.tool_path("ffprobe"):
                    findings.append(core.finding("NOT RUN", "no-ffprobe", f"{p.name}: ffprobe not found", path=str(p)))
                    continue
                item, f = probe_video_or_audio(p)
            elif kind == "animated":
                item, f = probe_animated(p)
            elif kind == "sequence":
                item, f = probe_sequence(p)
            elif kind == "svg":
                item, f = probe_svg(p)
            else:
                from PIL import Image
                with Image.open(p) as im:
                    item, f = {"path": str(p), "kind": "image", "width": im.width, "height": im.height, "mode": im.mode}, []
        except Exception as exc:  # an unreadable file is a finding, not a crash
            findings.append(core.finding("FAIL", "unreadable", f"{p.name}: {exc}", path=str(p)))
            continue
        if p.is_file():
            item["sha256"] = file_hash(p)
        if kind in ("video", "animated", "sequence") and (kind != "video" or item.get("video")):
            item["_sig"] = content_signature(p, item)
        items.append(item)
        findings.extend(f)
    by_hash = {}
    for i in items:
        if i.get("sha256"):
            by_hash.setdefault(i["sha256"], []).append(i["path"])
    same_files = [g for g in by_hash.values() if len(g) > 1]
    for g in same_files:
        findings.append(core.finding("WARN", "duplicate-file", f"{len(g)} inputs are the same file: "
                                     + ", ".join(Path(x).name for x in g), paths=g))
    sigs = [(i["path"], i.pop("_sig")) for i in items if i.get("_sig")]
    for k, (pa, sa) in enumerate(sigs):
        for pb, sb in sigs[k + 1:]:
            if same_picture(sa, sb) and not any({pa, pb} <= set(g) for g in same_files):
                findings.append(core.finding("WARN", "duplicate-content", f"{Path(pa).name} and {Path(pb).name} decode to "
                                             "the same picture (a re-encoded or re-sent copy)", paths=[pa, pb]))
    for i in items:
        i.pop("_sig", None)
    rates = sorted({i["video"]["rate_exact"] for i in items if i.get("kind") == "video" and i["video"].get("rate_exact")})
    if len(rates) > 1:
        findings.append(core.finding("WARN", "mixed-rates", f"the inventory mixes frame rates {rates}: choose the "
                                     "project timebase and conform the rest explicitly", rates=rates))
    if not findings:
        findings.append(core.finding("PASS", "inventory-clean", f"{len(items)} item(s) read; nothing that changes "
                                     "how they must be handled"))
    return {"tool": TOOL, "items": items, "findings": findings, "status": core.overall(findings)}


def to_markdown(report):
    rows = ["| File | Kind | Size | Rate | Frames | Duration | Notes |", "|---|---|---|---|---|---|---|"]
    for i in report["items"]:
        v = i.get("video", {})
        size = f"{v.get('width', i.get('width'))}x{v.get('height', i.get('height'))}" if (v or i.get("width")) else ""
        rate = v.get("rate", "")
        frames = v.get("frames", i.get("frames", ""))
        notes = []
        if v.get("vfr"):
            notes.append("VFR")
        if v.get("alpha") or i.get("alpha"):
            notes.append("alpha")
        if i.get("audio"):
            notes.append("audio " + ", ".join(f"{a['channels']}ch" for a in i["audio"]))
        if i.get("kind") == "svg":
            notes.append("animated" if i.get("smil") or i.get("css_keyframes") else "static")
        if i.get("kind") == "animated":
            notes.append(f"loop {i.get('loop_meaning')}")
        rows.append(f"| {Path(i['path']).name} | {i['kind']} | {size} | {rate} | {frames} | {i.get('duration_s', '')} | {', '.join(notes)} |")
    rows = [f"Overall: **{report['status']}**", ""] + rows
    issues = [f for f in report["findings"] if f["status"] != "PASS"]
    if issues:
        rows += ["", "Findings:", ""] + [f"- {f['status']} {f['code']}: {f['message']}" for f in issues]
    return "\n".join(rows) + "\n"


# ---------------------------------------------------------------- self-test
def self_test():
    import numpy as np
    from PIL import Image
    ff = core.tool_path("ffmpeg")
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        paths = []
        if ff and core.tool_path("ffprobe"):
            core.run([ff, "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25", "-f", "lavfi", "-i",
                      "sine=frequency=440:sample_rate=48000", "-t", "1", "-pix_fmt", "yuv420p", "-color_primaries", "bt709",
                      "-color_trc", "bt709", "-colorspace", "bt709", "-shortest", str(t / "cfr.mp4")])
            core.run([ff, "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=25", "-t", "2", "-vf",
                      "setpts='if(lt(N,20),N/25/TB,(20/25+(N-20)/12)/TB)'", "-fps_mode", "vfr", "-pix_fmt", "yuv420p",
                      str(t / "vfr.mp4")])
            core.run([ff, "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30000/1001", "-t", "0.5",
                      "-pix_fmt", "yuv420p", str(t / "ntsc.mov")])
            (t / "cfr_copy.mp4").write_bytes((t / "cfr.mp4").read_bytes())
            core.run([ff, "-v", "error", "-i", str(t / "cfr.mp4"), "-c:v", "libx264", "-crf", "30", "-an", str(t / "cfr_resent.mp4")])
            core.run([ff, "-v", "error", "-f", "lavfi", "-i", "smptebars=size=320x240:rate=25", "-t", "1", "-pix_fmt", "yuv420p",
                      str(t / "bars.mp4")])
            paths += [t / "cfr.mp4", t / "cfr_copy.mp4", t / "cfr_resent.mp4", t / "vfr.mp4", t / "ntsc.mov", t / "bars.mp4"]
        frames = [Image.fromarray((np.ones((40, 60, 3)) * i * 40).astype(np.uint8)) for i in range(4)]
        frames[0].save(t / "anim.gif", save_all=True, append_images=frames[1:], duration=[40, 10, 40, 40], loop=0)
        seq = t / "seq"
        seq.mkdir()
        for n in (1, 2, 4):
            frames[0].save(seq / f"shot_{n:04d}.png")
        (t / "mark.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="100" height="40" viewBox="0 0 100 40">'
                                    '<rect width="10" height="10"><animate attributeName="x" from="0" to="90" dur="1s"/></rect></svg>')
        paths += [t / "anim.gif", seq, t / "mark.svg"]
        rep = probe(paths)
        codes = {f["code"] for f in rep["findings"]}
        assert {"very-short-delay", "sequence-gap"} <= codes, codes
        svg = next(i for i in rep["items"] if i["kind"] == "svg")
        assert svg["smil"] == ["animate"], svg
        checks = ["browser delay clamp", "sequence gap", "svg animation"]
        if ff and core.tool_path("ffprobe"):
            assert "variable-frame-rate" in codes and "mixed-rates" in codes, codes
            cfr = next(i for i in rep["items"] if i["path"].endswith("cfr.mp4"))
            assert cfr["video"]["frames"] == 25 and not cfr["video"]["vfr"] and cfr["audio"][0]["channels"] == 1, cfr
            ntsc = next(i for i in rep["items"] if i["path"].endswith("ntsc.mov"))
            assert ntsc["video"]["rate_exact"] == "30000/1001", ntsc["video"]
            vfr_flags = [f for f in rep["findings"] if f["code"] == "variable-frame-rate"]
            assert all("vfr.mp4" in f["path"] for f in vfr_flags), vfr_flags
            dup = [f for f in rep["findings"] if f["code"] == "duplicate-file"]
            assert dup and len(dup[0]["paths"]) == 2, dup
            dupc = [f for f in rep["findings"] if f["code"] == "duplicate-content"]
            assert dupc and any(x.endswith("cfr_resent.mp4") for x in dupc[0]["paths"]), dupc
            assert not any(x.endswith("bars.mp4") for f in dupc for x in f["paths"]), dupc
            checks += ["constant rate counted exactly", "variable rate flagged", "exact 30000/1001", "mixed rates",
                       "same file twice", "re-encoded copy", "different clip of equal length not flagged"]
        else:
            checks.append(f"video checks NOT RUN (no {' or '.join(core.missing_tools('ffmpeg', 'ffprobe'))})")
        assert core.timecode(1800, "30000/1001") == "00:01:00;02" and core.timecode(17982, "30000/1001") == "00:10:00;00"
        assert core.timecode(90, 25) == "00:00:03:15"
        checks.append("drop-frame timecode")
    return {"tool": TOOL, "self_test": "PASS", "checks": checks}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("inputs", nargs="*")
    ap.add_argument("--md", action="store_true", help="print the inventory as a Markdown table instead of JSON")
    ap.add_argument("--output", help="also write what is printed (JSON, or Markdown with --md) here")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        core.emit(self_test())
        return 0
    if not a.inputs:
        ap.error("give at least one file or folder, or --self-test")
    try:
        rep = probe(a.inputs)
        if a.md:
            text = to_markdown(rep)
            print(text)
            if a.output:
                core.write_text(a.output, text if text.endswith("\n") else text + "\n", force=a.force, inputs=a.inputs)
        else:
            core.emit(rep, a.output, a.force, a.inputs)
    except Exception as exc:
        core.emit(core.fail_report(TOOL, exc))
        return 2
    return 1 if rep["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())

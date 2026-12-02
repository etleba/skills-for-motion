#!/usr/bin/env python3
"""Check delivered files against the project's delivery spec, reading each decoded file rather than
trusting the export settings. Every deliverable gets a row per requirement: PASS, WARN or FAIL with the
value found.

The spec is JSON (see assets/delivery-spec.example.json). Paths are relative to the spec file, or to
--base. Each deliverable may set any of:
  path                 file, or folder for an image sequence (required)
  container            list of accepted containers: mov, mp4, webm, mkv, gif, png (APNG), webp
  video_codec          list: h264, hevc, prores, qtrle, vp9, av1, png, gif, webp ...
  prores_profile       e.g. "4444", "4444 XQ", "HQ" (ffprobe's profile name)
  width, height        exact pixels
  rate                 exact frame rate, e.g. "25" or "30000/1001" (constant rate is also required)
  frames               exact frame count; or duration_s with duration_tolerance_frames (default 0)
  pix_fmt              list of accepted pixel formats
  alpha                true: an alpha channel that actually holds transparency; false: none
  max_bytes, max_bitrate_kbps
  audio                true or false (false: the file must carry no audio stream)
  audio_codec, sample_rate, channels
  loudness             {"preset": "ebu-r128"} or {"integrated": -14, "tolerance": 1, "true_peak": -1,
                       "max_short_term": ...}, measured by loudness.py
  colour               {"primaries": "bt709", "transfer": "bt709", "matrix": "bt709", "range": "tv"}
  loop                 GIF/APNG/WebP loop count: 0 means forever
  faststart            true: MP4/MOV index (moov) before the media data, so web players start at once
Unknown keys are reported, so a typo cannot silently switch a requirement off.

Usage:
  delivery_spec.py SPEC.json [--base DIR] [--only ID ...] [--md] [--output report.json] [--force]
  delivery_spec.py --self-test
Exit 0 for PASS or WARN, 1 for FAIL, 2 for an unusable spec. Needs ffprobe and Pillow; ffmpeg and numpy
for the alpha and loudness checks.
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import _cm_core as core  # noqa: E402

TOOL = "delivery_spec"
KEYS = {"id", "path", "notes", "container", "video_codec", "prores_profile", "width", "height", "rate", "frames",
        "duration_s", "duration_tolerance_frames", "pix_fmt", "alpha", "max_bytes", "max_bitrate_kbps", "audio",
        "audio_codec", "sample_rate", "channels", "loudness", "colour", "loop", "faststart"}
ALPHA_FMT = re.compile(r"^(yuva|gbrap|rgba|bgra|argb|abgr|ya\d|pal8)")
CONTAINER_NAMES = {"mov": "mov", "mp4": "mp4", "m4v": "mp4", "webm": "webm", "matroska": "mkv", "gif": "gif",
                   "apng": "png", "png_pipe": "png", "webp_pipe": "webp", "image2": "png"}


def _row(rows, status, req, found, expected=None, note=None):
    rows.append({k: v for k, v in {"status": status, "requirement": req, "found": found, "expected": expected,
                                   "note": note}.items() if v is not None})


def top_level_boxes(path, limit=64):
    out = []
    with open(path, "rb") as fh:
        size_total = Path(path).stat().st_size
        pos = 0
        while pos < size_total and len(out) < limit:
            fh.seek(pos)
            head = fh.read(8)
            if len(head) < 8:
                break
            size, kind = struct.unpack(">I4s", head)
            if size == 1:
                size = struct.unpack(">Q", fh.read(8))[0]
            elif size == 0:
                size = size_total - pos
            if size < 8:
                break
            out.append(kind.decode("latin-1"))
            pos += size
    return out


def alpha_in_use(path, kind, codec):
    """Fraction of sampled pixels that are not fully opaque, over three frames."""
    import numpy as np
    s = core.media_summary(path)
    idx = sorted({0, s["frames"] // 2, max(0, s["frames"] - 1)})
    if kind == "video":
        exe = core.need("ffmpeg")
        dec = ["-c:v", "libvpx-vp9"] if codec == "vp9" else (["-c:v", "libvpx"] if codec == "vp8" else [])
        sel = "+".join(f"eq(n\\,{i})" for i in idx)
        w, h = s["width"], s["height"]
        r = core.run([exe, "-v", "error", *dec, "-i", str(path), "-map", "0:v:0", "-vf", f"select='{sel}',format=rgba",
                      "-fps_mode", "passthrough", "-f", "rawvideo", "-"], binary=True)
        a = np.frombuffer(r.stdout, np.uint8)
        n = len(a) // (w * h * 4)
        if n == 0:
            return None
        alpha = a[: n * w * h * 4].reshape(n, h, w, 4)[..., 3]
    else:
        from PIL import Image, ImageSequence
        frames = []
        if kind == "sequence":
            for i in idx:
                with Image.open(s["files"][i]) as im:
                    frames.append(np.asarray(im.convert("RGBA"))[..., 3])
        else:
            with Image.open(path) as im:
                for i, fr in enumerate(ImageSequence.Iterator(im)):
                    if i in idx:
                        frames.append(np.asarray(fr.convert("RGBA"))[..., 3])
        alpha = np.stack(frames)
    return float((alpha < 255).mean())


def check_one(d, base):
    rows = []
    path = (base / d["path"]).resolve() if not Path(d["path"]).is_absolute() else Path(d["path"])
    unknown = sorted(set(d) - KEYS)
    if unknown:
        _row(rows, "WARN", "spec keys", unknown, note="not understood, so not checked: check the spelling")
    if not path.exists():
        _row(rows, "FAIL", "exists", False, True)
        return path, rows
    kind = core.media_kind(path)
    if kind == "sequence":
        s = core.media_summary(path)
        info, v, a_streams, fmt_names = {}, {"codec_name": s["files"][0].suffix.lstrip(".").lower()}, [], []
        size = sum(f.stat().st_size for f in s["files"])
    else:
        info = core.ffprobe(path)
        streams = info.get("streams", [])
        v = next((x for x in streams if x.get("codec_type") == "video" and
                  x.get("disposition", {}).get("attached_pic") != 1), None)
        a_streams = [x for x in streams if x.get("codec_type") == "audio"]
        fmt_names = info.get("format", {}).get("format_name", "").split(",")
        size = path.stat().st_size
        s = core.media_summary(path) if v else None
    codec = (v or {}).get("codec_name")
    if "container" in d:
        if "mov" in fmt_names:  # ffprobe names the whole ISO-BMFF family; the file's own extension says which one
            found = ["mp4" if path.suffix.lower() in (".mp4", ".m4v") else "mov"]
        else:
            found = sorted({CONTAINER_NAMES.get(f, f) for f in fmt_names} | ({"sequence"} if kind == "sequence" else set()))
        ok = bool(set(found) & set(d["container"]))
        _row(rows, "PASS" if ok else "FAIL", "container", found, d["container"])
    if "video_codec" in d:
        _row(rows, "PASS" if codec in d["video_codec"] else "FAIL", "video codec", codec, d["video_codec"])
    if "prores_profile" in d:
        prof = (v or {}).get("profile")
        _row(rows, "PASS" if prof == d["prores_profile"] else "FAIL", "ProRes profile", prof, d["prores_profile"])
    if s:
        for k in ("width", "height"):
            if k in d:
                _row(rows, "PASS" if s[k] == d[k] else "FAIL", k, s[k], d[k])
        pf = (v or {}).get("pix_fmt")
        if pf and pf.startswith(("yuv420", "yuva420", "nv12")) and (s["width"] % 2 or s["height"] % 2):
            _row(rows, "FAIL", "even dimensions for 4:2:0", [s["width"], s["height"]], note="4:2:0 needs even sizes")
        if "rate" in d:
            want = core.frac(d["rate"])
            got = s["rate"]
            if kind == "animated":
                durs = s.get("durations_ms", [])
                want_ms = 1000 / float(want)
                tick = 10 if path.suffix.lower() == ".gif" else 1
                representable = abs(round(want_ms / tick) * tick - want_ms) < 1e-6
                ok = durs and all(abs(x - want_ms) <= tick / 2 + 1e-6 for x in durs)
                _row(rows, "PASS" if ok else "FAIL", "frame delays", sorted(set(durs))[:6], f"{want_ms:.2f} ms",
                     note=None if representable else f"{core.rate_label(want)} cannot be stored exactly in "
                     f"{tick} ms ticks: frames alternate delays and players drift")
            elif kind == "sequence":
                _row(rows, "WARN", "rate", "image sequence", core.rate_label(want), note="a sequence carries no rate: "
                     "state it in the hand-off")
            else:
                _row(rows, "PASS" if got == want else "FAIL", "rate", core.rate_label(got), core.rate_label(want))
                if s.get("vfr"):
                    _row(rows, "FAIL", "constant frame rate", "variable", "constant")
        if "frames" in d:
            _row(rows, "PASS" if s["frames"] == d["frames"] else "FAIL", "frames", s["frames"], d["frames"])
        elif "duration_s" in d:
            r_ = s["rate"] or core.frac(d.get("rate"))
            if r_:
                want_f = core.time_to_frame(d["duration_s"], r_)
                tol = int(d.get("duration_tolerance_frames", 0))
                diff = s["frames"] - want_f
                _row(rows, "PASS" if abs(diff) <= tol else "FAIL", "duration", f"{s['frames']} frames",
                     f"{want_f} frames +/-{tol}", note=f"{diff:+d} frames" if diff else None)
        if "pix_fmt" in d:
            _row(rows, "PASS" if pf in d["pix_fmt"] else "FAIL", "pixel format", pf, d["pix_fmt"])
        if "alpha" in d:
            has = bool(pf and ALPHA_FMT.match(pf)) or kind in ("animated", "sequence")
            used = alpha_in_use(path, kind, codec) if has else 0.0
            if d["alpha"]:
                if not has:
                    _row(rows, "FAIL", "alpha", f"none ({pf})", True)
                elif not used:
                    _row(rows, "FAIL", "alpha", "channel present but every sampled pixel is opaque", True,
                         note="usually an export that dropped the matte")
                else:
                    _row(rows, "PASS", "alpha", f"{used:.1%} of sampled pixels transparent or partial", True)
            else:
                _row(rows, "PASS" if not used else "WARN", "alpha", f"{used:.1%} transparent" if used else "none", False)
        if "colour" in d and kind == "video":
            names = {"primaries": "color_primaries", "transfer": "color_transfer", "matrix": "color_space",
                     "range": "color_range"}
            for k, want in d["colour"].items():
                got = (v or {}).get(names.get(k, k), "unknown")
                _row(rows, "PASS" if got == want else "FAIL", f"colour {k}", got, want)
    elif any(k in d for k in ("width", "height", "rate", "frames", "video_codec")):
        _row(rows, "FAIL", "video stream", None, "present")
    if "max_bytes" in d:
        _row(rows, "PASS" if size <= d["max_bytes"] else "FAIL", "size", size, f"<= {d['max_bytes']}")
    if "max_bitrate_kbps" in d and info:
        br = int(info.get("format", {}).get("bit_rate") or 0) / 1000
        _row(rows, "PASS" if br <= d["max_bitrate_kbps"] else "FAIL", "bitrate kbps", round(br), f"<= {d['max_bitrate_kbps']}")
    if "audio" in d:
        has_a = bool(a_streams)
        _row(rows, "PASS" if has_a == bool(d["audio"]) else "FAIL", "audio stream", has_a, bool(d["audio"]))
    if a_streams:
        a = a_streams[0]
        if "audio_codec" in d:
            _row(rows, "PASS" if a.get("codec_name") in d["audio_codec"] else "FAIL", "audio codec", a.get("codec_name"),
                 d["audio_codec"])
        if "sample_rate" in d:
            sr = int(a.get("sample_rate", 0))
            _row(rows, "PASS" if sr == d["sample_rate"] else "FAIL", "sample rate", sr, d["sample_rate"])
        if "channels" in d:
            _row(rows, "PASS" if a.get("channels") == d["channels"] else "FAIL", "channels", a.get("channels"), d["channels"])
        if "loudness" in d:
            import loudness
            tgt = dict(loudness.PRESETS[d["loudness"]["preset"]]) if "preset" in d["loudness"] else {}
            tgt.update({k: v_ for k, v_ in d["loudness"].items() if k != "preset"})
            lr = loudness.measure(path, target=tgt)
            for f in lr["findings"]:
                if f["status"] != "PASS" or f["code"] in ("integrated", "true-peak", "max-short-term"):
                    _row(rows, f["status"], f"sound: {f['code']}", f["message"])
    if "loop" in d:
        if kind == "animated":
            from PIL import Image
            with Image.open(path) as im:
                lp = im.info.get("loop")
            if path.suffix.lower() == ".gif" and lp is None:
                lp_label = "absent (plays once)"
            else:
                lp_label = lp
            _row(rows, "PASS" if lp == d["loop"] else "FAIL", "loop count", lp_label, d["loop"])
        else:
            _row(rows, "WARN", "loop count", kind, d["loop"], note="loop is set by the player for video: put it in the hand-off")
    if d.get("faststart") and path.suffix.lower() in (".mp4", ".m4v", ".mov"):
        boxes = top_level_boxes(path)
        ok = "moov" in boxes and "mdat" in boxes and boxes.index("moov") < boxes.index("mdat")
        _row(rows, "PASS" if ok else "FAIL", "faststart", " > ".join(boxes[:6]), "moov before mdat",
             note=None if ok else "remux with ffmpeg -c copy -movflags +faststart")
    if not rows:
        _row(rows, "PASS", "exists", True, True)
    return path, rows


def check(spec, base, only=None):
    out, findings = [], []
    for k, d in enumerate(spec.get("deliverables", [])):
        did = d.get("id", f"deliverable-{k}")
        if only and did not in only:
            continue
        if "path" not in d:
            raise ValueError(f"{did}: no path")
        path, rows = check_one(d, base)
        st = core.overall([{"status": r["status"]} for r in rows])
        out.append({"id": did, "path": str(path), "status": st, "checks": rows})
        for r in rows:
            if r["status"] != "PASS":
                findings.append(core.finding(r["status"], r["requirement"].replace(" ", "-"),
                                             f"{did}: {r['requirement']} is {r.get('found')}"
                                             + (f", expected {r['expected']}" if "expected" in r else "")
                                             + (f" ({r['note']})" if "note" in r else ""), deliverable=did))
    if not out:
        raise ValueError("no deliverables to check")
    if not findings:
        findings.append(core.finding("PASS", "spec-met", f"all {len(out)} deliverable(s) meet the spec"))
    return {"tool": TOOL, "spec": spec.get("name"), "deliverables": out, "findings": findings,
            "status": core.overall(findings)}


def to_markdown(rep):
    lines = [f"# Delivery check: {rep.get('spec') or ''}".rstrip(), "", f"Overall: **{rep['status']}**", ""]
    for d in rep["deliverables"]:
        lines += [f"## {d['id']} ({d['status']})", "", f"`{d['path']}`", "", "| Status | Requirement | Found | Expected |",
                  "|---|---|---|---|"]
        for r in d["checks"]:
            note = f" — {r['note']}" if "note" in r else ""
            lines.append(f"| {r['status']} | {r['requirement']} | {r.get('found')} | {r.get('expected', '')}{note} |")
        lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------- self-test
def self_test():
    checks = []
    ff = core.tool_path("ffmpeg")
    missing = core.missing_tools("ffmpeg", "ffprobe")
    if missing:
        return {"tool": TOOL, "self_test": "NOT RUN", "checks": [f"{' and '.join(missing)} missing"]}
    example = Path(__file__).resolve().parent.parent / "assets" / "delivery-spec.example.json"
    if example.exists():
        ex = json.loads(example.read_text())
        bad = [sorted(set(d) - KEYS) for d in ex["deliverables"] if set(d) - KEYS]
        assert not bad, f"example spec has unknown keys {bad}"
        checks.append("the shipped example spec uses only known keys")
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        def ffm(*args):
            core.run([ff, "-v", "error", "-y", *map(str, args)])

        ffm("-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25:duration=4", "-f", "lavfi",
            "-i", "aevalsrc=exprs='0.0708*sin(2*PI*1000*t)|0.0708*sin(2*PI*1000*t)':s=48000:d=4",
            # setparams tags the frames: ffmpeg 9 drops -color_primaries and -color_trc for untagged input
            "-vf", "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-colorspace", "bt709", "-c:a", "aac", "-shortest", "-movflags", "+faststart", t / "web.mp4")
        # some ffmpeg builds (Ubuntu 24.04's 6.1.1) write moov first by default; ask for it at the end
        ffm("-i", t / "web.mp4", "-c", "copy", "-movflags", "-faststart", t / "slow.mp4")
        # an overlay with real transparency (a moving square on clear) and one whose alpha is all opaque;
        # a thickness of 60 fills the 60 px box (ffmpeg 9 rejects t=fill with a time-based x)
        ffm("-f", "lavfi", "-i", "color=c=black@0.0:s=320x180:r=25:d=1,format=rgba,"
            "drawbox=x='t*100':y=40:w=60:h=60:color=white@1:t=60", "-c:v", "qtrle", "-pix_fmt", "argb", t / "ov.mov")
        ffm("-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=1,format=yuva444p10le", "-c:v", "prores_ks",
            "-profile:v", "4444", "-pix_fmt", "yuva444p10le", t / "opaque.mov")
        ffm("-f", "lavfi", "-i", "testsrc=size=160x90:rate=25:duration=1", "-loop", "0", t / "loop.gif")
        ffm("-f", "lavfi", "-i", "testsrc=size=160x90:rate=25:duration=1", "-loop", "-1", t / "once.gif")
        spec = {"name": "self-test", "deliverables": [
            {"id": "web", "path": "web.mp4", "container": ["mp4"], "video_codec": ["h264"], "width": 640, "height": 360,
             "rate": "25", "frames": 100, "pix_fmt": ["yuv420p"], "audio": True, "audio_codec": ["aac"], "sample_rate": 48000,
             "channels": 2, "loudness": {"preset": "ebu-r128"}, "colour": {"primaries": "bt709", "transfer": "bt709",
             "matrix": "bt709"}, "faststart": True, "max_bytes": 5_000_000},
            {"id": "slow", "path": "slow.mp4", "faststart": True, "rate": "30000/1001", "duraton_s": 2},
            {"id": "overlay", "path": "ov.mov", "video_codec": ["qtrle"], "alpha": True, "audio": False},
            {"id": "opaque", "path": "opaque.mov", "video_codec": ["prores"], "prores_profile": "4444", "alpha": True},
            {"id": "gif", "path": "loop.gif", "loop": 0, "rate": "25", "width": 160},
            {"id": "gif-once", "path": "once.gif", "loop": 0},
            {"id": "missing", "path": "nope.mp4"}]}
        rep = check(spec, t)
        by = {d["id"]: d for d in rep["deliverables"]}
        assert by["web"]["status"] == "PASS", by["web"]["checks"]
        checks.append("a correct web MP4 passes every requirement, loudness included")
        reqs = {r["requirement"]: r["status"] for r in by["slow"]["checks"]}
        assert reqs["faststart"] == "FAIL" and reqs["rate"] == "FAIL" and reqs["spec keys"] == "WARN", reqs
        checks.append("faststart, exact rate and a misspelt key caught")
        assert by["overlay"]["status"] == "PASS", by["overlay"]["checks"]
        op = {r["requirement"]: r for r in by["opaque"]["checks"]}
        assert op["alpha"]["status"] == "FAIL" and "opaque" in op["alpha"]["found"], op
        checks.append("real alpha passes; an alpha channel that is all opaque fails")
        assert by["gif"]["status"] == "PASS", by["gif"]["checks"]
        assert by["gif-once"]["status"] == "FAIL" and by["missing"]["status"] == "FAIL"
        checks.append("GIF loop count and delays; missing file")
        assert rep["status"] == "FAIL" and "## web (PASS)" in to_markdown(rep)
        checks.append("overall FAIL and markdown table")
    return {"tool": TOOL, "self_test": "PASS", "checks": checks}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", nargs="?")
    ap.add_argument("--base")
    ap.add_argument("--only", nargs="+")
    ap.add_argument("--md", action="store_true", help="print a markdown table instead of JSON")
    ap.add_argument("--output")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        rep = self_test()
        core.emit(rep)
        return 0
    if not a.spec:
        ap.error("give a spec JSON, or --self-test")
    try:
        spec_path = Path(a.spec)
        spec = json.loads(spec_path.read_text())
        rep = check(spec, Path(a.base) if a.base else spec_path.resolve().parent, a.only)
    except Exception as exc:
        core.emit(core.fail_report(TOOL, exc))
        return 2
    if a.md:
        text = to_markdown(rep)
        print(text)
        if a.output:
            core.write_text(a.output, text + "\n", a.force, [a.spec])
    else:
        core.emit(rep, a.output, a.force, [a.spec])
    return 1 if rep["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())

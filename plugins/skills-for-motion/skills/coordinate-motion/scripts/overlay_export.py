#!/usr/bin/env python3
"""Export motion with transparency for someone else's edit or page, then decode what was written and
prove the matte and colour survived.

Input: RGBA frames (a folder of PNG/TIFF, an animated PNG/WebP) or a video that already carries alpha.
Formats (--format, several allowed):
  prores4444  .mov, ProRes 4444 with a 16-bit alpha plane, BT.709 matrix and tags (edit suites, broadcast)
  qtrle       .mov, QuickTime Animation, lossless RGB plus alpha (older suites, After Effects round trips)
  png-mov     .mov, PNG frames, lossless (Premiere, Resolve, After Effects)
  webm        .webm, VP9 with alpha (web pages in Chromium and Firefox; Safari needs HEVC with alpha,
              which only Apple's encoder makes, so it is not offered here)
  png-zip     a zip of numbered PNGs with manifest.json (rate, frames, size, alpha, colour)
Every output gets a poster (the frame at --poster, default the last, settled frame) as an RGBA PNG and a
preview of that frame over checkerboard, black and white, which shows fringes and halos at a glance.

Checks, per output: frame count, alpha error and colour error (on visible pixels) against the source,
decoded back from the written file; the union bounding box of everything visible across the piece, and
with --safe F whether it stays inside that fraction of the frame. --input-alpha auto (default) warns
when the frames look premultiplied (no partial pixel brighter than its alpha), which shows as dark
edges in an edit; --input-alpha premultiplied divides it out before encoding.

Usage:
  overlay_export.py SOURCE --out-dir DIR --name NAME --format prores4444 [qtrle png-mov webm png-zip]
                    [--rate 25] [--poster N] [--safe 0.9] [--input-alpha auto|straight|premultiplied]
                    [--force]
  overlay_export.py --self-test
Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input. Needs ffmpeg, numpy and Pillow.
"""
from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import _cm_core as core  # noqa: E402

TOOL = "overlay_export"
TAGS = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709"]
# ffmpeg 8 and later take the colour tags from the frames and drop the flags above for untagged input,
# so the filter chain also tags the frames it converts.
SETPARAMS = "setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv"
FORMATS = {
    "prores4444": {"ext": ".mov", "args": ["-c:v", "prores_ks", "-profile:v", "4", "-pix_fmt", "yuva444p10le",
                                           "-alpha_bits", "16", "-vendor", "apl0", *TAGS],
                   "vf": f"scale=out_color_matrix=bt709:out_range=tv,format=yuva444p10le,{SETPARAMS}",
                   "alpha_tol": (1, 0.2), "colour_tol": (2.0, 4.0)},
    "qtrle": {"ext": ".mov", "args": ["-c:v", "qtrle", "-pix_fmt", "argb"], "vf": None, "alpha_tol": (0, 0),
              "colour_tol": (0.0, 0.0)},
    "png-mov": {"ext": ".mov", "args": ["-c:v", "png", "-pix_fmt", "rgba"], "vf": None, "alpha_tol": (0, 0),
                "colour_tol": (0.0, 0.0)},
    "webm": {"ext": ".webm", "args": ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-crf", "16", "-b:v", "0",
                                      "-row-mt", "1", "-auto-alt-ref", "0", *TAGS],
             "vf": f"scale=out_color_matrix=bt709:out_range=tv,format=yuva420p,{SETPARAMS}",
             "alpha_tol": (48, 2.5), "colour_tol": (6.0, 12.0),
             "even": True},
    "png-zip": {"ext": ".zip", "alpha_tol": (0, 0), "colour_tol": (0.0, 0.0)},
}


def premultiplied_score(rgba):
    """Share of partial-alpha pixels whose brightest channel exceeds alpha (impossible when premultiplied)."""
    import numpy as np
    a = rgba[..., 3].astype(np.int16)
    part = (a > 8) & (a < 247)
    if part.sum() < 50:
        return None
    return float((rgba[..., :3].max(axis=2).astype(np.int16)[part] > a[part] + 2).mean())


def unpremultiply(rgba):
    import numpy as np
    a = rgba[..., 3:4].astype(np.float64)
    rgb = np.where(a > 0, np.clip(rgba[..., :3] * 255.0 / np.maximum(a, 1), 0, 255), 0)
    return np.concatenate([np.round(rgb), a], axis=2).astype(np.uint8)


def preview(rgba_img):
    from PIL import Image, ImageDraw
    w, h = rgba_img.size
    out = Image.new("RGB", (w * 3 + 16, h), (40, 40, 40))
    checker = Image.new("RGB", (w, h), (200, 200, 200))
    d = ImageDraw.Draw(checker)
    step = max(8, w // 40)
    for y in range(0, h, step):
        for x in range((y // step) % 2 * step, w, step * 2):
            d.rectangle([x, y, x + step - 1, y + step - 1], fill=(150, 150, 150))
    for k, bg in enumerate([checker, Image.new("RGB", (w, h), (0, 0, 0)), Image.new("RGB", (w, h), (255, 255, 255))]):
        bg = bg.copy()
        bg.paste(rgba_img, (0, 0), rgba_img)
        out.paste(bg, (k * (w + 8), 0))
    return out


def export(source, out_dir, name, formats, rate=None, poster=None, safe=None, input_alpha="auto", force=False):
    import numpy as np
    from PIL import Image
    s = core.media_summary(source)
    rate = core.frac(rate) if rate else s["rate"]
    if not rate:
        raise ValueError("an image sequence carries no rate: give --rate (e.g. 25 or 30000/1001)")
    w, h, n = s["width"], s["height"], s["frames"]
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    findings, outputs = [], {}
    for f in formats:
        if f not in FORMATS:
            raise ValueError(f"unknown format {f}; choose from {', '.join(FORMATS)}")
        if FORMATS[f].get("even") and (w % 2 or h % 2):
            raise ValueError(f"{f} needs even dimensions; the source is {w}x{h}")
        outputs[f] = out_dir / f"{name}{'_' + f if f in ('qtrle', 'png-mov') else ''}{FORMATS[f]['ext']}"
        core.guard(outputs[f], force, [source])
    poster_i = n - 1 if poster is None else int(poster)
    procs = {}
    for f, p in outputs.items():
        if f == "png-zip":
            procs[f] = zipfile.ZipFile(p.with_name(p.name + ".tmp"), "w", zipfile.ZIP_STORED)
            continue
        vf = ["-vf", FORMATS[f]["vf"]] if FORMATS[f]["vf"] else []
        cmd = [core.need("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w}x{h}",
               "-framerate", f"{rate.numerator}/{rate.denominator}", "-i", "-", *vf, *FORMATS[f]["args"],
               "-an", str(p.with_name(p.stem + ".tmp" + p.suffix))]
        procs[f] = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    bbox = None
    pm_scores = []
    poster_img = None
    count = 0
    for i, fr in core.iter_rgba(source):
        if input_alpha == "premultiplied":
            fr = unpremultiply(fr)
        elif input_alpha == "auto" and i % max(1, n // 8) == 0:
            sc = premultiplied_score(fr)
            if sc is not None:
                pm_scores.append(sc)
        vis = fr[..., 3] > 8
        if vis.any():
            ys, xs = np.where(vis)
            b = [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]
            bbox = b if bbox is None else [min(bbox[0], b[0]), min(bbox[1], b[1]), max(bbox[2], b[2]), max(bbox[3], b[3])]
        if i == poster_i:
            poster_img = Image.fromarray(np.ascontiguousarray(fr), "RGBA")
        buf = np.ascontiguousarray(fr).tobytes()
        for f, pr in procs.items():
            if f == "png-zip":
                bio = io.BytesIO()
                Image.fromarray(np.ascontiguousarray(fr), "RGBA").save(bio, "PNG", compress_level=6)
                pr.writestr(f"{name}_{i:06d}.png", bio.getvalue())
            else:
                pr.stdin.write(buf)
        count += 1
    for f, pr in procs.items():
        p = outputs[f]
        if f == "png-zip":
            pr.writestr("manifest.json", json.dumps({"name": name, "frames": count, "width": w, "height": h,
                                                     "rate": f"{rate.numerator}/{rate.denominator}",
                                                     "alpha": "straight", "colour": "sRGB / BT.709 primaries"}, indent=2))
            pr.close()
            p.with_name(p.name + ".tmp").replace(p)
        else:
            pr.stdin.close()
            err = pr.stderr.read().decode("utf-8", "replace")
            if pr.wait() != 0:
                raise RuntimeError(f"{f} encode failed: {err.strip()[-500:]}")
            p.with_name(p.stem + ".tmp" + p.suffix).replace(p)
    if pm_scores and max(pm_scores) < 0.002:
        findings.append(core.finding("WARN", "looks-premultiplied", "no partially transparent pixel is brighter than its "
                                     "alpha: the frames look premultiplied, which shows as dark edges in an edit; "
                                     "re-run with --input-alpha premultiplied if so"))
    if poster_img is not None:
        pp = out_dir / f"{name}_poster.png"
        core.guard(pp, force, [source])
        poster_img.save(pp)
        pv = out_dir / f"{name}_poster_preview.png"
        core.guard(pv, force, [source])
        preview(poster_img).save(pv)
    bounds = None
    if bbox:
        bounds = {"x0": bbox[0], "y0": bbox[1], "x1": bbox[2], "y1": bbox[3], "width": bbox[2] - bbox[0] + 1,
                  "height": bbox[3] - bbox[1] + 1}
        if safe:
            mx, my = w * (1 - safe) / 2, h * (1 - safe) / 2
            inside = bbox[0] >= mx and bbox[1] >= my and bbox[2] <= w - 1 - mx and bbox[3] <= h - 1 - my
            bounds["safe"] = safe
            bounds["inside_safe"] = inside
            if not inside:
                findings.append(core.finding("WARN", "outside-safe", f"visible content reaches outside the {safe:.0%} "
                                             "safe box at some point", bounds=bounds))
    else:
        findings.append(core.finding("FAIL", "nothing-visible", "every frame is fully transparent"))
    results = []
    for f, p in outputs.items():
        v = verify(source, p, f, input_alpha)
        results.append(v)
        findings += v["findings"]
    if not any(fd["status"] in ("FAIL", "WARN") for fd in findings):
        findings.append(core.finding("PASS", "round-trip", f"{len(outputs)} output(s) decode back to the source within "
                                     "each format's tolerance"))
    return {"tool": TOOL, "source": str(source), "size": [w, h], "frames": count, "rate": core.rate_label(rate),
            "rate_exact": f"{rate.numerator}/{rate.denominator}", "outputs": results, "visible_bounds": bounds,
            "poster_frame": poster_i, "findings": findings, "status": core.overall(findings)}


def _iter_zip(path):
    import numpy as np
    from PIL import Image
    with zipfile.ZipFile(path) as z:
        names = sorted(n for n in z.namelist() if n.endswith(".png"))
        for i, nm in enumerate(names):
            yield i, np.asarray(Image.open(io.BytesIO(z.read(nm))).convert("RGBA"))


def verify(source, written, fmt, input_alpha="auto"):
    """Decode the written file and compare with the source, frame by frame."""
    import numpy as np
    a_max = a_mean_sum = c_mean_sum = 0.0
    c_max = 0.0
    n = 0
    src = core.iter_rgba(source)
    out = _iter_zip(written) if fmt == "png-zip" else core.iter_rgba(written)
    extra = 0
    for (_, s), item in zip(src, out):
        _, o = item
        if input_alpha == "premultiplied":
            s = unpremultiply(s)
        sa, oa = s[..., 3].astype(np.int16), o[..., 3].astype(np.int16)
        da = np.abs(sa - oa)
        a_max = max(a_max, float(da.max()))
        a_mean_sum += float(da.mean())
        vis = sa >= 128
        if vis.any():
            dc = np.abs(s[..., :3].astype(np.int16) - o[..., :3].astype(np.int16))[vis]
            c_mean_sum += float(dc.mean())
            c_max = max(c_max, float(np.percentile(dc, 99.9)))
        n += 1
    for _ in src:
        extra -= 1
    for _ in out:
        extra += 1
    tol_a, tol_c = FORMATS[fmt]["alpha_tol"], FORMATS[fmt]["colour_tol"]
    res = {"format": fmt, "path": str(written), "bytes": Path(written).stat().st_size, "frames_compared": n,
           "alpha_max_error": a_max, "alpha_mean_error": round(a_mean_sum / max(n, 1), 3),
           "colour_mean_error": round(c_mean_sum / max(n, 1), 3), "colour_p999_error": round(c_max, 2)}
    f = []
    if extra:
        f.append(core.finding("FAIL", "frame-count", f"{fmt}: the written file has {extra:+d} frames against the source"))
    if res["alpha_max_error"] > tol_a[0] or res["alpha_mean_error"] > tol_a[1]:
        f.append(core.finding("FAIL", "alpha-error", f"{fmt}: alpha differs from the source by up to "
                              f"{res['alpha_max_error']:.0f} (mean {res['alpha_mean_error']})"))
    if res["colour_mean_error"] > tol_c[0] or res["colour_p999_error"] > tol_c[1] * 3:
        st = "FAIL" if res["colour_mean_error"] > tol_c[0] * 2 + 1 else "WARN"
        f.append(core.finding(st, "colour-error", f"{fmt}: visible colour differs from the source by a mean of "
                              f"{res['colour_mean_error']} levels (a wrong YUV matrix gives 3 or more)"))
    res["findings"] = f
    res["status"] = core.overall(f) if f else "PASS"
    return res


# ---------------------------------------------------------------- self-test
def _frames(folder, n=24, w=320, h=180, premultiplied=False):
    import numpy as np
    from PIL import Image
    folder.mkdir(parents=True, exist_ok=True)
    yy, xx = np.mgrid[0:h, 0:w]
    for i in range(n):
        cx, cy, r = 40 + i * 12, h / 2, 34
        d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
        alpha = np.clip((r - d) / 6 + 0.5, 0, 1)  # soft edge: real partial alpha
        rgb = np.zeros((h, w, 3))
        rgb[..., 0] = 230
        rgb[..., 1] = 40 + 180 * (xx / w)
        rgb[..., 2] = 60 + 150 * (yy / h)
        if premultiplied:
            rgb = rgb * alpha[..., None]
        img = np.concatenate([rgb, alpha[..., None] * 255], axis=2).round().astype(np.uint8)
        Image.fromarray(img, "RGBA").save(folder / f"ov_{i:04d}.png")


def self_test():
    checks = []
    missing = core.missing_tools("ffmpeg", "ffprobe")
    if missing:
        return {"tool": TOOL, "self_test": "NOT RUN", "checks": [f"{' and '.join(missing)} missing"]}
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        _frames(t / "src")
        rep = export(t / "src", t / "out", "ov", list(FORMATS), rate="25", safe=0.9)
        by = {o["format"]: o for o in rep["outputs"]}
        for f in ("qtrle", "png-mov", "png-zip"):
            assert by[f]["alpha_max_error"] == 0 and by[f]["colour_mean_error"] == 0, by[f]
        assert by["prores4444"]["status"] == "PASS" and by["prores4444"]["alpha_max_error"] <= 1, by["prores4444"]
        assert by["webm"]["status"] == "PASS", by["webm"]
        assert all(o["frames_compared"] == 24 for o in rep["outputs"])
        checks += ["lossless formats round-trip exactly", "ProRes 4444 alpha within 1 level and colour within tolerance",
                   "VP9 alpha read back through libvpx"]
        assert rep["visible_bounds"]["inside_safe"] is False and any(f["code"] == "outside-safe" for f in rep["findings"])
        assert (t / "out" / "ov_poster.png").exists() and (t / "out" / "ov_poster_preview.png").exists()
        info = core.ffprobe(t / "out" / "ov.mov")["streams"][0]
        assert info["color_space"] == "bt709" and info["pix_fmt"].startswith("yuva444p") and info["profile"] == "4444", info
        checks += ["visible bounds and safe box", "poster and preview written", "ProRes tags and profile read back"]
        # a ProRes written with the default (BT.601) matrix but tagged BT.709 must be caught
        ff = core.need("ffmpeg")
        # Encode with the BT.601 matrix and tag it so, then re-tag the stream as BT.709 without re-encoding:
        # newer ffmpeg (8 and later) converts to the output tags itself, so a mismatch must be made after encoding.
        core.run([ff, "-v", "error", "-framerate", "25", "-i", str(t / "src" / "ov_%04d.png"), "-c:v", "prores_ks",
                  "-profile:v", "4", "-pix_fmt", "yuva444p10le", "-alpha_bits", "16", "-vf", "scale=out_color_matrix=bt601",
                  "-color_primaries", "smpte170m", "-color_trc", "smpte170m", "-colorspace", "smpte170m",
                  str(t / "bt601.mov")])
        core.run([ff, "-v", "error", "-i", str(t / "bt601.mov"), "-c", "copy", "-bsf:v",
                  "prores_metadata=color_primaries=bt709:color_trc=bt709:colorspace=bt709", str(t / "wrong.mov")])
        wrong = verify(t / "src", t / "wrong.mov", "prores4444")
        assert any(f["code"] == "colour-error" for f in wrong["findings"]), wrong
        checks.append("a BT.601 matrix under BT.709 tags is caught as a colour error")
        _frames(t / "pm", premultiplied=True)
        rep2 = export(t / "pm", t / "out2", "pm", ["png-zip"], rate="25")
        assert any(f["code"] == "looks-premultiplied" for f in rep2["findings"]), rep2["findings"]
        rep3 = export(t / "pm", t / "out3", "pm", ["qtrle"], rate="25", input_alpha="premultiplied")
        assert rep3["outputs"][0]["status"] == "PASS"
        checks.append("premultiplied frames detected, and unpremultiplied on request")
        try:
            export(t / "src", t / "out", "ov", ["qtrle"], rate="25")
            raise AssertionError("overwrite without --force must be refused")
        except ValueError:
            pass
        checks.append("refuses to overwrite without --force")
    return {"tool": TOOL, "self_test": "PASS", "checks": checks}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="?")
    ap.add_argument("--out-dir")
    ap.add_argument("--name")
    ap.add_argument("--format", nargs="+", default=["prores4444"])
    ap.add_argument("--rate")
    ap.add_argument("--poster", type=int)
    ap.add_argument("--safe", type=float)
    ap.add_argument("--input-alpha", choices=["auto", "straight", "premultiplied"], default="auto")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        core.emit(self_test())
        return 0
    if not (a.source and a.out_dir and a.name):
        ap.error("give SOURCE, --out-dir and --name, or --self-test")
    try:
        rep = export(a.source, a.out_dir, a.name, a.format, a.rate, a.poster, a.safe, a.input_alpha, a.force)
        core.emit(rep)
    except Exception as exc:
        core.emit(core.fail_report(TOOL, exc))
        return 2
    return 1 if rep["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())

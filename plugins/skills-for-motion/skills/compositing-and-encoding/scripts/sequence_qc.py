#!/usr/bin/env python3
"""Check rendered and delivered media before anyone approves it: what a file really is, whether a frame
sequence is whole and consistent, what changed between a render and its known-good manifest, and where a
captured or generated sequence comes closest to returning to its start.

Subcommands:
  inspect       facts read from the file's own bytes, then decoded: PNG (bit depth, colour type, interlace,
                sRGB/gAMA/cHRM/iCCP/cICP tags, APNG frame and play counts), JPEG (size, precision, chroma sampling,
                progressive, ICC and Exif orientation), GIF, WebP (VP8, VP8L, VP8X flags and canvas), OpenEXR
                header (channels and their types, compression, data and display windows, line order), Radiance
                .hdr, TIFF and SVG (size, viewBox, scripts, animation elements, external references, remote
                fonts). Animated files are decoded: durations, play count, duplicate and blank frames, luminance
                jumps, the area that moves, and first-to-last difference. --contact writes evenly spaced frames.
  frames        a frame folder: numbering (gaps against an expected range, two files claiming one number, mixed
                padding), every frame decoded, size, channel and bit-depth drift, file sizes far from the median
                (a blank, missing or re-encoded frame), black or empty frames, non-finite values in float frames,
                identical neighbours, luminance pumping, soft-edge alpha chatter, and shimmer inside a matte of
                areas that should hold still.
  manifest      build: hash every frame of a render into a manifest (frame, path, size, SHA-256, picture size).
                check: validate a manifest's range, gaps, duplicates, files and hashes; with --against, list the
                frames that differ from another manifest (the known-good render), so a rollback or a partial
                re-render is exact rather than guessed.
  return-frame  search a window late in the sequence for the frames that best match the opening frame (or any
                target): mismatch, time, and the difference between the motion leaving the candidate and the
                motion leaving the start, so a loop cut can be chosen and then checked by eye.

Usage:
  sequence_qc.py inspect --input file [--contact sheet.png --sample 8] [--max-width 1920]
  sequence_qc.py frames --frames dir/ [--pattern "*.png"] [--expect 1001-1100] [--size-ratio 3]
      [--static-mask m.png] [--fps 24]
  sequence_qc.py manifest build --frames dir/ --out manifest.json [--pattern "*.exr"]
  sequence_qc.py manifest check manifest.json [--against good.json]
  sequence_qc.py return-frame (--frames dir/ | --input anim.gif) [--window 0.6:1.0] [--target 0] [--top 5]
      [--fps 24] [--strip strip.png]
  sequence_qc.py --self-test
Requires numpy and Pillow; scipy for the edge and matte checks.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import struct
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

import _comp_core as cc  # noqa: E402
from _comp_io import (emit_json, finding, finite, list_frames, load_json, natural_key, overall,  # noqa: E402
                      read_image, write_image, write_text)

TOOL = "sequence_qc"
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".tif", ".tiff", ".bmp", ".exr", ".hdr", ".npy"}


# ---------------------------------------------------------------- header parsers
def png_facts(data):
    facts = {"format": "PNG", "chunks": []}
    offset = 8
    colour_names = {0: "grey", 2: "RGB", 3: "palette", 4: "grey+alpha", 6: "RGBA"}
    while offset + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[offset:offset + 8])
        body = data[offset + 8:offset + 8 + length]
        name = kind.decode("latin-1")
        facts["chunks"].append(name)
        if name == "IHDR":
            w, h, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", body)
            facts.update(width=w, height=h, bit_depth=depth, colour_type=colour_names.get(colour, colour),
                         interlaced=bool(interlace))
        elif name == "acTL":
            frames, plays = struct.unpack(">II", body)
            facts.update(animated=True, apng_frames=frames, plays="infinite" if plays == 0 else plays)
        elif name == "sRGB":
            facts["srgb_intent"] = body[0]
        elif name == "gAMA":
            facts["gamma"] = struct.unpack(">I", body)[0] / 100000.0
        elif name == "cHRM":
            facts["chromaticities"] = [v / 100000.0 for v in struct.unpack(">8I", body)]
        elif name == "iCCP":
            facts["icc_profile_name"] = body.split(b"\0", 1)[0].decode("latin-1")
        elif name == "cICP":
            facts["cicp"] = {"primaries": body[0], "transfer": body[1], "matrix": body[2], "full_range": bool(body[3])}
        elif name == "IEND":
            break
        offset += 12 + length
    facts["chunks"] = sorted(set(facts["chunks"]))
    facts.setdefault("animated", False)
    return facts


def jpeg_facts(data):
    """Walk the JPEG markers to the first SOF: size, precision, components and their sampling factors."""
    facts = {"format": "JPEG", "icc_profile": False, "exif": False, "adobe": False}
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        length = struct.unpack(">H", data[i + 2:i + 4])[0]
        seg = data[i + 4:i + 2 + length]
        if marker == 0xE1 and seg.startswith(b"Exif\0\0"):
            facts["exif"] = True
        elif marker == 0xE2 and seg.startswith(b"ICC_PROFILE\0"):
            facts["icc_profile"] = True
        elif marker == 0xEE and seg.startswith(b"Adobe"):
            facts["adobe"] = True
        elif 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            precision, h, w, n = struct.unpack(">BHHB", seg[:6])
            comps = []
            for k in range(n):
                cid, samp, _ = struct.unpack(">BBB", seg[6 + 3 * k:9 + 3 * k])
                comps.append({"id": cid, "h": samp >> 4, "v": samp & 15})
            facts.update(width=w, height=h, precision=precision, components=len(comps),
                         progressive=marker in (0xC2, 0xC6, 0xCA), arithmetic=marker >= 0xC9,
                         sampling=[[c["h"], c["v"]] for c in comps])
            if len(comps) == 3:
                hmax, vmax = max(c["h"] for c in comps), max(c["v"] for c in comps)
                ch, cv = comps[1]["h"], comps[1]["v"]
                facts["chroma_subsampling"] = {(1, 1): "4:4:4", (2, 1): "4:2:2", (2, 2): "4:2:0", (4, 1): "4:1:1"}.get(
                    (hmax // ch, vmax // cv), f"{hmax // ch}x{vmax // cv}")
            break
        i += 2 + length
    return facts


def webp_facts(data):
    facts = {"format": "WebP"}
    chunk = data[12:16]
    body = data[20:]
    if chunk == b"VP8X":
        flags = body[0]
        w = 1 + int.from_bytes(body[4:7], "little")
        h = 1 + int.from_bytes(body[7:10], "little")
        facts.update(kind="extended", width=w, height=h, icc=bool(flags & 0x20), alpha=bool(flags & 0x10),
                     exif=bool(flags & 0x08), xmp=bool(flags & 0x04), animated=bool(flags & 0x02))
    elif chunk == b"VP8L":
        b = int.from_bytes(body[1:5], "little")
        facts.update(kind="lossless", width=(b & 0x3FFF) + 1, height=((b >> 14) & 0x3FFF) + 1, alpha=bool((b >> 28) & 1),
                     animated=False)
    elif chunk == b"VP8 ":
        w, h = struct.unpack("<HH", body[6:10])
        facts.update(kind="lossy", width=w & 0x3FFF, height=h & 0x3FFF, alpha=False, animated=False)
    return facts


EXR_COMPRESSION = ["none", "rle", "zips", "zip", "piz", "pxr24", "b44", "b44a", "dwaa", "dwab"]
EXR_TYPES = {0: "uint", 1: "half", 2: "float"}


def exr_facts(data):
    """OpenEXR header attributes (single-part files fully; multi-part files report the first header)."""
    version = struct.unpack("<I", data[4:8])[0]
    facts = {"format": "OpenEXR", "version": version & 0xFF, "tiled": bool(version & 0x200),
             "long_names": bool(version & 0x400), "deep": bool(version & 0x800), "multipart": bool(version & 0x1000)}
    pos = 8
    attrs = {}
    while pos < len(data) and data[pos] != 0:
        end = data.index(b"\0", pos)
        name = data[pos:end].decode("latin-1")
        tend = data.index(b"\0", end + 1)
        kind = data[end + 1:tend].decode("latin-1")
        size = struct.unpack("<i", data[tend + 1:tend + 5])[0]
        value = data[tend + 5:tend + 5 + size]
        pos = tend + 5 + size
        if kind == "chlist":
            chans, p = [], 0
            while p < len(value) and value[p] != 0:
                e = value.index(b"\0", p)
                cname = value[p:e].decode("latin-1")
                ptype, _, xs, ys = struct.unpack("<iiii", value[e + 1:e + 17])
                chans.append({"name": cname, "type": EXR_TYPES.get(ptype, ptype), "sampling": [xs, ys]})
                p = e + 17
            attrs[name] = chans
        elif kind == "compression":
            attrs[name] = EXR_COMPRESSION[value[0]] if value[0] < len(EXR_COMPRESSION) else value[0]
        elif kind == "box2i":
            attrs[name] = list(struct.unpack("<iiii", value))
        elif kind == "lineOrder":
            attrs[name] = ["increasing_y", "decreasing_y", "random_y"][value[0]] if value[0] < 3 else value[0]
        elif kind == "float":
            attrs[name] = struct.unpack("<f", value)[0]
        elif kind == "v2f":
            attrs[name] = list(struct.unpack("<ff", value))
        elif kind == "chromaticities":
            attrs[name] = list(struct.unpack("<8f", value))
        elif kind == "string":
            attrs[name] = value.decode("utf-8", "replace")
        elif kind == "int":
            attrs[name] = struct.unpack("<i", value)[0]
        else:
            attrs[name] = f"<{kind}, {size} bytes>"
    facts["attributes"] = attrs
    dw = attrs.get("dataWindow")
    if dw:
        facts.update(width=dw[2] - dw[0] + 1, height=dw[3] - dw[1] + 1)
    if attrs.get("displayWindow") and dw and attrs["displayWindow"] != dw:
        facts["data_window_differs_from_display"] = True
    return facts


def svg_facts(path):
    text = Path(path).read_text(encoding="utf-8", errors="replace")
    root = ET.fromstring(text)
    tags = [e.tag.rsplit("}", 1)[-1] for e in root.iter()]
    hrefs = [v for e in root.iter() for k, v in e.attrib.items() if k.endswith("href")]
    return {"format": "SVG", "width": root.attrib.get("width"), "height": root.attrib.get("height"),
            "viewBox": root.attrib.get("viewBox"), "script_elements": tags.count("script"),
            "animation_elements": sum(tags.count(n) for n in ("animate", "animateTransform", "animateMotion", "set")),
            "external_references": [v for v in hrefs if re.match(r"^(?:https?:|//|file:)", v)],
            "remote_fonts": bool(re.search(r"@font-face|https?://[^\s'\"]+\.(?:woff2?|ttf|otf)", text, re.I)),
            "filters": tags.count("filter"), "masks": tags.count("mask") + tags.count("clipPath")}


def header_facts(path):
    data = Path(path).read_bytes()
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        facts = png_facts(data)
    elif data.startswith(b"\xff\xd8"):
        facts = jpeg_facts(data)
    elif data[:6] in (b"GIF87a", b"GIF89a"):
        w, h, packed = struct.unpack("<HHB", data[6:11])
        facts = {"format": "GIF", "version": data[3:6].decode(), "width": w, "height": h, "global_palette": bool(packed & 0x80),
                 "palette_size": 2 ** ((packed & 7) + 1) if packed & 0x80 else 0}
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        facts = webp_facts(data)
    elif data[:4] == b"\x76\x2f\x31\x01":
        facts = exr_facts(data)
    elif data.startswith(b"#?"):
        head = data[:data.find(b"\n\n") + 2].decode("ascii", "replace")
        size = data[len(head):data.find(b"\n", len(head))].decode("ascii", "replace").split()
        facts = {"format": "Radiance HDR", "header": head.strip().splitlines(),
                 "width": int(size[3]) if len(size) == 4 else None, "height": int(size[1]) if len(size) == 4 else None}
    elif data[:4] in (b"II*\0", b"MM\0*"):
        facts = {"format": "TIFF"}
    elif b"<svg" in data[:2000]:
        facts = svg_facts(path)
    elif Path(path).suffix.lower() == ".npy":
        arr = np.load(path, mmap_mode="r", allow_pickle=False)
        facts = {"format": "npy", "shape": list(arr.shape), "dtype": str(arr.dtype)}
        if arr.ndim >= 2:
            facts.update(width=arr.shape[1], height=arr.shape[0])
    else:
        facts = {"format": "unknown"}
    facts["bytes"] = len(data)
    facts["sha256"] = hashlib.sha256(data).hexdigest()
    return facts


# ---------------------------------------------------------------- decoding animated media
def decode_animation(path, max_frames=5000):
    from PIL import Image
    frames, durations = [], []
    with Image.open(path) as im:
        n = getattr(im, "n_frames", 1)
        if n > max_frames:
            raise ValueError(f"{n} frames; the limit is {max_frames}")
        loop = im.info.get("loop")
        for i in range(n):
            im.seek(i)
            durations.append(int(im.info.get("duration", 0) or 0))
            frames.append(np.asarray(im.convert("RGBA"), dtype=np.float64) / 255.0)
    return frames, durations, loop


def luma_of(rgba):
    return rgba[..., :3] @ cc.LUMA_709 * (rgba[..., 3] if rgba.shape[-1] == 4 else 1)


def animation_facts(frames, durations, loop):
    lum = [float(luma_of(f).mean()) for f in frames]
    dups, blank, union = 0, [], None
    for i, f in enumerate(frames):
        if f[..., 3].max() < 1e-6 or float(np.ptp(f[..., :3])) < 1 / 255:
            blank.append(i)
        if i:
            d = np.abs(f - frames[i - 1]).max(-1) > 1 / 255
            if not d.any():
                dups += 1
            else:
                ys, xs = np.nonzero(d)
                box = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
                union = box if union is None else [min(union[0], box[0]), min(union[1], box[1]),
                                                   max(union[2], box[2]), max(union[3], box[3])]
    first_last = float(np.sqrt(np.mean((frames[0] - frames[-1]) ** 2)))
    return {"frames": len(frames), "durations_ms": durations if len(durations) <= 240 else None,
            "total_ms": int(sum(durations)), "min_delay_ms": min(durations), "max_delay_ms": max(durations),
            "loop_field": loop, "plays": "infinite" if loop == 0 else (None if loop is None else loop + 1),
            "identical_neighbours": dups, "blank_frames": blank,
            "max_luminance_jump": round(max((abs(lum[i] - lum[i - 1]) for i in range(1, len(lum))), default=0.0), 5),
            "moving_area_box": union, "first_last_rms": round(first_last, 5)}


def contact_sheet(frames, count, path, force, sources, labels=None):
    idx = sorted({int(round(i * (len(frames) - 1) / max(count - 1, 1))) for i in range(count)})
    tiles = []
    for i in idx:
        f = frames[i]
        if f.shape[-1] == 4:
            check = cc.checkerboard(f.shape[0], f.shape[1], 8)
            f = f[..., :3] * f[..., 3:4] + check * (1 - f[..., 3:4])
        tiles.append(f[..., :3] if f.ndim == 3 else np.repeat(f[..., None], 3, -1))
    write_image(path, np.clip(cc.hstack_sheet(tiles, gap=6), 0, 1), force=force, sources=sources)
    return idx


def cmd_inspect(args):
    path = Path(args.input)
    facts = header_facts(path)
    findings = []
    if facts["format"] == "unknown":
        findings.append(finding("WARN", "unknown-format", "the file signature is not a picture format this tool knows"))
    if facts["format"] == "JPEG" and facts.get("chroma_subsampling") in ("4:2:0", "4:1:1"):
        findings.append(finding("WARN", "chroma-subsampled", "colour is stored at reduced resolution: saturated graphic "
                                "edges and small coloured type bleed; deliver 4:4:4 or lossless for graphics",
                                sampling=facts["chroma_subsampling"]))
    if facts["format"] == "PNG" and facts.get("gamma") and "srgb_intent" not in facts and not facts.get("cicp"):
        findings.append(finding("WARN", "gamma-only", "a gAMA chunk without sRGB or cICP: browsers may apply the stated "
                                "gamma and shift tones"))
    if facts.get("data_window_differs_from_display"):
        findings.append(finding("PASS", "overscan-window", "the EXR data window differs from the display window "
                                "(overscan or a crop): place it by its windows, not by its pixel size"))
    if facts["format"] == "SVG":
        if facts["script_elements"] or facts["external_references"] or facts["remote_fonts"]:
            findings.append(finding("WARN", "svg-external", "scripts, external references or remote fonts do not run or "
                                    "load when the SVG is used as an image; render and compare the actual host"))
    if args.max_width and facts.get("width") and isinstance(facts["width"], int) and facts["width"] > args.max_width:
        findings.append(finding("WARN", "width-budget", "wider than the stated budget", width=facts["width"], budget=args.max_width))
    report = {"tool": TOOL, "operation": "inspect", "input": str(path), "header": facts}
    animatable = facts["format"] in ("GIF", "WebP") or (facts["format"] == "PNG" and facts.get("animated"))
    if animatable or (facts["format"] in ("PNG", "JPEG", "TIFF") and args.contact):
        frames, durations, loop = decode_animation(path)
        anim = animation_facts(frames, durations, loop)
        report["decoded"] = anim
        if anim["frames"] > 1:
            if anim["min_delay_ms"] < 20:
                findings.append(finding("WARN", "short-delay", "delays under 20 ms are raised to about 100 ms by many "
                                        "browsers, so the animation plays slow", min_delay_ms=anim["min_delay_ms"]))
            if anim["blank_frames"]:
                findings.append(finding("WARN", "blank-frames", "empty or flat frames", frames=anim["blank_frames"][:50]))
            if anim["identical_neighbours"]:
                findings.append(finding("PASS", "holds", "identical neighbours: deliberate holds, or frames to merge into "
                                        "one longer delay", count=anim["identical_neighbours"]))
            if anim["first_last_rms"] < 0.004:
                findings.append(finding("WARN", "doubled-seam", "the last frame repeats the first: a looping file shows "
                                        "that pose twice, a hitch at the seam"))
        if args.contact:
            report["contact"] = {"path": str(args.contact),
                                 "frames": contact_sheet(frames, int(args.sample), args.contact, args.force, [path])}
    elif facts["format"] not in ("OpenEXR", "SVG", "unknown"):
        try:
            arr, info = read_image(path)
            report["decoded"] = {"channels": arr.shape[-1], "bits": info.get("bits"),
                                 "min": round(float(arr.min()), 6), "max": round(float(arr.max()), 6),
                                 "alpha_present": arr.shape[-1] in (2, 4)}
        except Exception as exc:  # a header that parses but a body that does not decode is itself the finding
            findings.append(finding("FAIL", "decode-failed", "the file does not decode: truncated or corrupt", error=str(exc)))
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- frame folders
FRAME_NUMBER = re.compile(r"(\d+)(?!.*\d)")


def frame_number(path):
    m = FRAME_NUMBER.search(Path(path).stem)
    return (int(m.group(1)), len(m.group(1))) if m else (None, 0)


def parse_range(text):
    m = re.fullmatch(r"\s*(-?\d+)\s*[-:]\s*(-?\d+)\s*", str(text))
    if not m:
        raise ValueError("--expect must be FIRST-LAST, for example 1001-1100")
    a, b = int(m.group(1)), int(m.group(2))
    if b < a:
        raise ValueError("--expect: last frame before first")
    return a, b


def edge_band_change(a_prev, a_cur):
    band = ((a_cur > 0.02) & (a_cur < 0.98)) | ((a_prev > 0.02) & (a_prev < 0.98))
    if not band.any():
        return None
    return float(np.abs(a_cur - a_prev)[band].mean())


def cmd_frames(args):
    paths = list_frames(args.frames, args.pattern)
    findings = []
    numbers = [frame_number(p) for p in paths]
    nums = [n for n, _ in numbers if n is not None]
    pads = sorted({w for n, w in numbers if n is not None})
    dup_numbers = sorted({n for n in nums if nums.count(n) > 1})
    if args.expect:
        first, last = parse_range(args.expect)
    else:
        first, last = (min(nums), max(nums)) if nums else (None, None)
    missing = sorted(set(range(first, last + 1)) - set(nums)) if first is not None else []
    extra = sorted(n for n in set(nums) if first is not None and not first <= n <= last)
    if missing:
        findings.append(finding("FAIL", "missing-frames", "frame numbers missing from the range", count=len(missing),
                                frames=missing[:100]))
    if dup_numbers:
        findings.append(finding("FAIL", "duplicate-numbers", "two files claim the same frame number", frames=dup_numbers[:50]))
    if len(pads) > 1:
        findings.append(finding("WARN", "mixed-padding", "frame numbers use different zero padding, so name sorting and "
                                "frame order can disagree", widths=pads))
    if extra:
        findings.append(finding("WARN", "outside-range", "frames outside the expected range", frames=extra[:50]))
    sizes = [p.stat().st_size for p in paths]
    median = float(np.median(sizes)) if sizes else 0.0
    ratio = finite(args.size_ratio, "size ratio", 1.000001)
    size_outliers = [{"file": p.name, "bytes": s, "ratio_to_median": round(s / median, 3)}
                     for p, s in zip(paths, sizes) if median and (s / median > ratio or s / median < 1 / ratio)]
    zero = [p.name for p, s in zip(paths, sizes) if s == 0]
    if zero:
        findings.append(finding("FAIL", "empty-files", "zero-byte frames", files=zero[:50]))
    if size_outliers:
        findings.append(finding("WARN", "size-outliers", "frames far larger or smaller than the median file: open them; a "
                                "blank, black, missing-layer or re-encoded frame often shows here first (size alone is not "
                                "quality)", frames=size_outliers[:50], ratio=ratio))
    static = None
    if args.static_mask:
        arr, _ = read_image(args.static_mask)
        static = cc.mask_from(arr, "auto") > 0.5
    shapes, rows, lum, prev, prev_alpha = {}, [], [], None, None
    undecodable, nonfinite, black, dup_frames, chatter, shimmer = [], [], [], [], [], []
    for p in paths:
        try:
            arr, info = read_image(p)
        except Exception as exc:  # report and continue: one corrupt frame must not hide the rest
            undecodable.append({"file": p.name, "error": str(exc)[:200]})
            continue
        key = (arr.shape[1], arr.shape[0], arr.shape[-1], info.get("bits"))
        shapes.setdefault(key, []).append(p.name)
        if not np.all(np.isfinite(arr)):
            nonfinite.append(p.name)
            arr = np.nan_to_num(arr)
        colour, alpha = cc.split_alpha(arr)
        lum_v = float(cc.to_grey(colour).mean())
        lum.append(lum_v)
        if float(colour.max()) <= 1e-6 or (alpha is not None and float(alpha.max()) <= 1e-6):
            black.append(p.name)
        if prev is not None and prev.shape == arr.shape:
            if np.array_equal(prev, arr):
                dup_frames.append(p.name)
            if alpha is not None and prev_alpha is not None:
                e = edge_band_change(prev_alpha, alpha)
                if e is not None:
                    chatter.append((p.name, e))
            if static is not None and static.shape == arr.shape[:2]:
                shimmer.append((p.name, float(np.abs(cc.to_grey(colour) - cc.to_grey(cc.split_alpha(prev)[0]))[static].mean())))
        prev, prev_alpha = arr, alpha
    if undecodable:
        findings.append(finding("FAIL", "undecodable", "frames that do not decode", frames=undecodable[:50]))
    if nonfinite:
        findings.append(finding("FAIL", "non-finite", "NaN or infinite values: they spread through every filter and "
                                "composite downstream", frames=nonfinite[:50]))
    if len(shapes) > 1:
        findings.append(finding("FAIL", "format-drift", "frames differ in size, channels or bit depth",
                                groups=[{"width": k[0], "height": k[1], "channels": k[2], "bits": k[3], "count": len(v),
                                         "first": v[0]} for k, v in shapes.items()]))
    if black:
        findings.append(finding("WARN", "black-or-empty", "frames with no light or no coverage", frames=black[:50]))
    if dup_frames:
        findings.append(finding("PASS", "repeated-frames", "frames identical to the one before: holds, or a render that "
                                "stalled", count=len(dup_frames), frames=dup_frames[:50]))
    jumps = [abs(lum[i] - lum[i - 1]) for i in range(1, len(lum))]
    pump = []
    if len(jumps) >= 3:
        med = float(np.median(jumps))
        pump = [{"after": paths[i + 1].name, "jump": round(j, 5)} for i, j in enumerate(jumps) if j > max(5 * med, 0.01)]
        if pump:
            findings.append(finding("WARN", "luminance-pumping", "mean brightness jumps far more than usual between these "
                                    "frames: flicker, an exposure change or a missing layer", frames=pump[:50]))
    chat_rows = []
    if len(chatter) >= 3:
        vals = np.array([c[1] for c in chatter])
        med = float(np.median(vals))
        chat_rows = [{"frame": n, "edge_band_change": round(v, 5)} for n, v in chatter if v > max(3 * med, 0.02)]
        if chat_rows:
            findings.append(finding("WARN", "alpha-edge-chatter", "the soft alpha edge changes far more than usual on these "
                                    "frames: a matte that jumps", frames=chat_rows[:50]))
    if shimmer:
        worst = max(shimmer, key=lambda r: r[1])
        if worst[1] > 0.5 / 255:
            findings.append(finding("WARN", "shimmer-in-static-area", "pixels inside the static matte change from frame to "
                                    "frame: aliasing on thin detail, noise, or a temporal filter's history; step through "
                                    "and compare with a supersampled render", worst_frame=worst[0], mean_change=round(worst[1], 6)))
    fps = finite(args.fps, "fps", 0.001) if args.fps else None
    report = {"tool": TOOL, "operation": "frames", "folder": str(args.frames), "files": len(paths),
              "range": [first, last], "missing": missing[:200], "missing_count": len(missing),
              "duplicate_numbers": dup_numbers, "padding_widths": pads, "median_bytes": median,
              "size_outliers": size_outliers[:100], "formats": [{"width": k[0], "height": k[1], "channels": k[2],
                                                                "bits": k[3], "count": len(v)} for k, v in shapes.items()],
              "luminance_jumps": pump[:100], "alpha_edge_chatter": chat_rows[:100],
              "duration_s": round(len(paths) / fps, 4) if fps else None}
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- manifests
def picture_size(path):
    try:
        f = header_facts(path)
        return [f.get("width"), f.get("height")]
    except Exception:  # unreadable headers are reported by check, not here
        return [None, None]


def cmd_manifest_build(args):
    paths = list_frames(args.frames, args.pattern)
    out = Path(args.out).resolve()
    rows = []
    for p in paths:
        data = p.read_bytes()
        n, _ = frame_number(p)
        rel = p.resolve().relative_to(out.parent) if p.resolve().is_relative_to(out.parent) else p.resolve()
        rows.append({"frame": n, "path": str(rel).replace("\\", "/"), "bytes": len(data),
                     "sha256": hashlib.sha256(data).hexdigest(), "size": picture_size(p)})
    nums = [r["frame"] for r in rows if r["frame"] is not None]
    manifest = {"kind": "render manifest", "source": str(Path(args.frames).resolve()), "pattern": args.pattern,
                "start_frame": min(nums) if nums else None, "end_frame": max(nums) if nums else None,
                "frames": rows}
    if args.note:
        manifest["note"] = args.note
    write_text(args.out, json.dumps(manifest, indent=1) + "\n", args.force, paths)
    return {"tool": TOOL, "operation": "manifest build", "output": str(args.out), "frames": len(rows),
            "range": [manifest["start_frame"], manifest["end_frame"]], "status": "PASS"}


def cmd_manifest_check(args):
    spec = load_json(args.manifest)
    base = Path(spec.get("base_dir") or Path(args.manifest).resolve().parent)
    if not base.is_absolute():
        base = Path(args.manifest).resolve().parent / base
    frames = spec.get("frames") or []
    findings, rows = [], []
    nums = []
    for i, f in enumerate(frames):
        if not isinstance(f, dict) or "frame" not in f:
            raise ValueError(f"frames[{i}] needs a frame number")
        n = int(f["frame"])
        nums.append(n)
        rec = {"frame": n, "path": f.get("path")}
        if f.get("path"):
            p = Path(f["path"])
            p = p if p.is_absolute() else base / p
            rec["exists"] = p.exists()
            if not p.exists():
                findings.append(finding("FAIL", "missing-file", "a frame named in the manifest is missing", frame=n, path=str(p)))
            else:
                data = p.read_bytes()
                rec["sha256"] = hashlib.sha256(data).hexdigest()
                if f.get("sha256") and f["sha256"].lower() != rec["sha256"]:
                    findings.append(finding("FAIL", "hash-mismatch", "the file on disk is not the one the manifest recorded",
                                            frame=n))
                if f.get("size") and all(f["size"]):
                    got = picture_size(p)
                    if got != f["size"]:
                        findings.append(finding("FAIL", "size-mismatch", "picture size differs from the manifest", frame=n,
                                                expected=f["size"], found=got))
        rows.append(rec)
    start = int(spec.get("start_frame", min(nums) if nums else 0))
    end = int(spec.get("end_frame", max(nums) if nums else start))
    if end < start:
        raise ValueError("end_frame must be >= start_frame")
    missing = sorted(set(range(start, end + 1)) - set(nums))
    dups = sorted({n for n in nums if nums.count(n) > 1})
    if missing:
        findings.append(finding("FAIL", "frame-gap", "the manifest's range has frames with no entry", count=len(missing),
                                frames=missing[:100]))
    if dups:
        findings.append(finding("FAIL", "duplicate-frame", "frame numbers listed twice", frames=dups))
    report = {"tool": TOOL, "operation": "manifest check", "manifest": str(args.manifest), "range": [start, end],
              "frames": len(rows), "missing_frames": missing[:200], "duplicate_frames": dups,
              "notes": {k: spec[k] for k in ("note", "source", "source_version", "rollback") if k in spec}}
    if args.against:
        other = load_json(args.against)
        mine = {int(f["frame"]): f.get("sha256") for f in frames}
        theirs = {int(f["frame"]): f.get("sha256") for f in other.get("frames") or []}
        changed = sorted(n for n in mine if n in theirs and mine[n] and theirs[n] and mine[n] != theirs[n])
        report["against"] = {"manifest": str(args.against), "changed": changed[:500], "changed_count": len(changed),
                             "only_here": sorted(set(mine) - set(theirs))[:200], "only_there": sorted(set(theirs) - set(mine))[:200],
                             "unchanged_count": sum(1 for n in mine if n in theirs and mine[n] == theirs[n])}
        if changed:
            runs, start_run = [], None
            for i, n in enumerate(changed):
                if start_run is None:
                    start_run = n
                if i == len(changed) - 1 or changed[i + 1] != n + 1:
                    runs.append([start_run, n])
                    start_run = None
            report["against"]["changed_runs"] = runs[:100]
            findings.append(finding("PASS", "changed-frames", "frames whose bytes differ from the other manifest: review "
                                    "exactly these, and re-render or roll back only these runs", runs=runs[:20]))
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- return-frame search
def load_sequence(args):
    if args.input:
        frames, durations, _ = decode_animation(args.input)
        times = np.cumsum([0] + durations[:-1]) / 1000.0
        return frames, list(times), [f"#{i}" for i in range(len(frames))]
    paths = list_frames(args.frames, args.pattern)
    frames = [read_image(p)[0] for p in paths]
    fps = finite(args.fps, "fps", 0.001)
    return frames, [i / fps for i in range(len(frames))], [p.name for p in paths]


def small_grey(arr, width=160):
    g = cc.to_grey(cc.split_alpha(arr)[0])
    if g.shape[1] > width:
        g = cc.resize(g, (width, max(1, round(g.shape[0] * width / g.shape[1]))), "box")
    return g


def cmd_return_frame(args):
    frames, times, names = load_sequence(args)
    n = len(frames)
    if n < 4:
        raise ValueError("need at least four frames")
    parts = [p for p in re.split(r"[:,]", str(args.window)) if p.strip()]
    if len(parts) != 2:
        raise ValueError("--window must be start:end as fractions, for example 0.6:1.0")
    lo, hi = float(parts[0]), float(parts[1])
    if not 0 <= lo < hi <= 1:
        raise ValueError("--window fractions must satisfy 0 <= start < end <= 1")
    i0, i1 = max(1, int(math.floor(lo * (n - 1)))), min(n - 1, int(math.ceil(hi * (n - 1))))
    target = int(args.target)
    if not 0 <= target < n:
        raise ValueError("--target outside the sequence")
    smalls = [small_grey(f) for f in frames]
    ref = smalls[target]
    ref_next = smalls[min(target + 1, n - 1)] - ref
    rows = []
    for i in range(i0, i1 + 1):
        if i == target:
            continue
        mismatch = float(np.sqrt(np.mean((smalls[i] - ref) ** 2)))
        nxt = smalls[i + 1] - smalls[i] if i + 1 < n else None
        motion = float(np.sqrt(np.mean((nxt - ref_next) ** 2))) if nxt is not None else None
        rows.append({"frame": i, "name": names[i], "time_s": round(float(times[i]), 4), "mismatch_rms": round(mismatch, 6),
                     "motion_mismatch_rms": None if motion is None else round(motion, 6)})
    rows.sort(key=lambda r: r["mismatch_rms"])
    top = rows[:int(args.top)]
    findings = []
    if top and top[0]["mismatch_rms"] > 0.05:
        findings.append(finding("WARN", "no-close-return", "nothing in the window comes close to the target frame; a cut "
                                "here will pop. Widen the window, cross-fade, or hide the reset", best=top[0]["mismatch_rms"]))
    if top and top[0]["motion_mismatch_rms"] is not None and top[0]["motion_mismatch_rms"] > 2 * max(top[0]["mismatch_rms"], 0.005):
        findings.append(finding("WARN", "velocity-seam", "the best match looks right but moves differently from the start: "
                                "the loop will hitch in motion even though the frames match"))
    report = {"tool": TOOL, "operation": "return-frame", "frames": n, "window_frames": [i0, i1], "target": target,
              "candidates": top, "note": "a cut after candidate N plays target next; check position, motion, exposure "
                                         "and story across the seam at speed"}
    if args.strip and top:
        best = top[0]["frame"]
        pick = [best - 1, best, target, min(target + 1, n - 1)]
        tiles = [frames[max(0, min(n - 1, p))] for p in pick]
        tiles = [np.repeat(t, 3, -1) if t.shape[-1] == 1 else t[..., :3] for t in tiles]
        write_image(args.strip, np.clip(cc.hstack_sheet(tiles, gap=6), 0, 1), force=args.force,
                    sources=[args.input] if args.input else [])
        report["strip"] = {"path": str(args.strip), "panels": ["before candidate", "candidate", "target", "after target"]}
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- self-test
def self_test():
    gone = cc.missing("PIL", "scipy")
    if gone:
        return cc.not_run(TOOL, gone)
    from PIL import Image
    results = {}
    ns = argparse.Namespace
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        rng = np.random.default_rng(4)
        pic = (cc.gaussian(rng.random((60, 90, 3)), 1.5) * 255).clip(0, 255).astype(np.uint8)
        # Headers: JPEG size and sampling (an older manifest left JPEG size empty), PNG, WebP, SVG.
        Image.fromarray(pic).save(tmp / "a.jpg", quality=90, subsampling=2)
        Image.fromarray(pic).save(tmp / "b.jpg", quality=90, subsampling=0, progressive=True)
        j1, j2 = header_facts(tmp / "a.jpg"), header_facts(tmp / "b.jpg")
        assert (j1["width"], j1["height"], j1["chroma_subsampling"]) == (90, 60, "4:2:0"), j1
        assert j2["chroma_subsampling"] == "4:4:4" and j2["progressive"], j2
        p = header_facts(_png_fixture(tmp / "t.png"))
        assert p["width"] == 100 and p["height"] == 20 and p["bit_depth"] == 8 and p["colour_type"] == "RGBA", p
        Image.fromarray(pic).save(tmp / "c.webp", lossless=True)
        w = header_facts(tmp / "c.webp")
        assert (w["width"], w["height"]) == (90, 60), w
        (tmp / "s.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><script/>'
                                   '<image href="https://x/y.png"/><animate/></svg>', encoding="utf-8")
        s = cmd_inspect(ns(input=tmp / "s.svg", contact=None, sample=8, max_width=None, force=False))
        assert s["header"]["script_elements"] == 1 and any(f["code"] == "svg-external" for f in s["findings"])
        results["headers"] = "PASS"
        # OpenEXR header written here by hand: two half channels, ZIP, a data window inside the display window.
        exr = _exr_fixture()
        (tmp / "h.exr").write_bytes(exr)
        e = header_facts(tmp / "h.exr")
        assert e["attributes"]["compression"] == "zip" and [c["name"] for c in e["attributes"]["channels"]] == ["A", "Y"]
        assert (e["width"], e["height"]) == (64, 32) and e["data_window_differs_from_display"], e
        results["exr_header"] = "PASS"
        # Animated GIF with a doubled seam and a 10 ms delay.
        frames = [Image.fromarray(np.full((8, 8, 3), v, np.uint8)) for v in (0, 120, 240, 0)]
        frames[0].save(tmp / "g.gif", save_all=True, append_images=frames[1:], duration=[10, 60, 60, 60], loop=0)
        g = cmd_inspect(ns(input=tmp / "g.gif", contact=tmp / "contact.png", sample=4, max_width=None, force=False))
        codes = {f["code"] for f in g["findings"]}
        assert {"short-delay", "doubled-seam"} <= codes and g["decoded"]["plays"] == "infinite", g
        results["animated"] = "PASS"
        # Frame folder: a gap, a re-encoded outlier, a black frame, a luminance jump, alpha chatter.
        seq = tmp / "seq"
        seq.mkdir()
        yy, xx = np.mgrid[0:40, 0:40]
        for f in range(1001, 1013):
            if f == 1006:
                continue
            a = np.clip((14 + (3 if f in (1009,) else 0) - np.hypot(xx - 20, yy - 20)) / 2, 0, 1)
            col = np.full((40, 40, 3), 0.5) + 0.2 * np.sin(xx / 3.0)[..., None]
            if f == 1004:
                col = col + rng.normal(0, 0.3, col.shape)          # noisy: compresses far worse
            if f == 1010:
                col = col * 0.2
            if f == 1011:
                col, a = col * 0, a * 0
            write_image(seq / f"shot_{f:04d}.png", np.clip(np.concatenate([col, a[..., None]], -1), 0, 1))
        r = cmd_frames(ns(frames=seq, pattern="*.png", expect="1001-1012", size_ratio=2.0, static_mask=None, fps=24.0))
        codes = {f["code"] for f in r["findings"]}
        assert r["missing"] == [1006] and {"missing-frames", "size-outliers", "black-or-empty", "luminance-pumping",
                                           "alpha-edge-chatter"} <= codes, (r["missing"], codes)
        results["frames"] = "PASS"
        # Manifests: build, check clean, then change one frame and diff against the known-good copy.
        b1 = cmd_manifest_build(ns(frames=seq, pattern="*.png", out=tmp / "good.json", note="approved v3", force=False))
        c1 = cmd_manifest_check(ns(manifest=tmp / "good.json", against=None))
        assert c1["missing_frames"] == [1006] and b1["frames"] == 11
        write_image(seq / "shot_1003.png", np.zeros((40, 40, 4)), force=True)
        cmd_manifest_build(ns(frames=seq, pattern="*.png", out=tmp / "new.json", note=None, force=False))
        c2 = cmd_manifest_check(ns(manifest=tmp / "new.json", against=tmp / "good.json"))
        c3 = cmd_manifest_check(ns(manifest=tmp / "good.json", against=None))
        assert c2["against"]["changed"] == [1003] and any(f["code"] == "hash-mismatch" for f in c3["findings"])
        legacy = {"base_dir": str(seq), "start_frame": 1, "end_frame": 3, "frames": [{"frame": 1}, {"frame": 2}, {"frame": 3}]}
        (tmp / "legacy.json").write_text(json.dumps(legacy))
        assert cmd_manifest_check(ns(manifest=tmp / "legacy.json", against=None))["status"] == "PASS"
        results["manifest"] = "PASS"
        # Return frame: a cycle of 24 frames played 1.5 times; frame 24 should match frame 0.
        loop = tmp / "loop"
        loop.mkdir()
        for i in range(36):
            ph = 2 * np.pi * i / 24
            img = 0.5 + 0.4 * np.sin(xx / 4.0 + ph)[..., None] * np.ones(3)
            write_image(loop / f"l_{i:03d}.png", np.clip(img, 0, 1))
        rr = cmd_return_frame(ns(frames=loop, input=None, pattern="*.png", fps=24.0, window="0.5:1.0", target=0, top=3,
                                 strip=tmp / "strip.png", force=False))
        assert rr["candidates"][0]["frame"] == 24 and rr["candidates"][0]["mismatch_rms"] < 0.01, rr["candidates"]
        results["return_frame"] = "PASS"
        try:
            cmd_manifest_build(ns(frames=seq, pattern="*.png", out=tmp / "good.json", note=None, force=False))
            raise AssertionError("overwrite was not refused")
        except FileExistsError:
            pass
        results["overwrite_refused"] = "PASS"
    return {"tool": TOOL, "status": "PASS", "checks": results}


def _png_fixture(path):
    from PIL import Image
    Image.new("RGBA", (100, 20), (10, 20, 30, 128)).save(path)
    return path


def _exr_fixture():
    def attr(name, kind, value):
        return name.encode() + b"\0" + kind.encode() + b"\0" + struct.pack("<i", len(value)) + value
    chl = b"".join(n.encode() + b"\0" + struct.pack("<iiii", 1, 0, 1, 1) for n in ("A", "Y")) + b"\0"
    header = (attr("channels", "chlist", chl) + attr("compression", "compression", bytes([3]))
              + attr("dataWindow", "box2i", struct.pack("<iiii", 8, 4, 71, 35))
              + attr("displayWindow", "box2i", struct.pack("<iiii", 0, 0, 79, 39))
              + attr("lineOrder", "lineOrder", bytes([0])) + attr("pixelAspectRatio", "float", struct.pack("<f", 1.0))
              + b"\0")
    return b"\x76\x2f\x31\x01" + struct.pack("<I", 2) + header


# ---------------------------------------------------------------- command line
def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    sub = parser.add_subparsers(dest="command")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--report", help="also write the JSON report here")
    common.add_argument("--force", action="store_true", help="replace existing output files")
    p = sub.add_parser("inspect", parents=[common], help="what a media file really is")
    p.add_argument("--input", required=True)
    p.add_argument("--contact", help="write evenly spaced decoded frames side by side")
    p.add_argument("--sample", type=int, default=8)
    p.add_argument("--max-width", type=int, help="warn above this width")
    p = sub.add_parser("frames", parents=[common], help="completeness and consistency of a frame folder")
    p.add_argument("--frames", required=True)
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--expect", help="FIRST-LAST frame numbers that must all be present")
    p.add_argument("--size-ratio", type=float, default=3.0, help="flag files more than this many times the median size, or less than 1/that")
    p.add_argument("--static-mask", help="matte of areas that should not change between frames")
    p.add_argument("--fps", type=float)
    p = sub.add_parser("manifest", parents=[common], help="build or check a hashed render manifest")
    msub = p.add_subparsers(dest="action")
    b = msub.add_parser("build", parents=[common])
    b.add_argument("--frames", required=True)
    b.add_argument("--pattern", default="*.png")
    b.add_argument("--out", required=True)
    b.add_argument("--note", help="free text kept in the manifest (version, settings, approval)")
    c = msub.add_parser("check", parents=[common])
    c.add_argument("manifest")
    c.add_argument("--against", help="another manifest to list changed frames against")
    p = sub.add_parser("return-frame", parents=[common], help="late frames that best return to the start")
    p.add_argument("--frames")
    p.add_argument("--input", help="an animated GIF, APNG or WebP instead of a folder")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--window", default="0.5:1.0", help="fraction of the sequence to search, start:end")
    p.add_argument("--target", type=int, default=0, help="frame index the cut should return to")
    p.add_argument("--top", type=int, default=5)
    p.add_argument("--strip", help="write before-candidate, candidate, target, after-target side by side")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        result = self_test()
        emit_json(result)
        return 0 if result["status"] in ("PASS", "NOT RUN") else 1
    if not args.command:
        parser.error("choose a subcommand or --self-test")
    gone = cc.missing("PIL")
    if gone:
        emit_json(cc.not_run(TOOL, gone, {"operation": args.command}))
        return 0
    try:
        if args.command == "manifest":
            if args.action == "build":
                report = cmd_manifest_build(args)
            elif args.action == "check":
                report = cmd_manifest_check(args)
            else:
                raise ValueError("manifest needs build or check")
        elif args.command == "return-frame":
            if not (args.frames or args.input):
                raise ValueError("give --frames or --input")
            report = cmd_return_frame(args)
        else:
            report = {"inspect": cmd_inspect, "frames": cmd_frames}[args.command](args)
    except (ValueError, FileExistsError, FileNotFoundError, OSError, struct.error, ET.ParseError) as exc:
        emit_json({"tool": TOOL, "operation": args.command, "status": "FAIL", "error": str(exc)})
        return 2
    emit_json(report, getattr(args, "report", None), args.force)
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())

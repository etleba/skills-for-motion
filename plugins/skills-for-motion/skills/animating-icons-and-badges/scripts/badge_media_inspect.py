#!/usr/bin/env python3
"""Inspect badge media at the container level: GIF, PNG/APNG, WebP, JPEG and SVG.

Reports dimensions, frame count, per-frame delays, total duration, loop/play-count fields,
palette and transparency (GIF), colour metadata (PNG), and a Pillow decode cross-check
when Pillow is installed. Flags timing and playback choices that change how a badge
behaves on real hosts: sub-20 ms GIF delays, infinite loops, very long motion, byte size.

Usage:
  badge_media_inspect.py FILE [FILE ...] [--expect-width W --expect-height H]
                         [--max-bytes N] [--allow-infinite] [--output report.json [--force]]
  badge_media_inspect.py --self-test

This reads containers; it does not judge how the motion looks. Exit code 1 when any file FAILs.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import struct
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _compact_io import emit_json, finding, overall  # noqa: E402

GIF_MIN_SAFE_DELAY_MS = 20


def _gif(data):
    if len(data) < 13:
        raise ValueError("truncated GIF header")
    width, height, packed = struct.unpack("<HHB", data[6:11])
    pos = 13
    global_palette = 2 ** ((packed & 7) + 1) if packed & 0x80 else 0
    pos += 3 * global_palette
    frames, pending, loop_field, truncated = [], None, None, False
    while pos < len(data):
        block = data[pos]
        if block == 0x3B:
            break
        if block == 0x21:
            if pos + 2 > len(data):
                truncated = True
                break
            label = data[pos + 1]
            pos += 2
            if label == 0xF9 and pos + 6 <= len(data) and data[pos] == 4:
                flags = data[pos + 1]
                delay_cs = struct.unpack("<H", data[pos + 2:pos + 4])[0]
                pending = {"delay_cs": delay_cs, "disposal": (flags >> 2) & 7,
                           "transparent_index": data[pos + 4] if flags & 1 else None}
            elif label == 0xFF and pos + 12 <= len(data) and data[pos] == 11:
                ident = data[pos + 1:pos + 12]
                sub = pos + 12
                if ident in (b"NETSCAPE2.0", b"ANIMEXTS1.0") and sub + 4 <= len(data) and data[sub] == 3 and data[sub + 1] == 1:
                    loop_field = struct.unpack("<H", data[sub + 2:sub + 4])[0]
            while pos < len(data) and data[pos] != 0:
                pos += data[pos] + 1
            pos += 1
            continue
        if block == 0x2C:
            if pos + 10 > len(data):
                truncated = True
                break
            fx, fy, fw, fh, fpacked = struct.unpack("<HHHHB", data[pos + 1:pos + 10])
            pos += 10
            local_palette = 2 ** ((fpacked & 7) + 1) if fpacked & 0x80 else 0
            pos += 3 * local_palette + 1
            while pos < len(data) and data[pos] != 0:
                pos += data[pos] + 1
            pos += 1
            frame = {"x": fx, "y": fy, "width": fw, "height": fh, "local_palette": local_palette}
            frame.update(pending or {"delay_cs": 0, "disposal": 0, "transparent_index": None})
            frames.append(frame)
            pending = None
            continue
        truncated = True
        break
    if pos >= len(data):
        truncated = True
    delays = [f["delay_cs"] * 10 for f in frames]
    if loop_field is None:
        loop = {"field": None, "plays": 1, "infinite": False,
                "note": "no NETSCAPE loop extension: browsers play once"}
    elif loop_field == 0:
        loop = {"field": 0, "plays": None, "infinite": True}
    else:
        loop = {"field": loop_field, "plays": loop_field + 1, "infinite": False,
                "note": "browsers commonly play the loop field + 1 times; confirm on the target host"}
    return {"format": "GIF", "width": width, "height": height, "frame_count": len(frames),
            "animated": len(frames) > 1, "delays_ms": delays, "total_duration_ms": sum(delays),
            "loop": loop, "global_palette": global_palette,
            "local_palettes": sum(1 for f in frames if f["local_palette"]),
            "transparency": any(f["transparent_index"] is not None for f in frames),
            "disposal_methods": sorted({f["disposal"] for f in frames}), "truncated": truncated}


def _png(data):
    pos, chunks, record = 8, [], {"format": "PNG"}
    actl, fctl, idat_seen, default_in_animation = None, [], False, False
    colour_chunks = set()
    while pos + 8 <= len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        if len(body) < length:
            record["truncated"] = True
            break
        chunks.append(kind.decode("latin-1"))
        if kind == b"IHDR":
            record["width"], record["height"] = struct.unpack(">II", body[:8])
            record["bit_depth"], record["colour_type"] = body[8], body[9]
        elif kind == b"acTL":
            actl = struct.unpack(">II", body[:8])
        elif kind == b"fcTL":
            seq, fw, fh, fx, fy, num, den, dispose, blend = struct.unpack(">IIIIIHHBB", body[:26])
            fctl.append({"width": fw, "height": fh, "x": fx, "y": fy,
                         "delay_ms": 1000.0 * num / (den or 100), "dispose": dispose, "blend": blend})
            if not idat_seen:
                default_in_animation = True
        elif kind == b"IDAT":
            idat_seen = True
        elif kind in (b"iCCP", b"sRGB", b"gAMA", b"cHRM", b"cICP"):
            colour_chunks.add(kind.decode())
        elif kind == b"IEND":
            break
        pos += 12 + length
    record["colour_metadata"] = sorted(colour_chunks)
    record["has_alpha"] = record.get("colour_type") in (4, 6) or "tRNS" in chunks
    if actl:
        num_frames, num_plays = actl
        record.update({"format": "APNG", "animated": num_frames > 1, "frame_count": num_frames,
                       "delays_ms": [round(f["delay_ms"], 3) for f in fctl],
                       "total_duration_ms": round(sum(f["delay_ms"] for f in fctl), 3),
                       "default_image_in_animation": default_in_animation,
                       "loop": {"field": num_plays, "plays": num_plays or None, "infinite": num_plays == 0},
                       "dispose_ops": sorted({f["dispose"] for f in fctl}),
                       "blend_ops": sorted({f["blend"] for f in fctl})})
        if len(fctl) != num_frames:
            record["frame_control_mismatch"] = {"acTL": num_frames, "fcTL": len(fctl)}
    else:
        record.update({"animated": False, "frame_count": 1, "delays_ms": [], "total_duration_ms": 0,
                       "loop": None})
    return record


def _webp(data):
    record = {"format": "WEBP", "width": None, "height": None, "animated": False, "frame_count": 1,
              "delays_ms": [], "total_duration_ms": 0, "loop": None, "has_alpha": False}
    pos, delays = 12, []
    while pos + 8 <= len(data):
        kind = data[pos:pos + 4]
        size = int.from_bytes(data[pos + 4:pos + 8], "little")
        body = data[pos + 8:pos + 8 + size]
        if len(body) < size:
            record["truncated"] = True
            break
        if kind == b"VP8X" and size >= 10:
            record["animated"] = bool(body[0] & 0x02)
            record["has_alpha"] = bool(body[0] & 0x10)
            record["width"] = 1 + int.from_bytes(body[4:7], "little")
            record["height"] = 1 + int.from_bytes(body[7:10], "little")
        elif kind == b"VP8L" and size >= 5 and body[0] == 0x2F:
            bits = int.from_bytes(body[1:5], "little")
            record["width"], record["height"] = (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        elif kind == b"VP8 " and size >= 10 and body[3:6] == b"\x9d\x01\x2a":
            record["width"] = int.from_bytes(body[6:8], "little") & 0x3FFF
            record["height"] = int.from_bytes(body[8:10], "little") & 0x3FFF
        elif kind == b"ANIM" and size >= 6:
            loop_count = int.from_bytes(body[4:6], "little")
            record["loop"] = {"field": loop_count, "plays": loop_count or None, "infinite": loop_count == 0}
        elif kind == b"ANMF" and size >= 16:
            delays.append(int.from_bytes(body[12:15], "little"))
        pos += 8 + size + (size & 1)
    if delays:
        record.update({"animated": True, "frame_count": len(delays), "delays_ms": delays,
                       "total_duration_ms": sum(delays)})
    return record


def _jpeg(data):
    pos = 2
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            pos += 1
            continue
        marker = data[pos + 1]
        length = struct.unpack(">H", data[pos + 2:pos + 4])[0]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3) and pos + 9 <= len(data):
            height, width = struct.unpack(">HH", data[pos + 5:pos + 9])
            return {"format": "JPEG", "width": width, "height": height, "animated": False, "frame_count": 1,
                    "delays_ms": [], "total_duration_ms": 0, "loop": None}
        pos += 2 + length
    return {"format": "JPEG", "width": None, "height": None, "animated": False, "frame_count": 1}


def _length(value):
    if value is None:
        return None
    match = re.fullmatch(r"\s*([0-9]*\.?[0-9]+(?:[eE][-+]?\d+)?)\s*(px)?\s*", value)
    return float(match.group(1)) if match else None


def _svg(text):
    root = re.search(r"<svg\b([^>]*)>", text, re.I | re.S)
    attrs = root.group(1) if root else ""

    def attr(name):
        found = re.search(r'\b' + name + r'\s*=\s*["\']([^"\']*)["\']', attrs)
        return found.group(1) if found else None

    view_box = attr("viewBox")
    width, height = _length(attr("width")), _length(attr("height"))
    if (width is None or height is None) and view_box:
        parts = [float(p) for p in re.split(r"[\s,]+", view_box.strip()) if p]
        if len(parts) == 4:
            width = width if width is not None else parts[2]
            height = height if height is not None else parts[3]
    smil = bool(re.search(r"<(animate|animateTransform|animateMotion|set)\b", text))
    css = bool(re.search(r"@keyframes|animation\s*:|animation-name\s*:", text))
    infinite = bool(re.search(r'repeat(Count|Dur)\s*=\s*["\']indefinite', text)) or \
        bool(re.search(r"animation(-iteration-count)?\s*:[^;}]*\binfinite\b", text))
    return {"format": "SVG", "width": width, "height": height, "viewBox": view_box,
            "animated": smil or css, "animation": {"smil": smil, "css": css, "infinite": infinite},
            "frame_count": None, "delays_ms": [], "total_duration_ms": None,
            "loop": {"infinite": True} if infinite else None,
            "note": "dimensions from width/height or viewBox; run badge_svg_lint.py for timing and host checks"}


def inspect_bytes(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return _png(data)
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return _gif(data)
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return _webp(data)
    if data[:3] == b"\xff\xd8\xff":
        return _jpeg(data)
    head = data[:4096].decode("utf-8", errors="ignore")
    if re.search(r"<svg\b", head, re.I):
        return _svg(data.decode("utf-8", errors="replace"))
    return {"format": "UNKNOWN", "width": None, "height": None, "animated": None}


def _pillow_check(path):
    try:
        from PIL import Image
    except ImportError:
        return {"decoded": None, "reason": "Pillow not installed"}
    try:
        with Image.open(path) as image:
            count = getattr(image, "n_frames", 1)
            durations = []
            for index in range(count):
                image.seek(index)
                durations.append(image.info.get("duration"))
                image.load()
            check = {"decoded": True, "frame_count": count, "size": list(image.size), "mode": image.mode}
            if any(d is not None for d in durations):
                check["durations_ms"] = durations
            return check
    except Exception as exc:  # report, do not hide
        return {"decoded": False, "error": f"{type(exc).__name__}: {exc}"}


def inspect_path(path, expect_width=None, expect_height=None, max_bytes=None, allow_infinite=False):
    path = Path(path)
    data = path.read_bytes()
    record = inspect_bytes(data)
    record.update({"path": str(path), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
    findings = []
    if record["format"] == "UNKNOWN":
        findings.append(finding("FAIL", "unknown-format", "not a GIF, PNG/APNG, WebP, JPEG or SVG file"))
    if record.get("truncated"):
        findings.append(finding("FAIL", "truncated", "container ended before its declared structure was complete"))
    if record["format"] not in ("SVG", "UNKNOWN"):
        record["decode_check"] = _pillow_check(path)
        check = record["decode_check"]
        if check.get("decoded") is False:
            findings.append(finding("FAIL", "decode-failure", "Pillow could not decode every frame", error=check["error"]))
        elif check.get("decoded") and record.get("frame_count") and check["frame_count"] != record["frame_count"]:
            findings.append(finding("WARN", "frame-count-disagrees", "container frame count differs from decoded count",
                                    container=record["frame_count"], decoded=check["frame_count"]))
    if record["format"] == "GIF":
        short = [i for i, d in enumerate(record["delays_ms"]) if d < GIF_MIN_SAFE_DELAY_MS]
        if record["animated"] and short:
            findings.append(finding("WARN", "gif-short-delay",
                                    "GIF delays under 20 ms are commonly raised to about 100 ms by browsers, slowing the animation",
                                    frames=short[:50], count=len(short)))
    loop = record.get("loop") or {}
    if record.get("animated") and loop.get("infinite") and not allow_infinite:
        findings.append(finding("WARN", "infinite-loop",
                                "animation repeats forever; a badge normally plays a finite number of times and settles"))
    total = record.get("total_duration_ms")
    if record.get("animated") and total is not None:
        plays = loop.get("plays")
        exposure = None if loop.get("infinite") else total * (plays or 1)
        record["motion_exposure_ms"] = exposure
        if exposure is None or exposure > 5000:
            findings.append(finding("WARN", "long-motion",
                                    "auto-playing motion lasting over 5 s needs a pause, stop or hide mechanism (WCAG 2.2.2) or a shorter finite run",
                                    exposure_ms=exposure))
    if max_bytes is not None and len(data) > max_bytes:
        findings.append(finding("FAIL", "over-budget", "file exceeds byte budget", bytes=len(data), budget=max_bytes))
    for name, expected, actual in (("width", expect_width, record.get("width")), ("height", expect_height, record.get("height"))):
        if expected is not None and actual is not None and abs(float(actual) - float(expected)) > 1e-6:
            findings.append(finding("FAIL", f"{name}-mismatch", f"{name} differs from expectation", expected=expected, actual=actual))
    return {"media": record, "status": overall(findings), "findings": findings}


def _self_test():
    import os
    gif89 = bytes.fromhex(
        "474946383961" "0200" "0100" "80" "00" "00"
        "000000" "ffffff"
        "21ff0b" + b"NETSCAPE2.0".hex() + "03010200" "00"
        "21f904" "04" "0100" "00" "00"
        "2c" "0000" "0000" "0200" "0100" "00" "02" "0244" "01" "00"
        "21f904" "04" "0a00" "00" "00"
        "2c" "0000" "0000" "0200" "0100" "00" "02" "0244" "01" "00"
        "3b")
    record = _gif(gif89)
    assert record["frame_count"] == 2 and record["delays_ms"] == [10, 100], record
    assert record["loop"]["field"] == 2 and record["loop"]["plays"] == 3 and record["global_palette"] == 2
    assert not record["truncated"]
    results = {"gif_parse": "PASS"}
    svg = _svg('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 20"><rect><animate attributeName="x" dur="1s" repeatCount="indefinite"/></rect></svg>')
    assert svg["width"] == 120 and svg["animation"]["infinite"]
    results["svg_parse"] = "PASS"
    try:
        from PIL import Image
    except ImportError:
        results["pillow_roundtrip"] = "NOT RUN (Pillow absent)"
        return {"status": "PASS", "results": results}
    with tempfile.TemporaryDirectory() as tmp:
        frames = [Image.new("RGBA", (24, 12), (i * 60, 40, 200 - i * 50, 255)) for i in range(4)]
        gif_path = os.path.join(tmp, "b.gif")
        frames[0].save(gif_path, save_all=True, append_images=frames[1:], duration=[10, 80, 80, 400], loop=1)
        report = inspect_path(gif_path)
        assert report["media"]["frame_count"] == 4 and report["media"]["loop"]["plays"] == 2, report
        assert any(f["code"] == "gif-short-delay" for f in report["findings"])
        apng_path = os.path.join(tmp, "b.png")
        frames[0].save(apng_path, save_all=True, append_images=frames[1:], duration=[100, 100, 100, 700], loop=1)
        report = inspect_path(apng_path, expect_width=24, expect_height=12)
        media = report["media"]
        assert media["format"] == "APNG" and media["loop"]["plays"] == 1 and media["total_duration_ms"] == 1000, media
        assert report["status"] == "PASS", report
        webp_path = os.path.join(tmp, "b.webp")
        frames[0].save(webp_path, save_all=True, append_images=frames[1:], duration=[100, 100, 100, 700], loop=0, lossless=True)
        report = inspect_path(webp_path)
        assert report["media"]["format"] == "WEBP" and report["media"]["loop"]["infinite"], report
        assert any(f["code"] == "infinite-loop" for f in report["findings"])
        still = os.path.join(tmp, "s.png")
        frames[0].save(still)
        assert inspect_path(still, expect_width=30)["status"] == "FAIL"
        results["pillow_roundtrip"] = "PASS"
    return {"status": "PASS", "results": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*")
    parser.add_argument("--expect-width", type=float)
    parser.add_argument("--expect-height", type=float)
    parser.add_argument("--max-bytes", type=int)
    parser.add_argument("--allow-infinite", action="store_true", help="do not warn about infinite loops")
    parser.add_argument("--output", help="also write the JSON report here")
    parser.add_argument("--force", action="store_true", help="replace an existing --output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        emit_json(_self_test())
        return 0
    if not args.files:
        parser.error("give at least one media file or --self-test")
    reports = [inspect_path(f, args.expect_width, args.expect_height, args.max_bytes, args.allow_infinite) for f in args.files]
    result = {"tool": "badge_media_inspect", "status": overall([{"status": r["status"]} for r in reports]), "files": reports}
    emit_json(result, args.output, args.force, sources=args.files)
    return 1 if result["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())

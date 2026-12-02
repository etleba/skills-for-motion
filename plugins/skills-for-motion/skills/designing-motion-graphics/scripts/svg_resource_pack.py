#!/usr/bin/env python3
"""Check and package the resources an SVG animation depends on, so it plays after it is moved.

  check   every image, external use, stylesheet url() and font the SVG refers to: embedded or linked, resolvable
          from the file's folder, and for raster images the pixels available against the pixels the display
          needs (size on screen at --output-size, times --dpr); under-sampled images blur, over-sampled ones
          waste bytes and decode time
  inline  write a self-contained copy: linked rasters become data URIs, downscaled to the footprint the display
          needs (never upscaled), re-encoded as PNG, JPEG or WebP, with sizes before and after

Embedding trades self-containment against duplication, file size and decoder behaviour, so inline reports the
cost. A relative link that resolves on this machine is not evidence it resolves on the target. Exit 0 for PASS or
WARN, 1 for FAIL (an unresolvable link), 2 for invalid input. Output is written only to --output, never replaced
without --force and never over the input.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import math
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _mg_core as core  # noqa: E402

TOOL = "svg_resource_pack"
SVG_NS = "http://www.w3.org/2000/svg"
XLINK = "http://www.w3.org/1999/xlink"
ET.register_namespace("", SVG_NS)
ET.register_namespace("xlink", XLINK)
_URL = re.compile(r"url\(\s*['\"]?([^)'\"\s]+)['\"]?\s*\)")
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".gif": "image/gif", ".svg": "image/svg+xml",
        ".woff": "font/woff", ".woff2": "font/woff2", ".ttf": "font/ttf", ".otf": "font/otf"}


def _local(tag):
    return tag.split("}")[-1]


def _href_key(el):
    for k in el.attrib:
        if k == "href" or k.endswith("}href"):
            return k
    return None


def _is_remote(h):
    return "://" in h or h.startswith("//")


def _display_scale(root, el, parent, output_size):
    """Pixels per user unit for an element: output size over viewBox, times scale of ancestor transforms."""
    vb = root.attrib.get("viewBox")
    sx = sy = 1.0
    if vb and output_size:
        v = [float(x) for x in re.split(r"[\s,]+", vb.strip())]
        sx, sy = output_size[0] / v[2], output_size[1] / v[3]
    m = np.eye(3)
    cur, chain = el, []
    while cur is not None:
        chain.append(cur)
        cur = parent.get(cur)
    for node in reversed(chain):
        if node.attrib.get("transform"):
            m = m @ core.parse_transform(node.attrib["transform"])
    parts = core.matrix_parts(m)
    return sx * parts["sx"], sy * abs(parts["sy"])


def _num(v):
    if v is None:
        return None
    m = re.match(r"\s*([-+]?(?:\d+\.?\d*|\.\d+))", v)
    return float(m.group(1)) if m else None


def inspect(path, output_size=None, dpr=2.0):
    p = Path(path)
    tree = ET.parse(p)
    root = tree.getroot()
    parent = {c: q for q in root.iter() for c in q}
    findings, items = [], []
    base = p.parent
    for el in root.iter():
        tag = _local(el.tag)
        key = _href_key(el)
        href = el.attrib.get(key) if key else None
        if tag == "image" and href:
            item = {"kind": "image", "id": el.attrib.get("id"), "embedded": href.startswith("data:")}
            w, h = _num(el.attrib.get("width")), _num(el.attrib.get("height"))
            if item["embedded"]:
                head = href.split(",", 1)[0]
                item["bytes"] = int(len(href.split(",", 1)[1]) * 3 / 4) if "," in href else 0
                item["mime"] = head[5:].split(";")[0]
                raw = base64.b64decode(href.split(",", 1)[1]) if ";base64" in head else None
                natural = None
                if raw:
                    from PIL import Image
                    try:
                        with Image.open(io.BytesIO(raw)) as im:
                            natural = im.size
                    except Exception:
                        natural = None
            elif _is_remote(href):
                item.update({"remote": True, "href": href})
                findings.append(core.finding("WARN", "remote-image", f"image {item['id'] or ''} loads {href}; image-embedded SVG blocks external loads and the link can die", href=href))
                natural = None
            else:
                target = (base / href).resolve()
                item.update({"href": href, "resolved": str(target), "exists": target.exists()})
                if not target.exists():
                    findings.append(core.finding("FAIL", "missing-image", f"image link {href!r} does not resolve from {base}", href=href))
                    natural = None
                else:
                    item["bytes"] = target.stat().st_size
                    from PIL import Image
                    try:
                        with Image.open(target) as im:
                            natural = im.size
                    except Exception:
                        natural = None
                findings.append(core.finding("WARN", "linked-image", f"image {href!r} is linked: it moves separately from the SVG; inline it or ship it beside the SVG", href=href))
            if natural:
                item["natural_px"] = list(natural)
            if natural and w and h:
                sx, sy = _display_scale(root, el, parent, output_size)
                need = (w * sx * dpr, h * sy * dpr)
                item["display_size"] = [w, h]
                item["needed_px"] = [round(need[0], 1), round(need[1], 1)]
                ratio = natural[0] / need[0] if need[0] else None
                item["sampling_ratio"] = round(ratio, 3) if ratio else None
                if ratio and ratio < 0.9:
                    findings.append(core.finding("WARN", "under-sampled-image", f"image {item['id'] or href[:30]!r} has {natural[0]} px for {need[0]:.0f} px of display at dpr {dpr:g}; it will look soft", ratio=ratio))
                if ratio and ratio > 3.0:
                    findings.append(core.finding("WARN", "over-sampled-image", f"image {item['id'] or href[:30]!r} has {ratio:.1f}x the pixels it can show; downscale it to cut size and decode time", ratio=ratio))
            items.append(item)
        elif tag == "use" and href and not href.startswith("#"):
            items.append({"kind": "external-use", "href": href})
            findings.append(core.finding("WARN", "external-use", f"<use> pulls {href}; inline the referenced element so the file stands alone", href=href))
        elif tag == "style" and el.text:
            for m in _URL.finditer(el.text):
                u = m.group(1)
                if u.startswith("#") or u.startswith("data:"):
                    continue
                kind = "font" if re.search(r"\.(woff2?|ttf|otf)", u, re.I) else "css-url"
                items.append({"kind": kind, "href": u})
                findings.append(core.finding("WARN", "external-css-resource", f"stylesheet loads {u}; an image-embedded SVG will not fetch it. Convert text to outlines or embed the font subset", href=u))
    return {"tool": TOOL, "command": "check", "status": core.overall(findings), "file": str(p), "resources": items, "findings": findings,
            "assumptions": {"output_size": output_size, "dpr": dpr},
            "note": "Resolving here does not prove it resolves on the delivery host: test the packaged file in the real target."}


def _encode(img, fmt, quality):
    buf = io.BytesIO()
    if fmt == "jpeg":
        img.convert("RGB").save(buf, "JPEG", quality=quality, optimize=True)
    elif fmt == "webp":
        img.save(buf, "WEBP", quality=quality, method=4)
    else:
        img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def inline(path, output, force, output_size=None, dpr=2.0, fmt="png", quality=85, max_bytes=None):
    from PIL import Image
    p = Path(path)
    rep = inspect(path, output_size, dpr)
    tree = ET.parse(p)
    root = tree.getroot()
    parent = {c: q for q in root.iter() for c in q}
    before, after, done = 0, 0, []
    for el in root.iter():
        if _local(el.tag) != "image":
            continue
        key = _href_key(el)
        href = el.attrib.get(key) if key else None
        if not href or href.startswith("data:") or _is_remote(href):
            continue
        target = (p.parent / href).resolve()
        if not target.exists():
            raise ValueError(f"cannot inline {href!r}: file not found")
        raw = target.read_bytes()
        before += len(raw)
        with Image.open(target) as im:
            im.load()
            img = im.copy()
        w, h = _num(el.attrib.get("width")), _num(el.attrib.get("height"))
        if w and h:
            sx, sy = _display_scale(root, el, parent, output_size)
            need_w, need_h = int(math.ceil(w * sx * dpr)), int(math.ceil(h * sy * dpr))
            if img.width > need_w * 1.05 and need_w > 0:
                img = img.resize((need_w, max(1, int(round(img.height * need_w / img.width)))), Image.LANCZOS)
        data = _encode(img, fmt, quality)
        after += len(data)
        mime = {"png": "image/png", "jpeg": "image/jpeg", "webp": "image/webp"}[fmt]
        el.attrib[key] = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
        done.append({"href": href, "bytes_before": len(raw), "bytes_embedded": len(data), "pixels": list(img.size)})
    xml = ET.tostring(root, encoding="unicode")
    text = '<?xml version="1.0" encoding="UTF-8"?>\n' + xml + "\n"
    findings = [f for f in rep["findings"] if f["code"] not in ("linked-image",)]
    if max_bytes and len(text.encode("utf-8")) > max_bytes:
        findings.append(core.finding("WARN", "large-file", f"the inlined SVG is {len(text) / 1024:.0f} KiB, above the {max_bytes / 1024:.0f} KiB you set; base64 adds a third to every image"))
    out = core.write_text(output, text, force, sources=[path])
    return {"tool": TOOL, "command": "inline", "status": core.overall(findings), "output": out, "images_inlined": done, "bytes_images_before": before,
            "bytes_images_after": after, "svg_bytes": len(text.encode("utf-8")), "findings": findings,
            "note": "Embedded data adds about a third in base64 and duplicates an image used twice; use one <image> inside <defs> and <use> it when an image repeats."}


def self_test():
    import tempfile
    from PIL import Image
    checks = {}
    with tempfile.TemporaryDirectory() as d:
        D = Path(d)
        Image.new("RGB", (400, 300), (200, 30, 30)).save(D / "big.png")
        Image.new("RGB", (20, 20), (30, 30, 200)).save(D / "small.png")
        svg = (f'<svg xmlns="{SVG_NS}" xmlns:xlink="{XLINK}" viewBox="0 0 100 100"><style>@font-face{{src:url(fonts/a.woff2)}}</style>'
               '<image id="a" href="big.png" x="0" y="0" width="50" height="50"/>'
               '<g transform="scale(2)"><image id="b" xlink:href="small.png" width="40" height="40"/></g>'
               '<image id="c" href="gone.png" width="10" height="10"/><image id="r" href="https://example.com/x.png" width="10" height="10"/>'
               '<use href="other.svg#icon"/></svg>')
        (D / "a.svg").write_text(svg)
        rep = inspect(D / "a.svg", (100, 100), 2.0)
        codes = [f["code"] for f in rep["findings"]]
        res = {r.get("id"): r for r in rep["resources"] if r["kind"] == "image"}
        checks["over-sampled image: 400 px for 100 px needed"] = "over-sampled-image" in codes and abs(res["a"]["sampling_ratio"] - 4.0) < 0.01
        checks["under-sampled image under a scale transform"] = "under-sampled-image" in codes and abs(res["b"]["needed_px"][0] - 160) < 0.5
        checks["missing and remote links found"] = "missing-image" in codes and "remote-image" in codes and rep["status"] == "FAIL"
        checks["external use and font url found"] = "external-use" in codes and "external-css-resource" in codes
        (D / "ok.svg").write_text(svg.replace('<image id="c" href="gone.png" width="10" height="10"/>', "").replace('<image id="r" href="https://example.com/x.png" width="10" height="10"/>', ""))
        out = inline(D / "ok.svg", D / "packed.svg", False, (100, 100), 2.0)
        packed = ET.parse(D / "packed.svg").getroot()
        imgs = [e for e in packed.iter() if _local(e.tag) == "image"]
        a_href = next(e.attrib["href"] for e in imgs if e.attrib.get("id") == "a")
        raw = base64.b64decode(a_href.split(",", 1)[1])
        with Image.open(io.BytesIO(raw)) as im:
            side = im.size
        checks["inline: downscaled to the needed footprint, data URI"] = a_href.startswith("data:image/png;base64,") and side == (100, 75)
        checks["inline: the small image is not upscaled"] = next(r for r in out["images_inlined"] if r["href"] == "small.png")["pixels"] == [20, 20]
        try:
            inline(D / "ok.svg", D / "packed.svg", False)
            checks["inline refuses to overwrite"] = False
        except FileExistsError:
            checks["inline refuses to overwrite"] = True
        try:
            inline(D / "ok.svg", D / "ok.svg", True)
            checks["inline refuses to overwrite its input"] = False
        except ValueError:
            checks["inline refuses to overwrite its input"] = True
    bad = [k for k, v in checks.items() if not v]
    print(json.dumps({"tool": TOOL, "self_test": "ok" if not bad else "failed", "checks": len(checks), "failed": bad}))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and print a summary")
    sub = ap.add_subparsers(dest="command")
    for name in ("check", "inline"):
        p = sub.add_parser(name)
        p.add_argument("svg", help="the SVG file")
        p.add_argument("--output-size", help="WxH the SVG is displayed at, in CSS px (default: its viewBox size)")
        p.add_argument("--dpr", type=float, default=2.0, help="device pixel ratio to cover (default 2)")
        if name == "check":
            p.add_argument("--output", help="also write the JSON report here")
            p.add_argument("--force", action="store_true")
        else:
            p.add_argument("--output", required=False, help="the self-contained SVG to write")
            p.add_argument("--force", action="store_true")
            p.add_argument("--format", choices=["png", "jpeg", "webp"], default="png")
            p.add_argument("--quality", type=int, default=85)
            p.add_argument("--max-bytes", type=int, help="warn above this SVG size")
    a = ap.parse_args(argv)
    try:
        if a.self_test:
            return self_test()
        if not a.command:
            ap.error("choose check, inline or --self-test")
        size = tuple(float(v) for v in a.output_size.lower().split("x")) if a.output_size else None
        if size is None:
            root = ET.parse(a.svg).getroot()
            vb = root.attrib.get("viewBox")
            if vb:
                v = [float(x) for x in re.split(r"[\s,]+", vb.strip())]
                size = (v[2], v[3])
        if a.command == "check":
            rep = inspect(a.svg, size, a.dpr)
            core.emit_json(rep, a.output, a.force, sources=[a.svg])
        else:
            if not a.output:
                ap.error("inline needs --output")
            rep = inline(a.svg, a.output, a.force, size, a.dpr, a.format, a.quality, a.max_bytes)
            core.emit_json(rep)
        return core.exit_code(rep)
    except (ValueError, OSError, KeyError, ET.ParseError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

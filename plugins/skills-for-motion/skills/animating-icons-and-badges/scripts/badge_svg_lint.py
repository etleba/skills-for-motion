#!/usr/bin/env python3
"""Lint an SVG badge for the host it will be shown in, its animation timing and its settled state.

Checks, for an image embed (README <img>, Markdown image, CSS background) by default:
- scripts, event-handler attributes, foreignObject and inner links, which image hosts block or ignore;
- external resources (http/relative hrefs, CSS url(), @import, @font-face), which image hosts do not load;
- SMIL timing: dur, begin, repeatCount/repeatDur, total run length, infinite repeats, event-triggered
  begins that never fire in an image, keyTimes/keySplines counts that make browsers drop the animation;
- the settled state: with fill="freeze", whether the final animated value equals the element's base
  attribute, because hosts that do not animate (and screenshots before playback) show the base value;
- CSS animation: keyframes, iteration counts, infinite runs, and whether a prefers-reduced-motion rule exists;
- text: font families with no generic fallback, since image embeds render with whatever fonts the viewer has;
- accessible name: <title> or aria-label;
- duplicate ids, viewBox, and long coordinate decimals that only add bytes.

Usage:
  badge_svg_lint.py FILE.svg [--context img|inline] [--allow-infinite] [--output r.json [--force]]
  badge_svg_lint.py --self-test
It parses the document; it does not render it, so view the badge at its real size as well.
"""
from __future__ import annotations

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _compact_io import emit_json, finding, overall  # noqa: E402

SMIL = {"animate", "animateTransform", "animateMotion", "set", "animateColor"}
GENERIC_FAMILIES = {"serif", "sans-serif", "monospace", "system-ui", "ui-sans-serif", "ui-serif", "ui-monospace",
                    "cursive", "fantasy", "-apple-system"}
EVENT_BEGIN = re.compile(r"\b(click|mouseover|mouseout|mouseenter|mouseleave|focus|focusin|focusout|activate|accessKey)\b")


def _local(tag):
    return tag.split("}")[-1] if isinstance(tag, str) else ""


def _seconds(text):
    if text is None:
        return None
    text = text.strip()
    match = re.fullmatch(r"([0-9]*\.?[0-9]+)\s*(ms|s|min|h)?", text)
    if match:
        value = float(match.group(1))
        return value * {"ms": 0.001, "s": 1, "min": 60, "h": 3600, None: 1}[match.group(2)]
    match = re.fullmatch(r"(\d+):([0-5]\d)(?:\.(\d+))?", text)
    if match:
        return int(match.group(1)) * 60 + int(match.group(2)) + float("0." + (match.group(3) or "0"))
    return None


def _numbers(text):
    return [float(v) for v in re.findall(r"-?[0-9]*\.?[0-9]+(?:[eE][-+]?\d+)?", text or "")]


def _same_value(a, b):
    if a is None or b is None:
        return a == b
    na, nb = _numbers(a), _numbers(b)
    if na and nb and len(na) == len(nb) and re.sub(r"[-0-9.eE\s,]", "", a) == re.sub(r"[-0-9.eE\s,]", "", b):
        return all(abs(x - y) < 1e-6 for x, y in zip(na, nb))
    return a.strip().lower() == b.strip().lower()


def _css_animations(css):
    keyframes = re.findall(r"@keyframes\s+([-\w]+)", css)
    shorthand = re.findall(r"animation\s*:\s*([^;}]+)", css)
    counts = re.findall(r"animation-iteration-count\s*:\s*([^;}]+)", css)
    infinite = any(re.search(r"\binfinite\b", s) for s in shorthand + counts)
    durations = []
    for decl in shorthand + re.findall(r"animation-duration\s*:\s*([^;}]+)", css):
        for token in re.findall(r"([0-9]*\.?[0-9]+)(ms|s)\b", decl):
            durations.append(float(token[0]) * (0.001 if token[1] == "ms" else 1))
    return {"keyframes": keyframes, "declarations": len(shorthand) + len(counts), "infinite": infinite,
            "time_values_s": durations, "reduced_motion_rule": bool(re.search(r"prefers-reduced-motion\s*:\s*reduce", css))}


def lint(text, context="img", allow_infinite=False):
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        return {"status": "FAIL", "findings": [finding("FAIL", "invalid-xml", f"not well-formed XML: {exc}")]}
    if _local(root.tag) != "svg":
        return {"status": "FAIL", "findings": [finding("FAIL", "not-svg", "root element is not <svg>")]}
    findings, ids, duplicates, external, animations, fonts, texts = [], {}, set(), [], [], set(), []
    parents = {child: parent for parent in root.iter() for child in parent}
    css = "".join("".join(el.itertext()) for el in root.iter() if _local(el.tag) == "style")
    for el in root.iter():
        tag = _local(el.tag)
        ident = el.get("id")
        if ident:
            if ident in ids:
                duplicates.add(ident)
            ids[ident] = el
        for key, value in el.attrib.items():
            name = _local(key)
            if name.lower().startswith("on"):
                findings.append(finding("FAIL" if context == "img" else "WARN", "event-handler",
                                        f"<{tag} {name}> event handlers do not run in an image embed", element=tag))
            if name == "href" and value and not value.startswith(("#", "data:")):
                external.append({"element": tag, "href": value})
            if name == "style":
                declared = re.search(r"font-family\s*:\s*([^;]+)", value)
                if declared:
                    fonts.update(f.strip().strip("'\"") for f in declared.group(1).split(","))
        if tag == "script":
            findings.append(finding("FAIL" if context == "img" else "WARN", "script", "scripts never run in an image embed"))
        if tag == "foreignObject":
            findings.append(finding("WARN", "foreign-object", "foreignObject is unreliable in image hosts; keep critical text as <text> or paths"))
        if tag == "a" and context == "img":
            findings.append(finding("WARN", "inner-link", "links inside an SVG image are not clickable; put the destination on the outer link"))
        if tag == "text":
            texts.append("".join(el.itertext()).strip())
            if el.get("font-family"):
                fonts.update(f.strip().strip("'\"") for f in el.get("font-family").split(","))
        if tag in SMIL:
            target = ids.get(el.get("href", "").lstrip("#")) if el.get("href") else parents.get(el)
            if target is None and el.get("{http://www.w3.org/1999/xlink}href"):
                target = ids.get(el.get("{http://www.w3.org/1999/xlink}href").lstrip("#"))
            attribute = el.get("attributeName")
            values = el.get("values")
            final = values.split(";")[-1].strip() if values else el.get("to")
            dur = _seconds(el.get("dur"))
            begin = el.get("begin", "0s")
            repeat_count = el.get("repeatCount")
            repeat_dur = el.get("repeatDur")
            infinite = (repeat_count or "").strip() == "indefinite" or (repeat_dur or "").strip() == "indefinite"
            begin_offset = _seconds(begin.split(";")[0]) if begin else 0.0
            plays = None if infinite else float(repeat_count) if repeat_count and re.fullmatch(r"[0-9.]+", repeat_count) else 1.0
            end = None if infinite or dur is None or begin_offset is None else begin_offset + dur * plays
            record = {"element": tag, "attribute": attribute, "dur_s": dur, "begin": begin, "repeat": repeat_count or repeat_dur,
                      "fill": el.get("fill", "remove"), "ends_at_s": end, "final_value": final}
            if target is not None and attribute and tag != "animateTransform":
                record["base_value"] = target.get(attribute)
            animations.append(record)
            if infinite and not allow_infinite:
                findings.append(finding("WARN", "infinite-smil", "SMIL animation repeats forever; a badge should finish and settle",
                                        attribute=attribute))
            if EVENT_BEGIN.search(begin) or begin.strip() == "indefinite":
                findings.append(finding("WARN" if context == "img" else "PASS", "event-begin",
                                        "an event-triggered begin never fires in an image embed; the animation will not play", begin=begin))
            if dur is None and tag != "set":
                findings.append(finding("FAIL", "missing-dur", "SMIL animation has no usable dur", attribute=attribute))
            if values and el.get("keyTimes") and len(el.get("keyTimes").split(";")) != len(values.split(";")):
                findings.append(finding("FAIL", "keytimes-count", "keyTimes count must equal values count or the animation is ignored",
                                        attribute=attribute))
            if el.get("calcMode") == "spline" and values and el.get("keySplines"):
                if len([s for s in el.get("keySplines").split(";") if s.strip()]) != len(values.split(";")) - 1:
                    findings.append(finding("FAIL", "keysplines-count", "keySplines needs one entry per interval (values - 1)",
                                            attribute=attribute))
            if record["fill"] == "freeze" and "base_value" in record and final is not None and not _same_value(record["base_value"], final):
                findings.append(finding("WARN", "base-differs-from-end",
                                        "the animation freezes on a value the element does not have at rest; hosts that do not animate "
                                        "show the base value, so set the base attribute to the settled value",
                                        attribute=attribute, base=record["base_value"], end=final))
    for match in re.finditer(r"url\(\s*['\"]?([^'\")]+)", css + " " + " ".join(el.get("style", "") for el in root.iter())):
        if not match.group(1).startswith(("#", "data:")):
            external.append({"element": "css", "href": match.group(1)})
    if re.search(r"@import", css):
        external.append({"element": "css", "href": "@import"})
    for decl in re.findall(r"font-family\s*:\s*([^;}]+)", css):
        fonts.update(f.strip().strip("'\"") for f in decl.split(","))
    css_info = _css_animations(css) if css else None
    if css_info and css_info["declarations"]:
        if css_info["infinite"] and not allow_infinite:
            findings.append(finding("WARN", "infinite-css", "CSS animation repeats forever; a badge should finish and settle"))
        if not css_info["reduced_motion_rule"]:
            findings.append(finding("WARN", "no-reduced-motion", "CSS animation without a prefers-reduced-motion rule"))
    if animations and not (css_info and css_info["reduced_motion_rule"]):
        findings.append(finding("WARN", "smil-ignores-reduced-motion",
                                "SMIL does not respond to reduced-motion preferences; add CSS that hides the animated layer or ship a static variant"))
    if external:
        findings.append(finding("FAIL" if context == "img" else "WARN", "external-resource",
                                "image embeds do not load external images, fonts or styles", refs=external[:20]))
    if duplicates:
        findings.append(finding("FAIL", "duplicate-id", "duplicate ids break references and animation targets", ids=sorted(duplicates)))
    if not root.get("viewBox"):
        findings.append(finding("WARN", "missing-viewbox", "no viewBox: the badge will not scale predictably"))
    title = next((el for el in root if _local(el.tag) == "title"), None)
    if title is None and not root.get("aria-label"):
        findings.append(finding("WARN", "no-accessible-name", "no <title> or aria-label; inline use needs one, and an image embed needs outer alt text"))
    if texts and fonts and not (fonts & GENERIC_FAMILIES):
        findings.append(finding("WARN", "font-without-fallback",
                                "text names fonts with no generic family; viewers without those fonts get a different width",
                                fonts=sorted(fonts)))
    long_decimals = len(re.findall(r"\d\.\d{4,}", text))
    if long_decimals > 20:
        findings.append(finding("WARN", "coordinate-precision", "many coordinates carry 4+ decimals; round to the precision the size needs",
                                count=long_decimals))
    ends = [a["ends_at_s"] for a in animations if a["ends_at_s"] is not None]
    infinite_any = any(a["ends_at_s"] is None and a["dur_s"] for a in animations)
    summary = {"viewBox": root.get("viewBox"), "width": root.get("width"), "height": root.get("height"),
               "texts": texts, "fonts": sorted(fonts), "smil": animations, "css": css_info,
               "smil_run_s": None if infinite_any else (max(ends) if ends else 0.0), "bytes": len(text.encode("utf-8"))}
    findings = [f for f in findings if f["status"] != "PASS"]
    return {"svg": summary, "status": overall(findings), "findings": findings}


GOOD = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 20" role="img" aria-label="build: passing">
<title>build: passing</title>
<style>@media (prefers-reduced-motion: reduce) { .scan { display: none } }</style>
<rect width="120" height="20" rx="3" fill="#24292f"/>
<rect class="scan" x="120" width="20" height="20" opacity="0.35" fill="#fff">
  <animate attributeName="x" values="-20;120" dur="0.9s" begin="0.2s" fill="freeze"/>
</rect>
<text x="60" y="14" font-family="Verdana, DejaVu Sans, sans-serif" font-size="11" fill="#fff" text-anchor="middle">passing</text>
<circle cx="8" cy="10" r="3" fill="#2da44e" opacity="1"><animate attributeName="opacity" values="0;1" dur="0.4s" fill="freeze"/></circle>
</svg>"""

BAD = """<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="120" height="20">
<style>@import url(https://example.com/f.css); .p { animation: pulse 1s infinite }</style>
<script>alert(1)</script>
<rect id="a" width="120" height="20" onclick="go()"/>
<rect id="a" class="p" width="10" height="10" opacity="0.2">
  <animate attributeName="opacity" values="0.2;1" dur="1s" fill="freeze"/>
  <animate attributeName="x" values="0;5;10" keyTimes="0;1" dur="1s"/>
  <animate attributeName="width" values="10;20;10" calcMode="spline" keySplines="0 0 1 1" dur="1s" repeatCount="indefinite" begin="click"/>
</rect>
<a href="https://example.com"><text font-family="Brand Sans">hi</text></a>
<image href="https://example.com/x.png" width="4" height="4"/>
</svg>"""


def _self_test():
    good = lint(GOOD)
    assert good["status"] == "PASS", good["findings"]
    assert abs(good["svg"]["smil_run_s"] - 1.1) < 1e-9, good["svg"]
    moved = lint(GOOD.replace('class="scan" x="120"', 'class="scan" x="-20"'))
    assert [f["code"] for f in moved["findings"]] == ["base-differs-from-end"], moved["findings"]
    bad = lint(BAD)
    codes = {f["code"] for f in bad["findings"]}
    expected = {"script", "event-handler", "external-resource", "duplicate-id", "infinite-css", "no-reduced-motion",
                "infinite-smil", "event-begin", "keytimes-count", "keysplines-count", "base-differs-from-end",
                "inner-link", "font-without-fallback", "no-accessible-name", "missing-viewbox", "smil-ignores-reduced-motion"}
    missing = expected - codes
    assert not missing and bad["status"] == "FAIL", missing
    assert lint("<svg")["status"] == "FAIL"
    return {"status": "PASS", "good_findings": sorted({f["code"] for f in good["findings"]}), "bad_codes": len(codes)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("file", nargs="?")
    parser.add_argument("--context", choices=["img", "inline"], default="img")
    parser.add_argument("--allow-infinite", action="store_true")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        emit_json(_self_test())
        return 0
    if not args.file:
        parser.error("give an SVG file or --self-test")
    result = {"tool": "badge_svg_lint", "file": args.file, "context": args.context,
              **lint(Path(args.file).read_text(encoding="utf-8"), args.context, args.allow_infinite)}
    emit_json(result, args.output, args.force, sources=[args.file])
    return 1 if result["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())

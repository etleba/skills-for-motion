#!/usr/bin/env python3
"""Build bounded kinetic-type SVG/CSS and compile measured reflow tracks."""
from __future__ import annotations

import argparse
import html
import json
import math
import re
import sys
from pathlib import Path
from typing import Any


def finite(value: Any, label: str) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def positive(value: Any, label: str) -> float:
    out = finite(value, label)
    if out <= 0:
        raise ValueError(f"{label} must be positive")
    return out


def words(text: str) -> list[str]:
    return re.findall(r"\S+", text, flags=re.UNICODE)

def emit(text: str, path: str | None, force: bool) -> None:
    if path is None:
        sys.stdout.write(text)
        return
    target = Path(path).expanduser().resolve()
    if target.exists() and not force:
        raise ValueError(f"output exists; pass --force to replace it: {target}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def parse_axes(spec: str) -> dict[str, tuple[float, float]]:
    result: dict[str, tuple[float, float]] = {}
    for raw in spec.split(","):
        parts = raw.split(":")
        if len(parts) != 3:
            raise ValueError("axis entries must use TAG:START:END")
        tag, start, end = parts
        if len(tag) != 4:
            raise ValueError(f"axis tag must be four characters: {tag!r}")
        if tag in result:
            raise ValueError(f"duplicate axis tag: {tag}")
        result[tag] = (finite(start, f"{tag}.start"), finite(end, f"{tag}.end"))
    if not result:
        raise ValueError("at least one axis is required")
    return result


def load_font_axes(path: str) -> dict[str, tuple[float, float]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = data.get("variation_axes")
    if not isinstance(rows, list):
        raise ValueError("font report has no variation_axes array")
    axes: dict[str, tuple[float, float]] = {}
    for i, row in enumerate(rows):
        if not isinstance(row, dict) or not isinstance(row.get("tag"), str):
            raise ValueError(f"variation_axes[{i}] is invalid")
        axes[row["tag"]] = (finite(row.get("min"), f"{row['tag']}.min"), finite(row.get("max"), f"{row['tag']}.max"))
    return axes


def validate_axes(axes: dict[str, tuple[float, float]], report_path: str | None) -> None:
    if report_path is None:
        return
    actual = load_font_axes(report_path)
    for tag, (start, end) in axes.items():
        if tag not in actual:
            raise ValueError(f"font report has no axis {tag}")
        lo, hi = actual[tag]
        if start < lo or start > hi or end < lo or end > hi:
            raise ValueError(f"{tag} values {start}..{end} exceed font range {lo}..{hi}")


# Approximate advances (em) used only when no --font-file is supplied.
_NARROW = set("ijlt.,;:'!|ftI()[]-")
_WIDE = set("mwMW@%")


def _estimate_advance(ch: str) -> float:
    if ch == " ":
        return 0.28
    if ch in _NARROW:
        return 0.30
    if ch in _WIDE:
        return 0.85
    if ch.isupper():
        return 0.66
    return 0.55


def make_measurer(font_file: str | None, size: float):
    """Return (advance(text)->px, description). Uses fontTools when a font file is given."""
    if not font_file:
        return (lambda t: sum(_estimate_advance(c) for c in t) * size,
                "approximate per-character advances (no font file given): positions may drift from the renderer's own layout")
    try:
        from fontTools.ttLib import TTFont
    except ImportError as exc:
        raise ValueError("--font-file needs fontTools (pip install fonttools)") from exc
    font = TTFont(font_file, fontNumber=0)
    cmap = font.getBestCmap() or {}
    hmtx = font["hmtx"]
    upem = font["head"].unitsPerEm
    def advance(t: str) -> float:
        total = 0
        for c in t:
            glyph = cmap.get(ord(c))
            total += hmtx[glyph][0] if glyph in hmtx.metrics else hmtx[".notdef"][0]
        return total * size / upem
    return advance, f"hmtx advances from {Path(font_file).name} (no kerning or shaping)"


def svg_words(text: str, width: float, height: float, size: float, padding: float, font: str, duration: float, stagger: float, travel: float, font_file: str | None = None) -> str:
    """One <g> per word, each wrapping its own <text>, because browsers do not
    apply CSS or SVG transforms to <tspan>."""
    if not words(text):
        raise ValueError("text must contain at least one non-space word")
    width=positive(width, "width"); height=positive(height, "height"); size=positive(size, "size")
    padding=finite(padding, "padding"); duration=positive(duration, "duration"); stagger=finite(stagger, "stagger"); travel=finite(travel, "travel")
    if padding < 0 or stagger < 0:
        raise ValueError("padding and stagger must be non-negative")
    advance, how = make_measurer(font_file, size)
    space = advance(" ")
    parts = []
    css = []
    x = padding
    ws = words(text)
    for i, word in enumerate(ws):
        css.append(f"#w{i} {{ animation: rise {duration:g}s cubic-bezier(.2,.8,.2,1) {i * stagger:g}s both; }}")
        parts.append(f'<g id="w{i}" aria-hidden="true"><text x="{x:.2f}" y="{padding + size:g}">{html.escape(word)}</text></g>')
        x += advance(word) + space
    label = html.escape(" ".join(ws))
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {height:g}" width="{width:g}" height="{height:g}" role="img" aria-labelledby="kt-title">\n'
        f'<!-- Live SVG text, one <g><text> per word so each word can take a transform (browsers ignore transforms on tspan). Word x positions: {how.replace("--", "- -")}. Single line; this tool does not guess wrapping. -->\n'
        f'<title id="kt-title">{label}</title>\n'
        '<style>\n'
        f'@keyframes rise {{ from {{ opacity:0; transform:translateY({travel:g}px); }} to {{ opacity:1; transform:translateY(0); }} }}\n'
        f'text {{ font-size:{size:g}px; font-family:{font}; }}\n'
        'g { transform-box:fill-box; transform-origin:center; }\n'
        + "\n".join(css) + "\n"
        '@media (prefers-reduced-motion: reduce) { g { animation:none !important; } }\n</style>\n'
        + "\n".join(parts) + "\n</svg>\n"
    )


def transform_targets_tspan(svg: str) -> list[str]:
    """Return reasons why a transform would land on a tspan (empty list = none)."""
    problems = []
    for style in re.findall(r"<style[^>]*>(.*?)</style>", svg, flags=re.S):
        for sel, body in re.findall(r"([^{}@]+)\{([^{}]*)\}", style):
            if "tspan" in sel and re.search(r"transform", body):
                problems.append(f"CSS rule on tspan: {sel.strip()}")
    for m in re.finditer(r"<tspan\b[^>]*>", svg):
        if re.search(r"\btransform\s*=", m.group(0)):
            problems.append("transform attribute on tspan")
    root = None
    try:
        import xml.etree.ElementTree as ET
        root = ET.fromstring(svg)
    except Exception:
        pass
    if root is not None:
        for el in root.iter():
            if el.tag.split("}")[-1] == "tspan":
                for ch in el.iter():
                    if ch.tag.split("}")[-1] == "animateTransform":
                        problems.append("animateTransform inside tspan")
    return problems


def variable_css(axes: dict[str, tuple[float, float]], duration: float, easing: str, iteration_count: str, fill_mode: str, report_path: str | None) -> str:
    duration = positive(duration, "duration")
    validate_axes(axes, report_path)
    fill_tokens = {"none", "forwards", "backwards", "both"}
    if iteration_count in fill_tokens:
        if fill_mode != "both" and fill_mode != iteration_count:
            raise ValueError("legacy --iteration fill-mode conflicts with --fill-mode")
        fill_mode, iteration_count = iteration_count, "1"
    elif iteration_count != "infinite":
        count = positive(iteration_count, "iteration-count")
        iteration_count = f"{count:g}"
    if fill_mode not in fill_tokens:
        raise ValueError("fill-mode must be none, forwards, backwards or both")
    start = ", ".join(f'"{tag}" {values[0]:g}' for tag, values in axes.items())
    end = ", ".join(f'"{tag}" {values[1]:g}' for tag, values in axes.items())
    check = "validated against supplied font_probe report" if report_path else "caller-authored axis values; actual font not inspected"
    return (f"/* {check}. Render intermediate states before approval. */\n"
            ".kinetic-variable {\n" f"  font-variation-settings: {start};\n" f"  animation: variable-type {duration:g}s {easing} {iteration_count} {fill_mode};\n" "}\n"
            "@keyframes variable-type {\n" f"  0% {{ font-variation-settings: {start}; }}\n" f"  100% {{ font-variation-settings: {end}; }}\n" "}\n")

def path_svg(text: str, path_d: str, width: float, height: float, size: float, font: str, start_offset: float) -> str:
    if not text.strip() or not path_d.strip():
        raise ValueError("text and path-d must be non-empty")
    width=positive(width, "width"); height=positive(height, "height"); size=positive(size, "size"); start_offset=finite(start_offset, "start-offset")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:g} {height:g}">\n'
        '<!-- One continuous phrase follows the path. Per-word offsets require measured/authored placement and are not invented here. -->\n'
        f'<path id="motionPath" d="{html.escape(path_d, quote=True)}" fill="none" stroke="none"/>\n'
        f'<text font-family="{html.escape(font, quote=True)}" font-size="{size:g}">'
        f'<textPath href="#motionPath" startOffset="{start_offset:g}%">{html.escape(text)}</textPath></text>\n</svg>\n'
    )


def load_boxes(path: str) -> dict[str, dict[str, Any]]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = data.get("words", data) if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ValueError("box file must be an array or an object containing words")
    out: dict[str, dict[str, Any]] = {}
    for i, row in enumerate(rows):
        if not isinstance(row, dict) or "id" not in row:
            raise ValueError(f"box row {i} requires id")
        ident = str(row["id"])
        if ident in out:
            raise ValueError(f"duplicate box id: {ident}")
        out[ident] = row
    return out

def measured_reflow(source: dict[str, dict[str, Any]], target: dict[str, dict[str, Any]], duration: float, stagger: float) -> dict[str, Any]:
    duration = positive(duration, "duration")
    stagger = finite(stagger, "stagger")
    if stagger < 0:
        raise ValueError("stagger must be non-negative")
    common = [ident for ident in source if ident in target]
    if not common:
        raise ValueError("source and target share no ids")
    tracks = []
    for index, ident in enumerate(common):
        left, right = source[ident], target[ident]
        for side, row in (("source", left), ("target", right)):
            for key in ("x", "y"):
                finite(row.get(key), f"{side}.{ident}.{key}")
            for key in ("width", "height"):
                if key in row and positive(row[key], f"{side}.{ident}.{key}") <= 0:
                    raise ValueError(f"{side}.{ident}.{key} must be positive")
        tracks.append({
            "id": ident,
            "from": {key: left[key] for key in ("x", "y", "width", "height") if key in left},
            "to": {key: right[key] for key in ("x", "y", "width", "height") if key in right},
            "duration": duration,
            "delay": index * stagger,
        })
    return {
        "status": "PASS",
        "tracks": tracks,
        "unmatched_source": [ident for ident in source if ident not in target],
        "unmatched_target": [ident for ident in target if ident not in source],
        "interpretation_boundary": "Tracks use supplied measured boxes. This tool does not shape text, calculate line breaks or judge continuity.",
    }


def add_output_flags(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output path")

def self_test() -> dict[str, Any]:
    import xml.etree.ElementTree as ET
    svg = svg_words("hello world", 800, 300, 64, 40, "sans-serif", 0.4, 0.05, 20)
    root = ET.fromstring(svg)
    local = lambda el: el.tag.split("}")[-1]
    units = [g for g in root.iter() if local(g) == "g" and re.fullmatch(r"w\d+", g.get("id", ""))]
    style = "".join(el.text or "" for el in root.iter() if local(el) == "style")
    keyframes = re.search(r"@keyframes rise \{(.*?)\}\s*\}", style, flags=re.S)
    bad = svg.replace("<g id=\"w0\"", "<tspan id=\"w0\"").replace("</g>", "</tspan>", 1).replace("</style>", "tspan { transform-box:fill-box; } #w0 { transform: scale(2); }</style>")
    reflow = measured_reflow(
        {"a": {"id": "a", "x": 0, "y": 0}, "b": {"id": "b", "x": 10, "y": 0}},
        {"a": {"id": "a", "x": 20, "y": 5}, "c": {"id": "c", "x": 30, "y": 5}}, 0.5, 0.1,
    )
    css = variable_css({"wght": (300.0, 800.0)}, 1.0, "linear", "2", "both", None)
    checks = {
        "renderer_flow": "does not guess wrapping" in svg,
        "no_transform_on_tspan": transform_targets_tspan(svg) == [] and "<tspan" not in svg,
        "lint_detects_tspan_transform": len(transform_targets_tspan(bad)) >= 1,
        "one_unit_per_word": len(units) == 2,
        "unit_carries_animation": all(re.search(rf"#{g.get('id')} \{{[^}}]*animation:", style) for g in units),
        "keyframes_transform_on_unit": bool(keyframes) and "transform" in keyframes.group(1) and "g { transform-box:fill-box" in style,
        "unit_wraps_own_text": all(len([c for c in g if local(c) == "text"]) == 1 and g.get("aria-hidden") == "true" for g in units),
        "units_not_text_or_tspan": all(local(g) == "g" for g in units),
        "whole_line_accessible": root.get("role") == "img" and "hello world" in "".join(t.text or "" for t in root.iter() if local(t) == "title"),
        "reduced_motion_query": "prefers-reduced-motion: reduce" in style and "animation:none !important" in style,
        "word_order_advances": float(units[1][0].get("x")) > float(units[0][0].get("x")),
        "axes": parse_axes("wght:300:800")["wght"] == (300.0, 800.0),
        "css_iteration_fill": "linear 2 both" in css,
        "reflow": len(reflow["tracks"]) == 1 and reflow["unmatched_source"] == ["b"] and reflow["unmatched_target"] == ["c"],
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description="Build bounded kinetic-type SVG/CSS and compile measured reflow tracks.")
    parser.add_argument("--self-test", action="store_true")
    sub = parser.add_subparsers(dest="cmd")

    p = sub.add_parser("svg", help="emit single-line live SVG text with word stagger")
    p.add_argument("--text", required=True); p.add_argument("--width", type=float, default=1280); p.add_argument("--height", type=float, default=720)
    p.add_argument("--size", type=float, default=72); p.add_argument("--padding", type=float, default=80); p.add_argument("--font", default="sans-serif")
    p.add_argument("--duration", type=float, default=.45); p.add_argument("--stagger", type=float, default=.07); p.add_argument("--travel", type=float, default=28)
    p.add_argument("--font-file", help="optional font file whose advance widths place each word (needs fontTools); default is an approximate metric")
    add_output_flags(p)
    p = sub.add_parser("variable-css", help="emit CSS keyframes for caller-authored variable-font axes")
    p.add_argument("--axes", required=True, help="TAG:START:END[,TAG:START:END]")
    p.add_argument("--font-report", help="optional JSON report from font_probe.py used to validate axis tags/ranges")
    p.add_argument("--duration", type=float, default=1); p.add_argument("--easing", default="cubic-bezier(.2,.8,.2,1)")
    p.add_argument("--iteration-count", "--iteration", dest="iteration_count", default="1", help="positive count or infinite; legacy --iteration also accepts the old fill-mode tokens")
    p.add_argument("--fill-mode", choices=("none","forwards","backwards","both"), default="both"); add_output_flags(p)

    p = sub.add_parser("path", help="place one continuous text phrase on an SVG path")
    p.add_argument("--text", required=True); p.add_argument("--path-d", required=True); p.add_argument("--start-offset", type=float, default=0)
    p.add_argument("--width", type=float, default=1280); p.add_argument("--height", type=float, default=720); p.add_argument("--size", type=float, default=64); p.add_argument("--font", default="sans-serif"); add_output_flags(p)

    p = sub.add_parser("reflow", help="compile measured source/target word boxes into motion tracks")
    p.add_argument("--source", required=True); p.add_argument("--target", required=True); p.add_argument("--duration", type=float, default=.45); p.add_argument("--stagger", type=float, default=.02); add_output_flags(p)

    args = parser.parse_args()
    try:
        if args.self_test:
            print(json.dumps(self_test(), indent=2, sort_keys=True)); return 0
        if not args.cmd:
            parser.error("choose an operator or --self-test")
        if args.cmd == "svg":
            output = svg_words(args.text, args.width, args.height, args.size, args.padding, args.font, args.duration, args.stagger, args.travel, args.font_file)
        elif args.cmd == "variable-css":
            output = variable_css(parse_axes(args.axes), args.duration, args.easing, args.iteration_count, args.fill_mode, args.font_report)
        elif args.cmd == "path":
            output = path_svg(args.text, args.path_d, args.width, args.height, args.size, args.font, args.start_offset)
        else:
            output = json.dumps(measured_reflow(load_boxes(args.source), load_boxes(args.target), args.duration, args.stagger), indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        emit(output, args.output, args.force)
        return 0
    except (ValueError, OSError, TypeError, KeyError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
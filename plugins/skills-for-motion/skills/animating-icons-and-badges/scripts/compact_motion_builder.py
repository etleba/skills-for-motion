#!/usr/bin/env python3
"""Build compact badges as finite, settle-first SVG animation, and pack raster frames into sprite sheets.

badge: a label/value badge (or a single segment) whose base attributes ARE the settled state, so a
host that does not animate, a screenshot, a reduced-motion viewer and the end of the animation all
show the same truth. Motion is one finite job, played --plays times:
  reveal    the value fades and rises into place
  change    the previous value gives way to the new one (the value segment keeps the wider width)
  scan      one highlight sweep crosses the badge, for a just-verified state
  pulse     the status dot swells and returns
  progress  a fill grows from the previous fraction to the current one
  none      static
Engines: smil (plays in image embeds where CSS animation may not) or css (honours
prefers-reduced-motion directly). The smil engine also ships a still copy that a CSS
prefers-reduced-motion rule swaps in, because SMIL itself ignores that preference.
Text width is measured with --font (TrueType/OpenType, needs Pillow) or estimated from a
Verdana-like table; textLength pins the drawn width so fallback fonts cannot overflow.

spritesheet: pack equally sized frames into a sheet plus a JSON frame map with exposures.

Usage:
  compact_motion_builder.py badge --label build --value passing --output b.svg
        [--previous-value running] [--motion reveal|change|scan|pulse|progress|none] [--engine smil|css]
        [--progress 0.72 --previous-progress 0.4] [--dot "#2da44e"] [--theme light|dark]
        [--label-fill "#555"] [--value-fill "#2da44e"] [--text-fill "#fff"] [--height 20] [--font-size 11]
        [--font path.ttf] [--font-family "Verdana,DejaVu Sans,sans-serif"] [--duration 0.6] [--delay 0.2]
        [--plays 1] [--title "..."] [--static-output still.svg] [--report r.json] [--force]
  compact_motion_builder.py spritesheet --frames DIR [--pattern "*.png"] --columns 8 --durations 80,80,...
        --output sheet.png --map sheet.json [--force]
  compact_motion_builder.py --self-test
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _compact_io import emit_json, natural_key, save_image, write_text  # noqa: E402

# Approximate Verdana advance widths at 11 px, by character; anything unlisted uses its class average.
_NARROW = {"i": 3.1, "l": 3.1, "j": 3.4, "t": 4.3, "f": 3.9, "r": 4.7, "I": 4.3, "J": 5.0, " ": 3.9,
           ".": 3.9, ",": 3.9, ":": 4.6, ";": 4.6, "'": 3.0, "|": 4.6, "!": 4.6, "(": 5.0, ")": 5.0}
_WIDE = {"m": 10.7, "w": 8.9, "M": 9.9, "W": 10.9, "%": 11.9, "@": 11.0, "&": 7.9}
_CLASS = {"lower": 6.6, "upper": 7.6, "digit": 7.0, "other": 6.4}

# Fills chosen so 11 px text meets 4.5:1 (checked with badge_colour_check.py): label 7.5:1 / 11.2:1,
# value 5.1:1 / 6.0:1. The brighter #2da44e green common on badges gives only 3.2:1 with white text.
THEMES = {"light": {"label": "#555555", "value": "#1a7f37", "text": "#ffffff", "track": "#d0d7de"},
          "dark": {"label": "#30363d", "value": "#196c2e", "text": "#f0f6fc", "track": "#484f58"}}


def measure(text, font_size=11.0, font=None):
    if font:
        from PIL import ImageFont
        face = ImageFont.truetype(str(font), size=int(round(font_size)))
        return float(face.getlength(text)), "measured"
    total = 0.0
    for ch in text:
        if ch in _NARROW:
            total += _NARROW[ch]
        elif ch in _WIDE:
            total += _WIDE[ch]
        elif ch.isdigit():
            total += _CLASS["digit"]
        elif ch.isupper():
            total += _CLASS["upper"]
        elif ch.islower():
            total += _CLASS["lower"]
        else:
            total += _CLASS["other"]
    return total * font_size / 11.0, "estimated"


def _n(value):
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text if text not in ("-0", "") else "0"


def _smil(attribute, values, delay, dur, plays, transform=None):
    """A SMIL animation that starts at 0 s and holds the first value through the delay.

    Beginning at 0 with a held first value (rather than begin=delay) stops the settled base value
    from flashing on screen before the animation starts. The hold repeats with each play.
    """
    total = delay + dur
    if delay > 0:
        values = [values[0]] + list(values)
        start = delay / total
        times = [0.0] + [start + (1 - start) * k / (len(values) - 2) for k in range(len(values) - 1)]
        splines = ["0 0 1 1"] + ["0.2 0 0 1"] * (len(values) - 2)
    else:
        times = [k / (len(values) - 1) for k in range(len(values))]
        splines = ["0.2 0 0 1"] * (len(values) - 1)
    key_times = ";".join(f"{t:.4f}".rstrip("0").rstrip(".") if 0 < t < 1 else str(int(t)) for t in times)
    common = (f'values="{";".join(values)}" keyTimes="{key_times}" '
              f'dur="{_n(total)}s" begin="0s" repeatCount="{plays}" fill="freeze" calcMode="spline" keySplines="{";".join(splines)}"')
    if transform:
        return f'<animateTransform attributeName="transform" type="{transform}" {common}/>'
    return f'<animate attributeName="{attribute}" {common}/>'


def build_badge(label, value, motion="reveal", engine="smil", previous_value=None, progress=None, previous_progress=0.0,
                dot=None, theme="light", label_fill=None, value_fill=None, text_fill=None, height=20, font_size=11.0,
                font=None, font_family="Verdana,DejaVu Sans,sans-serif", duration=0.6, delay=0.2, plays=1, title=None):
    if plays < 1:
        raise ValueError("plays must be at least 1; a badge animation finishes and settles")
    if motion == "change" and not previous_value:
        raise ValueError("change motion needs --previous-value")
    if motion == "progress":
        if progress is None or not 0 <= progress <= 1 or not 0 <= previous_progress <= 1:
            raise ValueError("progress motion needs --progress and --previous-progress between 0 and 1")
    if motion == "pulse" and not dot:
        raise ValueError("pulse motion needs --dot COLOUR")
    colours = dict(THEMES[theme])
    colours.update({k: v for k, v in (("label", label_fill), ("value", value_fill), ("text", text_fill)) if v})
    pad = round(height * 0.3)
    dot_space = height * 0.55 if dot else 0.0
    label_w, source = measure(label, font_size, font) if label else (0.0, "none")
    value_w, _ = measure(value, font_size, font)
    previous_w = measure(previous_value, font_size, font)[0] if previous_value else 0.0
    value_box = max(value_w, previous_w)
    # Segment edges sit on whole pixels: a fractional seam antialiases both fills against the page.
    left = round((label_w + 2 * pad + dot_space) if label else (dot_space + (pad if dot else 0)))
    width = round(left + value_box + 2 * pad)
    right = width - left
    baseline = height / 2 + font_size * 0.35
    family = html.escape(font_family, quote=True)
    title = title or (f"{label}: {value}" if label else value)
    smil = engine == "smil" and motion != "none"
    if motion == "none":
        total = 0.0
    elif smil:
        total = (delay + duration) * plays  # the held opening repeats with each play
    else:
        total = delay + duration * plays    # CSS delays only the first iteration

    def text(x, content, w, extra=""):
        return (f'<text x="{_n(x)}" y="{_n(baseline)}" textLength="{_n(w)}" lengthAdjust="spacingAndGlyphs" '
                f'font-family="{family}" font-size="{_n(font_size)}" fill="{colours["text"]}" text-anchor="middle"{extra}>'
                f'{html.escape(content)}</text>')

    value_centre = left + right / 2
    rest, anim, css = [], [], []
    # The two fills meet edge to edge instead of stacking: under the rounded clip, a full-width
    # value rect beneath the label leaks its colour into the label's antialiased corners.
    rest.append(f'<rect x="{_n(left)}" width="{_n(right)}" height="{height}" fill="{colours["value"]}"/>')
    if label:
        rest.append(f'<rect width="{_n(left)}" height="{height}" fill="{colours["label"]}"/>')
        rest.append(text(dot_space + pad + label_w / 2, label, label_w))
    if motion == "progress":
        track_y, track_h = height - 3, 2
        rest.append(f'<rect x="{_n(left)}" y="{track_y}" width="{_n(right)}" height="{track_h}" fill="{colours["track"]}" opacity="0.6"/>')
    still = list(rest)
    dot_cx, dot_cy, dot_r = pad * 0.75 + dot_space / 2, height / 2, height * 0.16

    def dot_markup(animated):
        inner = f'<circle r="{_n(dot_r)}" fill="{dot}"/>'
        if animated and motion == "pulse":
            if smil:
                inner = f'<g>{inner}{_smil(None, ["1", "1.45", "1"], delay, duration, plays, transform="scale")}</g>'
            else:
                inner = f'<g class="m pulse">{inner}</g>'
        return f'<g transform="translate({_n(dot_cx)} {_n(dot_cy)})">{inner}</g>'

    if dot:
        still.append(dot_markup(False))
        anim.append(dot_markup(True))
    still.append(text(value_centre, value, value_w))
    if motion == "progress":
        fill_w, start_w = right * progress, right * previous_progress
        bar = f'<rect x="{_n(left)}" y="{height - 3}" width="{_n(fill_w)}" height="2" fill="{colours["text"]}"'
        still.insert(len(rest), bar + "/>")
        if smil:
            anim.append(bar + ">" + _smil("width", [_n(start_w), _n(fill_w)], delay, duration, plays) + "</rect>")
        else:
            anim.append(bar + ' class="m grow" style="transform-origin:%spx 0"/>' % _n(left))
            css.append(f"@keyframes grow{{from{{transform:scaleX({_n(start_w / fill_w if fill_w else 0)})}}to{{transform:scaleX(1)}}}}"
                       ".grow{animation-name:grow}")
        anim.append(text(value_centre, value, value_w))
    elif motion == "reveal":
        if smil:
            anim.append(f'<g opacity="1">{text(value_centre, value, value_w)}'
                        f'{_smil("opacity", ["0", "1"], delay, duration, plays)}'
                        f'{_smil(None, ["0 3", "0 0"], delay, duration, plays, transform="translate")}</g>')
        else:
            anim.append(f'<g class="m reveal">{text(value_centre, value, value_w)}</g>')
            css.append("@keyframes reveal{from{opacity:0;transform:translateY(3px)}to{opacity:1;transform:none}}.reveal{animation-name:reveal}")
    elif motion == "change":
        old = text(value_centre, previous_value, previous_w)
        new = text(value_centre, value, value_w)
        # The outgoing value rests at opacity 0 as a presentation attribute, so it stays hidden
        # wherever the animation does not run; the animation alone briefly shows it. The two values
        # take turns (out in the first half, in the second) because a simultaneous cross-fade at
        # badge size overlaps their glyphs into an unreadable double exposure.
        if smil:
            anim.append(f'<g opacity="0">{old}'
                        f'{_smil("opacity", ["1", "0", "0"], delay, duration, plays)}'
                        f'{_smil(None, ["0 0", "0 -4", "0 -4"], delay, duration, plays, transform="translate")}</g>')
            anim.append(f'<g opacity="1">{new}{_smil("opacity", ["0", "0", "1"], delay, duration, plays)}'
                        f'{_smil(None, ["0 4", "0 4", "0 0"], delay, duration, plays, transform="translate")}</g>')
        else:
            anim.append(f'<g class="m out" opacity="0">{old}</g>')
            anim.append(f'<g class="m in">{new}</g>')
            css.append("@keyframes out{0%{opacity:1;transform:none}50%,100%{opacity:0;transform:translateY(-4px)}}"
                       "@keyframes in{0%,50%{opacity:0;transform:translateY(4px)}100%{opacity:1;transform:none}}"
                       ".out{animation-name:out}.in{animation-name:in}")
    else:
        anim.append(text(value_centre, value, value_w))
    if motion == "scan":
        band = max(8, height)
        if smil:
            anim.append(f'<rect x="{width}" width="{band}" height="{height}" fill="#ffffff" opacity="0.28">'
                        f'{_smil("x", [_n(-band), str(width)], delay, duration, plays)}</rect>')
        else:
            anim.append(f'<rect class="m sweep" x="{width}" width="{band}" height="{height}" fill="#ffffff" opacity="0.28"/>')
            css.append(f"@keyframes sweep{{from{{transform:translateX({-band - width}px)}}to{{transform:none}}}}.sweep{{animation-name:sweep}}")
    if motion == "pulse" and not smil:
        css.append("@keyframes pulse{0%,100%{transform:scale(1)}50%{transform:scale(1.45)}}.pulse{animation-name:pulse}")
    clip = f'<clipPath id="r"><rect width="{width}" height="{height}" rx="3"/></clipPath>'
    head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
            f'role="img" aria-label="{html.escape(title, quote=True)}"><title>{html.escape(title)}</title>')
    if motion == "none":
        body = f'<g clip-path="url(#r)">{"".join(still)}</g>'
        style = ""
    elif smil:
        # The still copy is hidden by a presentation attribute, so a host that strips <style>
        # still plays the animation once; the reduced-motion rule swaps the two groups.
        body = (f'<g clip-path="url(#r)"><g class="anim">{"".join(rest)}{"".join(anim)}</g>'
                f'<g class="still" display="none">{"".join(still)}</g></g>')
        style = "<style>@media (prefers-reduced-motion: reduce){.anim{display:none}.still{display:inline}}</style>"
    else:
        body = f'<g clip-path="url(#r)">{"".join(rest)}{"".join(anim)}</g>'
        style = (f"<style>.m{{animation-duration:{_n(duration)}s;animation-delay:{_n(delay)}s;animation-iteration-count:{plays};"
                 f"animation-fill-mode:both;animation-timing-function:cubic-bezier(.2,0,0,1)}}{''.join(css)}"
                 "@media (prefers-reduced-motion: reduce){.m{animation:none}}</style>")
    svg = f"{head}{style}<defs>{clip}</defs>{body}</svg>\n"
    static_svg = f'{head}<defs>{clip}</defs><g clip-path="url(#r)">{"".join(still)}</g></svg>\n'
    report = {"width": width, "height": height, "segments_px": [left, right],
              "label_width": round(label_w, 2), "value_width": round(value_w, 2),
              "value_box": round(value_box, 2), "text_width_source": source, "motion": motion, "engine": engine,
              "plays": plays, "motion_ms": round(total * 1000), "title": title,
              "settled_state": "base attributes equal the final animated state; the still SVG is that state",
              "notes": []}
    if source == "estimated":
        report["notes"].append("text widths are estimates; pass --font with the face you expect, and view the badge at size")
    report["notes"].append("fonts are not embedded; image embeds render with the viewer's fonts, textLength keeps the width")
    if engine == "smil" and motion != "none":
        report["notes"].append("SMIL ignores reduced-motion settings; the embedded still copy covers viewers whose host applies the CSS rule")
    return svg, static_svg, report


def build_spritesheet(frames_dir, pattern, columns, durations, output, map_path, force=False):
    from PIL import Image
    files = sorted((p for p in Path(frames_dir).glob(pattern) if p.is_file()), key=natural_key)
    if not files:
        raise ValueError(f"no frames match {pattern}")
    if len(durations) not in (1, len(files)):
        raise ValueError(f"{len(durations)} durations for {len(files)} frames")
    durations = durations * len(files) if len(durations) == 1 else durations
    images = [Image.open(p).convert("RGBA") for p in files]
    size = images[0].size
    for path, image in zip(files, images):
        if image.size != size:
            raise ValueError(f"{path.name} is {image.size}; all frames must be {size}")
    columns = max(1, min(columns, len(images)))
    rows = -(-len(images) // columns)
    sheet = Image.new("RGBA", (size[0] * columns, size[1] * rows), (0, 0, 0, 0))
    cells = []
    for index, (path, image, ms) in enumerate(zip(files, images, durations)):
        x, y = (index % columns) * size[0], (index // columns) * size[1]
        sheet.paste(image, (x, y))
        cells.append({"index": index, "file": path.name, "x": x, "y": y, "w": size[0], "h": size[1], "duration_ms": ms})
    save_image(sheet, output, force=force, format="PNG")
    frame_map = {"sheet": Path(output).name, "frame_size": list(size), "columns": columns, "rows": rows,
                 "total_ms": sum(durations), "frames": cells}
    write_text(map_path, json.dumps(frame_map, indent=2) + "\n", force=force)
    return frame_map


def _self_test():
    import xml.etree.ElementTree as ET
    from badge_svg_lint import lint
    results = {}
    cases = [dict(motion="reveal"), dict(motion="change", previous_value="running"),
             dict(motion="scan"), dict(motion="pulse", dot="#2da44e"),
             dict(motion="progress", value="72%", progress=0.72, previous_progress=0.4), dict(motion="none")]
    for engine in ("smil", "css"):
        for case in cases:
            args = {"label": "build", "value": "passing", **case, "engine": engine}
            svg, still, report = build_badge(**args)
            ET.fromstring(svg)
            ET.fromstring(still)
            verdict = lint(svg, "img")
            assert verdict["status"] == "PASS", (engine, case, verdict["findings"])
            assert lint(still, "img")["status"] == "PASS"
            assert "<animate" not in still and "animation" not in still
            left, right = report["segments_px"]
            assert isinstance(left, int) and left + right == report["width"]
            assert f'<rect x="{left}" width="{right}"' in svg and f'<rect width="{report["width"]}" height="20" fill=' not in svg, \
                "segment fills must meet edge to edge, not stack"
            results[f"{engine}:{case['motion']}"] = report["width"]
    _, _, wide = build_badge("v", "1.10.0", motion="change", previous_value="1.9.12")
    assert wide["value_box"] >= wide["value_width"]
    try:
        build_badge("a", "b", plays=0)
        raise AssertionError("infinite plays accepted")
    except ValueError:
        pass
    try:
        from PIL import Image
    except ImportError:
        results["spritesheet"] = "NOT RUN (Pillow absent)"
        return {"status": "PASS", "widths": results}
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(5):
            Image.new("RGBA", (12, 8), (i * 40, 0, 0, 255)).save(Path(tmp) / f"f{i}.png")
        frame_map = build_spritesheet(tmp, "f*.png", 2, [80], Path(tmp) / "out" / "s.png", Path(tmp) / "out" / "s.json")
        assert frame_map["rows"] == 3 and frame_map["total_ms"] == 400 and frame_map["frames"][3]["x"] == 12
        try:
            build_spritesheet(tmp, "f*.png", 2, [80], Path(tmp) / "out" / "s.png", Path(tmp) / "out" / "s.json")
            raise AssertionError("overwrite was not refused")
        except FileExistsError:
            pass
        results["spritesheet"] = "PASS"
    return {"status": "PASS", "widths": results}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true")
    sub = parser.add_subparsers(dest="command")
    b = sub.add_parser("badge", help="build a finite, settle-first SVG badge")
    b.add_argument("--label", default="")
    b.add_argument("--value", required=True)
    b.add_argument("--previous-value")
    b.add_argument("--motion", choices=["reveal", "change", "scan", "pulse", "progress", "none"], default="reveal")
    b.add_argument("--engine", choices=["smil", "css"], default="smil")
    b.add_argument("--progress", type=float)
    b.add_argument("--previous-progress", type=float, default=0.0)
    b.add_argument("--dot")
    b.add_argument("--theme", choices=sorted(THEMES), default="light")
    b.add_argument("--label-fill")
    b.add_argument("--value-fill")
    b.add_argument("--text-fill")
    b.add_argument("--height", type=int, default=20)
    b.add_argument("--font-size", type=float, default=11.0)
    b.add_argument("--font", help="font file used to measure text width")
    b.add_argument("--font-family", default="Verdana,DejaVu Sans,sans-serif")
    b.add_argument("--duration", type=float, default=0.6, help="seconds per play")
    b.add_argument("--delay", type=float, default=0.2, help="seconds before the first play")
    b.add_argument("--plays", type=int, default=1)
    b.add_argument("--title")
    b.add_argument("--output", required=True)
    b.add_argument("--static-output")
    b.add_argument("--report")
    b.add_argument("--force", action="store_true")
    s = sub.add_parser("spritesheet", help="pack frames into a sprite sheet and frame map")
    s.add_argument("--frames", required=True)
    s.add_argument("--pattern", default="*.png")
    s.add_argument("--columns", type=int, default=8)
    s.add_argument("--durations", required=True, help="one exposure in ms for all frames, or one per frame")
    s.add_argument("--output", required=True)
    s.add_argument("--map", required=True)
    s.add_argument("--force", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        emit_json(_self_test())
        return 0
    if args.command == "badge":
        svg, still, report = build_badge(args.label, args.value, args.motion, args.engine, args.previous_value, args.progress,
                                         args.previous_progress, args.dot, args.theme, args.label_fill, args.value_fill,
                                         args.text_fill, args.height, args.font_size, args.font, args.font_family,
                                         args.duration, args.delay, args.plays, args.title)
        report["output"] = write_text(args.output, svg, args.force)
        if args.static_output:
            report["static_output"] = write_text(args.static_output, still, args.force)
        emit_json({"tool": "compact_motion_builder", "status": "PASS", **report}, args.report, args.force)
        return 0
    if args.command == "spritesheet":
        durations = [float(v) for v in args.durations.split(",")]
        frame_map = build_spritesheet(args.frames, args.pattern, args.columns, durations, args.output, args.map, args.force)
        emit_json({"tool": "compact_motion_builder", "status": "PASS", **frame_map})
        return 0
    parser.error("choose badge, spritesheet or --self-test")


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Inspect real OpenType font resources, metrics, axes, features and glyph geometry."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
import tempfile
from pathlib import Path
from typing import Any

try:
    from fontTools.pens.boundsPen import BoundsPen
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont
except ImportError as exc:  # pragma: no cover - handled at CLI boundary
    TTFont = None  # type: ignore[assignment]
    IMPORT_ERROR = exc
else:
    IMPORT_ERROR = None

TOOL = "font_probe"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def name_value(font: Any, name_id: int) -> str | None:
    if "name" not in font:
        return None
    names = font["name"].names
    preferred = sorted(names, key=lambda n: (n.nameID != name_id, n.platformID != 3, n.langID != 0x409))
    for record in preferred:
        if record.nameID != name_id:
            continue
        try:
            return record.toUnicode()
        except Exception:
            continue
    return None


def finite_number(text: str, label: str) -> float:
    try:
        value = float(text)
    except ValueError as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(value):
        raise ValueError(f"{label} must be finite")
    return value


def parse_location(items: list[str]) -> dict[str, float]:
    location: dict[str, float] = {}
    for item in items:
        if "=" not in item:
            raise ValueError("--location values must use TAG=VALUE")
        tag, raw = item.split("=", 1)
        tag = tag.strip()
        if len(tag) != 4:
            raise ValueError(f"axis tag must be four characters: {tag!r}")
        if tag in location:
            raise ValueError(f"duplicate axis location: {tag}")
        location[tag] = finite_number(raw, f"location {tag}")
    return location


def axis_records(font: Any) -> list[dict[str, Any]]:
    if "fvar" not in font:
        return []
    rows = []
    for axis in font["fvar"].axes:
        rows.append({
            "tag": axis.axisTag,
            "min": axis.minValue,
            "default": axis.defaultValue,
            "max": axis.maxValue,
            "name": str(font["name"].getName(axis.axisNameID, 3, 1, 0x409) or axis.axisTag),
        })
    return rows


def feature_tags(font: Any, table_tag: str) -> list[str]:
    if table_tag not in font:
        return []
    table = font[table_tag].table
    feature_list = getattr(table, "FeatureList", None)
    if feature_list is None:
        return []
    return sorted({record.FeatureTag for record in feature_list.FeatureRecord})


def embedding_flags(font: Any) -> dict[str, Any] | None:
    if "OS/2" not in font:
        return None
    value = int(font["OS/2"].fsType)
    labels = []
    for bit, label in (
        (0x0002, "restricted-license-embedding"),
        (0x0004, "preview-print-embedding"),
        (0x0008, "editable-embedding"),
        (0x0100, "no-subsetting"),
        (0x0200, "bitmap-embedding-only"),
    ):
        if value & bit:
            labels.append(label)
    if value == 0:
        labels.append("installable-embedding-bit-pattern")
    return {
        "raw_fsType": value,
        "flags": labels,
        "interpretation_boundary": (
            "OS/2 fsType is font metadata, not the font licence itself. "
            "Check the actual licence and delivery agreement before redistribution."
        ),
    }


def validate_location(font: Any, location: dict[str, float]) -> None:
    axes = {row["tag"]: row for row in axis_records(font)}
    for tag, value in location.items():
        if tag not in axes:
            raise ValueError(f"font has no variation axis {tag}")
        axis = axes[tag]
        if not float(axis["min"]) <= value <= float(axis["max"]):
            raise ValueError(
                f"{tag}={value} outside {axis['min']}..{axis['max']}"
            )


def metric_record(font: Any) -> dict[str, Any]:
    head = font["head"]
    hhea = font["hhea"]
    row: dict[str, Any] = {
        "units_per_em": int(head.unitsPerEm),
        "hhea": {
            "ascent": int(hhea.ascent),
            "descent": int(hhea.descent),
            "line_gap": int(hhea.lineGap),
        },
    }
    if "OS/2" in font:
        os2 = font["OS/2"]
        row["os2"] = {
            "weight_class": int(os2.usWeightClass),
            "width_class": int(os2.usWidthClass),
            "typo_ascender": int(os2.sTypoAscender),
            "typo_descender": int(os2.sTypoDescender),
            "typo_line_gap": int(os2.sTypoLineGap),
            "x_height": int(getattr(os2, "sxHeight", 0) or 0),
            "cap_height": int(getattr(os2, "sCapHeight", 0) or 0),
        }
    return row


def printable_chars(text: str) -> list[str]:
    return list(dict.fromkeys(ch for ch in text if ch.isprintable() and not ch.isspace()))


def glyph_record(font: Any, glyph_name: str) -> dict[str, Any]:
    from fontTools.pens.recordingPen import RecordingPen

    glyph_set = font.getGlyphSet()
    if glyph_name not in glyph_set:
        raise ValueError(f"unknown glyph: {glyph_name}")
    bounds_pen = BoundsPen(glyph_set)
    glyph_set[glyph_name].draw(bounds_pen)
    rec = RecordingPen()
    glyph_set[glyph_name].draw(rec)
    ops: dict[str, int] = {}
    for operator, _points in rec.value:
        ops[operator] = ops.get(operator, 0) + 1
    advance = left_side_bearing = None
    if "hmtx" in font and glyph_name in font["hmtx"].metrics:
        advance, left_side_bearing = font["hmtx"].metrics[glyph_name]
    return {
        "glyph": glyph_name,
        "advance_width": advance,
        "left_side_bearing": left_side_bearing,
        "ink_bounds": list(bounds_pen.bounds) if bounds_pen.bounds is not None else None,
        "drawing_operations": ops,
        "interpretation_boundary": (
            "Bounds and outline operations describe font geometry. They do not prove "
            "optical equality, shaping behaviour or interpolation quality."
        ),
    }


def codepoint_label(ch: str) -> str:
    return f"U+{ord(ch):04X}"


def inspect_font(
    path: Path,
    *,
    text: str,
    requested_glyphs: list[str],
    location: dict[str, float],
    font_number: int,
    expected_sha256: str | None,
    require_text_coverage: bool,
) -> dict[str, Any]:
    if TTFont is None:
        raise RuntimeError(f"fontTools is required: {IMPORT_ERROR}")
    path = path.expanduser().resolve()
    if not path.is_file():
        raise ValueError(f"font file does not exist: {path}")
    digest = sha256_file(path)
    findings: list[dict[str, str]] = []
    if expected_sha256 and digest.lower() != expected_sha256.lower():
        findings.append({"level": "FAIL", "code": "sha256-mismatch", "message": "font bytes do not match --expect-sha256"})

    font = TTFont(path, fontNumber=font_number, lazy=False)
    try:
        original_axes = axis_records(font)
        if location:
            validate_location(font, location)
            font = instantiateVariableFont(font, location, inplace=False, optimize=False)
        cmap = font.getBestCmap() or {}
        chars = printable_chars(text)
        missing = [codepoint_label(ch) for ch in chars if ord(ch) not in cmap]
        coverage = [
            {"character": ch, "codepoint": codepoint_label(ch), "glyph": cmap.get(ord(ch))}
            for ch in chars
        ]
        if missing:
            findings.append({
                "level": "FAIL" if require_text_coverage else "WARN",
                "code": "missing-codepoints",
                "message": "font cmap does not encode: " + ", ".join(missing),
            })
        glyph_names = list(dict.fromkeys(requested_glyphs + [row["glyph"] for row in coverage if row["glyph"]]))
        geometry = [glyph_record(font, glyph_name) for glyph_name in glyph_names]
        levels = {row["level"] for row in findings}
        status = "FAIL" if "FAIL" in levels else ("WARN" if "WARN" in levels else "PASS")
        return {
            "tool": TOOL,
            "status": status,
            "font": {
                "path": str(path),
                "bytes": path.stat().st_size,
                "sha256": digest,
                "font_number": font_number,
                "names": {
                    "family": name_value(font, 16) or name_value(font, 1),
                    "subfamily": name_value(font, 17) or name_value(font, 2),
                    "legacy_family": name_value(font, 1),
                    "legacy_subfamily": name_value(font, 2),
                    "typographic_family": name_value(font, 16),
                    "typographic_subfamily": name_value(font, 17),
                    "full_name": name_value(font, 4),
                    "postscript_name": name_value(font, 6),
                },
            },
            "metrics": metric_record(font),
            "variation_axes": original_axes,
            "instantiated_location": location,
            "features": {
                "GSUB": feature_tags(font, "GSUB"),
                "GPOS": feature_tags(font, "GPOS"),
            },
            "embedding": embedding_flags(font),
            "text_coverage": {
                "text": text,
                "characters": coverage,
                "missing_codepoints": missing,
                "interpretation_boundary": (
                    "cmap coverage only establishes encoded codepoints. Complex scripts still "
                    "require shaping in the target renderer, with the actual language and direction."
                ),
            },
            "glyph_geometry": geometry,
            "findings": findings,
        }
    finally:
        font.close()


def emit(obj: dict[str, Any], output: str | None, force: bool = False) -> None:
    payload = json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
    if output:
        p = Path(output).expanduser().resolve()
        if p.exists() and not force:
            raise ValueError(f"output exists; pass --force to replace it: {p}")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(payload, encoding="utf-8")
    else:
        sys.stdout.write(payload)


def build_test_font(path: Path) -> None:
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen

    glyph_order = [".notdef", "space", "A", "O", "zero"]
    glyphs = {}
    for glyph_name in glyph_order:
        pen = TTGlyphPen(None)
        if glyph_name == "A":
            pen.moveTo((60, 0)); pen.lineTo((300, 700)); pen.lineTo((540, 0)); pen.closePath()
        elif glyph_name == "O":
            pen.moveTo((40, -10)); pen.lineTo((40, 710)); pen.lineTo((560, 710)); pen.lineTo((560, -10)); pen.closePath()
        elif glyph_name == "zero":
            pen.moveTo((50, 0)); pen.lineTo((50, 680)); pen.lineTo((550, 680)); pen.lineTo((550, 0)); pen.closePath()
        glyphs[glyph_name] = pen.glyph()

    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(glyph_order)
    fb.setupCharacterMap({32: "space", 65: "A", 79: "O", 48: "zero"})
    fb.setupGlyf(glyphs)
    fb.setupHorizontalMetrics({name: (600, 0) for name in glyph_order})
    fb.setupHorizontalHeader(ascent=800, descent=-200, lineGap=100)
    fb.setupOS2(
        sTypoAscender=800,
        sTypoDescender=-200,
        sTypoLineGap=100,
        usWinAscent=800,
        usWinDescent=200,
        sxHeight=500,
        sCapHeight=700,
    )
    fb.setupNameTable({
        "familyName": "Kinetic Probe Test",
        "styleName": "Regular",
        "uniqueFontIdentifier": "Kinetic Probe Test Regular",
        "fullName": "Kinetic Probe Test Regular",
        "psName": "KineticProbeTest-Regular",
    })
    fb.setupPost()
    fb.setupMaxp()
    fb.save(path)


def self_test() -> dict[str, Any]:
    if TTFont is None:
        return {"tool": TOOL, "status": "NOT RUN", "reason": f"fontTools is required: {IMPORT_ERROR}"}
    with tempfile.TemporaryDirectory(prefix="kinetic-font-probe-") as tmp:
        path = Path(tmp) / "probe-test.ttf"
        build_test_font(path)
        report = inspect_font(
            path,
            text="AO0",
            requested_glyphs=[],
            location={},
            font_number=0,
            expected_sha256=sha256_file(path),
            require_text_coverage=True,
        )
        checks = {
            "status": report["status"] == "PASS",
            "family": report["font"]["names"]["family"] == "Kinetic Probe Test",
            "coverage": report["text_coverage"]["missing_codepoints"] == [],
            "metrics": report["metrics"]["os2"]["cap_height"] == 700,
            "geometry": any(row["glyph"] == "O" and row["ink_bounds"] == [0, -10, 520, 710] for row in report["glyph_geometry"]),
            "embedding_boundary": "licence" in report["embedding"]["interpretation_boundary"],
        }
        return {
            "tool": TOOL,
            "status": "PASS" if all(checks.values()) else "FAIL",
            "checks": checks,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("font", nargs="?", type=Path, help="OpenType/TrueType font or collection path")
    parser.add_argument("--font-number", type=int, default=0, help="font index for TTC/OTC collections")
    parser.add_argument("--text", default="", help="text whose encoded codepoints and glyph geometry should be inspected")
    parser.add_argument("--glyph", action="append", default=[], help="glyph name to inspect; repeat as needed")
    parser.add_argument("--location", action="append", default=[], help="instantiate variable font at TAG=VALUE; repeat as needed")
    parser.add_argument("--expect-sha256", help="fail if the exact font bytes do not match this digest")
    parser.add_argument("--require-text-coverage", action="store_true", help="treat missing cmap codepoints as FAIL instead of WARN")
    parser.add_argument("--output", help="optional path for the JSON report")
    parser.add_argument("--force", action="store_true", help="replace an existing output path")
    parser.add_argument("--self-test", action="store_true", help="run a deterministic generated-font fixture")
    args = parser.parse_args()

    try:
        if args.self_test:
            report = self_test()
        else:
            if args.font is None:
                parser.error("font is required unless --self-test is used")
            report = inspect_font(
                args.font,
                text=args.text,
                requested_glyphs=args.glyph,
                location=parse_location(args.location),
                font_number=args.font_number,
                expected_sha256=args.expect_sha256,
                require_text_coverage=args.require_text_coverage,
            )
        emit(report, args.output, args.force)
        if report.get("status") in {"PASS", "WARN"}:
            return 0
        if report.get("status") == "NOT RUN":
            return 4
        return 1
    except (ValueError, OSError, RuntimeError, KeyError, TypeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

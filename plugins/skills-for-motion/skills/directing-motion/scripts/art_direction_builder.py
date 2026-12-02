#!/usr/bin/env python3
"""Build visual territory boards, style-frame sheets, and hierarchy stress sheets.

This tool creates review images from supplied stills. It does not decide which
territory is stronger or whether hierarchy is perceptually successful.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import tempfile
from pathlib import Path
from typing import Any

class BuilderError(ValueError):
    pass


def pillow():
    try:
        from PIL import Image, ImageDraw, ImageFilter, ImageOps
    except Exception as exc:
        raise BuilderError("Pillow is required for art_direction_builder.py") from exc
    return Image, ImageDraw, ImageFilter, ImageOps


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def collect(folder: Path, pattern: str) -> list[Path]:
    if not folder.is_dir():
        raise BuilderError(f"input directory does not exist: {folder}")
    files = [path for path in sorted(folder.glob(pattern)) if path.is_file()]
    if not files:
        raise BuilderError(f"no files matched {pattern!r} in {folder}")
    return files

def validate_layout(columns: int, cell_w: int, cell_h: int, blur_radius: float) -> None:
    if columns < 1 or columns > 20:
        raise BuilderError("columns must be between 1 and 20")
    if cell_w < 32 or cell_w > 4096 or cell_h < 32 or cell_h > 4096:
        raise BuilderError("cell dimensions must be between 32 and 4096 pixels")
    if blur_radius < 0 or blur_radius > 100:
        raise BuilderError("blur_radius must be between 0 and 100")


def build_sheet(files: list[Path], columns: int, cell_w: int, cell_h: int,
                labels: bool, hierarchy: bool, blur_radius: float):
    Image, ImageDraw, ImageFilter, ImageOps = pillow()
    rows = math.ceil(len(files) / columns)
    label_h = 30 if labels else 0
    canvas = Image.new("RGB", (columns * cell_w, rows * (cell_h + label_h)), (20, 20, 20))
    draw = ImageDraw.Draw(canvas)
    for index, path in enumerate(files):
        try:
            with Image.open(path) as source:
                source.load()
                image = source.convert("RGB")
        except Exception as exc:
            raise BuilderError(f"cannot decode {path}: {exc}") from exc
        if hierarchy:
            image = ImageOps.grayscale(image).convert("RGB")
            if blur_radius > 0:
                image = image.filter(ImageFilter.GaussianBlur(blur_radius))
        image = ImageOps.contain(image, (cell_w, cell_h))
        left = (index % columns) * cell_w + (cell_w - image.width) // 2
        top = (index // columns) * (cell_h + label_h) + (cell_h - image.height) // 2
        canvas.paste(image, (left, top))
        if labels:
            draw.text(((index % columns) * cell_w + 6,
                       (index // columns) * (cell_h + label_h) + cell_h + 7),
                      path.stem, fill=(235, 235, 235))
    return canvas

def write_sheet(kind: str, input_dir: Path, pattern: str, output: Path,
                columns: int, cell_w: int, cell_h: int, labels: bool,
                blur_radius: float, force: bool) -> dict[str, Any]:
    validate_layout(columns, cell_w, cell_h, blur_radius)
    output = output.resolve()
    if output.exists() and not force:
        raise BuilderError(f"output exists; use --force to replace: {output}")
    files = collect(input_dir.resolve(), pattern)
    hierarchy = kind == "hierarchy-sheet"
    image = build_sheet(files, columns, cell_w, cell_h, labels or hierarchy,
                        hierarchy, blur_radius)
    output.parent.mkdir(parents=True, exist_ok=True)
    try:
        image.save(output)
    except Exception as exc:
        raise BuilderError(f"cannot write output {output}: {exc}") from exc

    Image, _, _, _ = pillow()
    try:
        with Image.open(output) as check:
            check.load()
            dimensions = [check.width, check.height]
    except Exception as exc:
        raise BuilderError(f"written output cannot be reopened: {exc}") from exc
    return {
        "status": "PASS",
        "operation": kind,
        "input_count": len(files),
        "inputs": [str(path.resolve()) for path in files],
        "output": str(output),
        "dimensions": dimensions,
        "sha256": sha256(output),
        "interpretation": "artefact construction completed; visual/art-direction judgement remains required"
    }


def emit(result: dict[str, Any]) -> None:
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))

def self_test() -> dict[str, Any]:
    try:
        Image, ImageDraw, _, _ = pillow()
    except BuilderError as exc:
        return {"status": "NOT RUN", "operation": "self-test", "reason": str(exc)}
    with tempfile.TemporaryDirectory(prefix="directing-motion-builder-") as temp:
        root = Path(temp)
        source = root / "source"
        source.mkdir()
        for index in range(4):
            image = Image.new("RGB", (160 + 20 * index, 100 + 10 * index), (25 * index, 80, 140))
            draw = ImageDraw.Draw(image)
            draw.rectangle((20 + 5 * index, 20, 80 + 10 * index, 70), fill=(220, 220, 220))
            image.save(source / f"frame-{index}.png")
        territory = write_sheet("territory-board", source, "*.png", root / "territory.png", 2, 180, 120, True, 1.4, False)
        style = write_sheet("styleframe-sheet", source, "*.png", root / "style.png", 2, 180, 120, False, 1.4, False)
        hierarchy = write_sheet("hierarchy-sheet", source, "*.png", root / "hierarchy.png", 2, 180, 120, True, 2.0, False)
        checks = {
            "territory_artifact": Path(territory["output"]).is_file(),
            "style_artifact": Path(style["output"]).is_file(),
            "hierarchy_artifact": Path(hierarchy["output"]).is_file(),
            "distinct_outputs": len({territory["sha256"], style["sha256"], hierarchy["sha256"]}) == 3,
        }
    return {"status": "PASS" if all(checks.values()) else "FAIL", "operation": "self-test", "checks": checks}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true", help="create and verify deterministic fixture sheets")
    sub = parser.add_subparsers(dest="command")
    for name, help_text in [
        ("territory-board", "assemble labelled visual references into a territory board"),
        ("styleframe-sheet", "assemble style frames into a review contact sheet"),
        ("hierarchy-sheet", "build greyscale blurred thumbnails for hierarchy diagnosis")
    ]:
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("--input-dir", type=Path, required=True)
        cmd.add_argument("--pattern", default="*.png")
        cmd.add_argument("--columns", type=int, default=4)
        cmd.add_argument("--cell-w", type=int, default=320)
        cmd.add_argument("--cell-h", type=int, default=180)
        cmd.add_argument("--output", type=Path, required=True)
        cmd.add_argument("--force", action="store_true")
        cmd.add_argument("--labels", action="store_true", help="show source stems below cells")
        cmd.add_argument("--blur-radius", type=float, default=1.4,
                         help="hierarchy-sheet Gaussian blur radius; ignored by other operators")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        if args.self_test:
            result = self_test()
            emit(result)
            return 4 if result["status"] == "NOT RUN" else (1 if result["status"] == "FAIL" else 0)
        if not args.command:
            raise BuilderError("choose an operator or --self-test")
        result = write_sheet(
            args.command, args.input_dir, args.pattern, args.output,
            args.columns, args.cell_w, args.cell_h, args.labels,
            args.blur_radius, args.force,
        )
        emit(result)
        return 0
    except BuilderError as exc:
        emit({"status": "FAIL", "operation": getattr(args, "command", None), "error": str(exc)})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
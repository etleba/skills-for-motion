#!/usr/bin/env python3
"""Validate a badge delivery bundle against its manifest (assets/badge-manifest.schema.json).

For every asset it resolves the path inside the bundle (paths that escape the bundle fail), checks
the file exists and matches a declared SHA-256, inspects the real container (format, size, frames,
play count, motion length) and compares it with what the manifest declares. Then it checks:
- an "animated" asset really animates and a "static" asset really does not;
- every animated asset has a static partner of the same size (the reduced-motion and fallback image);
- declared play counts against decoded ones, and byte and motion-length budgets;
- SVG assets with badge_svg_lint.py in image-embed context;
- the embed snippet: every src/srcset it uses is a bundle asset, alt text is present, and the outer link
  (the only clickable part of an image badge) is an absolute http(s) URL when one is declared.

Usage:
  validate_badge_bundle.py manifest.json [--output r.json [--force]]
  validate_badge_bundle.py --self-test
Exit code 1 when anything FAILs.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _compact_io import emit_json, finding, load_json, overall  # noqa: E402
from _schema_check import validate as schema_errors  # noqa: E402
from badge_media_inspect import inspect_path  # noqa: E402
from badge_svg_lint import lint  # noqa: E402


def _inside(base, path):
    try:
        path.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


def validate(manifest_path):
    manifest_path = Path(manifest_path)
    spec = load_json(manifest_path)
    problems = schema_errors(spec, "badge-manifest.schema.json")
    if problems:
        # A manifest that breaks its schema is reported as FAIL findings, like every other check here;
        # the structural checks below assume a valid manifest, so they are skipped.
        findings = [finding("FAIL", "manifest-schema", message) for message in problems]
        return {"tool": "validate_badge_bundle", "manifest": str(manifest_path), "assets": [],
                "findings": findings, "status": overall(findings)}
    base = (manifest_path.parent / spec.get("base_dir", ".")).resolve()
    budgets = spec.get("budgets", {})
    findings, assets, by_id, by_path = [], [], {}, {}
    schema_path = Path(__file__).resolve().parent.parent / "assets" / "badge-manifest.schema.json"
    try:
        import json as _json
        from jsonschema import Draft202012Validator
        for error in Draft202012Validator(_json.loads(schema_path.read_text(encoding="utf-8"))).iter_errors(spec):
            findings.append(finding("FAIL", "manifest-schema", error.message, at="/".join(str(p) for p in error.absolute_path)))
    except ImportError:
        pass  # structural checks below still run; schema validation needs the jsonschema package
    for asset in spec.get("assets", []):
        ident = asset["id"]
        row = {"id": ident, "role": asset.get("role"), "path": asset.get("path")}
        path = base / asset["path"]
        if not _inside(base, path):
            findings.append(finding("FAIL", "path-escapes-bundle", "asset path leaves the bundle directory", id=ident))
            assets.append(row)
            continue
        if not path.is_file():
            findings.append(finding("FAIL", "missing-asset", "asset file does not exist", id=ident, path=str(path)))
            assets.append(row)
            continue
        data = path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if asset.get("sha256") and asset["sha256"].lower() != digest:
            findings.append(finding("FAIL", "hash-mismatch", "file differs from the declared SHA-256", id=ident))
        report = inspect_path(path, asset.get("width"), asset.get("height"), asset.get("max_bytes") or budgets.get("max_bytes"),
                              allow_infinite=True)
        media = report["media"]
        for item in report["findings"]:
            if item["code"] in ("width-mismatch", "height-mismatch", "over-budget", "decode-failure", "truncated", "unknown-format"):
                findings.append(dict(item, details={**item.get("details", {}), "id": ident}))
        if asset.get("format") and asset["format"].upper() not in (media["format"], "PNG" if media["format"] == "APNG" else ""):
            findings.append(finding("FAIL", "format-mismatch", "declared format differs from the file", id=ident,
                                    declared=asset["format"], detected=media["format"]))
        animated = bool(media.get("animated"))
        if asset.get("role") == "animated" and not animated:
            findings.append(finding("FAIL", "not-animated", "asset declared animated has no animation", id=ident))
        if asset.get("role") == "static" and animated:
            findings.append(finding("FAIL", "static-animates", "asset declared static contains animation", id=ident))
        loop = media.get("loop") or {}
        if asset.get("plays") is not None and media["format"] in ("GIF", "APNG", "WEBP"):
            decoded = 0 if loop.get("infinite") else loop.get("plays")
            if decoded != asset["plays"]:
                findings.append(finding("FAIL", "plays-mismatch", "declared play count differs from the file",
                                        id=ident, declared=asset["plays"], decoded=decoded))
        exposure = media.get("motion_exposure_ms")
        limit = budgets.get("max_motion_ms")
        if animated and limit is not None and (exposure is None and media["format"] != "SVG" or (exposure or 0) > limit):
            findings.append(finding("FAIL", "motion-over-budget", "animation runs longer than the motion budget",
                                    id=ident, exposure_ms=exposure, budget_ms=limit))
        if media["format"] == "SVG":
            verdict = lint(data.decode("utf-8", errors="replace"), "img", allow_infinite=False)
            row["svg_lint"] = verdict["status"]
            for item in verdict["findings"]:
                if item["status"] == "FAIL" or item["code"] in ("infinite-smil", "infinite-css"):
                    findings.append(dict(item, details={**item.get("details", {}), "id": ident}))
        row.update({"format": media["format"], "width": media.get("width"), "height": media.get("height"),
                    "animated": animated, "bytes": len(data), "sha256": digest, "plays": loop.get("plays")})
        assets.append(row)
        by_id[ident] = row
        by_path[str(Path(asset["path"]).as_posix())] = row
    pairs = spec.get("pairs", [])
    paired = {p["animated"] for p in pairs}
    for pair in pairs:
        a, s = by_id.get(pair["animated"]), by_id.get(pair["static"])
        if a is None or s is None:
            findings.append(finding("FAIL", "pair-unknown-asset", "pair names an asset that is missing or invalid", pair=pair))
            continue
        if (a["width"], a["height"]) != (s["width"], s["height"]):
            findings.append(finding("FAIL", "pair-size-mismatch", "animated and static partners differ in size",
                                    animated=a["id"], static=s["id"]))
    if spec.get("require_static_pair", True):
        for asset in spec.get("assets", []):
            if asset.get("role") == "animated" and asset["id"] not in paired:
                findings.append(finding("FAIL", "no-static-pair", "animated asset has no static partner for reduced motion and fallback",
                                        id=asset["id"]))
    embed = spec.get("embed")
    if embed:
        snippet = embed.get("snippet")
        if embed.get("snippet_path"):
            snippet_path = base / embed["snippet_path"]
            snippet = snippet_path.read_text(encoding="utf-8") if snippet_path.is_file() else None
            if snippet is None:
                findings.append(finding("FAIL", "missing-snippet", "embed snippet file does not exist"))
        if snippet:
            sources = re.findall(r'(?:src|srcset)\s*=\s*["\']([^"\']+)["\']', snippet)
            sources += re.findall(r"!\[[^\]]*\]\(([^)\s]+)", snippet)
            for src in sources:
                for item in src.split(","):
                    ref = item.strip().split(" ")[0]
                    if ref.startswith(("http://", "https://")):
                        continue
                    if ref not in by_path:
                        findings.append(finding("FAIL", "snippet-unknown-source", "snippet references a file that is not a bundle asset",
                                                src=ref))
            alt = re.findall(r'alt\s*=\s*["\']([^"\']*)["\']', snippet) + re.findall(r"!\[([^\]]*)\]", snippet)
            if not any(a.strip() for a in alt) and not (embed.get("alt") or "").strip():
                findings.append(finding("FAIL", "no-alt-text", "the embed has no alt text; it is the badge's accessible name"))
        link = embed.get("link")
        if link is not None and not re.match(r"https?://", link):
            findings.append(finding("FAIL", "link-not-absolute", "the outer link must be an absolute http(s) URL", link=link))
    return {"tool": "validate_badge_bundle", "manifest": str(manifest_path), "assets": assets,
            "findings": findings, "status": overall(findings)}


def _self_test():
    import json
    from compact_motion_builder import build_badge
    try:
        from PIL import Image
    except ImportError:
        Image = None
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "bundle"
        root.mkdir()
        svg, still, _ = build_badge("build", "passing", motion="scan")
        (root / "build.svg").write_bytes(svg.encode("utf-8"))
        (root / "build-still.svg").write_bytes(still.encode("utf-8"))
        snippet = ('<a href="https://example.org/runs/1"><picture><source media="(prefers-reduced-motion: reduce)" '
                   'srcset="build-still.svg"><img src="build.svg" alt="build: passing"></picture></a>')
        (root / "snippet.html").write_text(snippet, encoding="utf-8")
        manifest = {"assets": [{"id": "anim", "role": "animated", "path": "build.svg", "format": "SVG"},
                               {"id": "still", "role": "static", "path": "build-still.svg", "format": "SVG",
                                "sha256": __import__("hashlib").sha256(still.encode()).hexdigest()}],
                    "pairs": [{"animated": "anim", "static": "still"}],
                    "embed": {"snippet_path": "snippet.html", "link": "https://example.org/runs/1"},
                    "budgets": {"max_bytes": 20000, "max_motion_ms": 5000}}
        if Image is not None:
            frames = [Image.new("RGBA", (40, 12), (i * 50, 90, 160, 255)) for i in range(3)]
            frames[0].save(root / "spin.gif", save_all=True, append_images=frames[1:], duration=[100, 100, 600], loop=1)
            frames[-1].save(root / "spin.png")
            manifest["assets"] += [{"id": "gif", "role": "animated", "path": "spin.gif", "plays": 2, "width": 40, "height": 12},
                                   {"id": "png", "role": "static", "path": "spin.png", "width": 40, "height": 12}]
            manifest["pairs"].append({"animated": "gif", "static": "png"})
        path = root / "manifest.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        good = validate(path)
        assert good["status"] == "PASS", good["findings"]
        broken = json.loads(json.dumps(manifest))
        broken["assets"][1]["sha256"] = "0" * 64
        broken["assets"][0]["path"] = "../outside.svg"
        broken["assets"].append({"id": "lost", "role": "animated", "path": "lost.gif"})
        broken["embed"] = {"snippet": '<img src="other.svg">', "link": "/runs/1"}
        if Image is not None:
            broken["assets"][2]["plays"] = 0
            broken["assets"][3]["path"] = "spin.gif"
        path.write_text(json.dumps(broken), encoding="utf-8")
        bad = validate(path)
        codes = {f["code"] for f in bad["findings"]}
        expected = {"hash-mismatch", "path-escapes-bundle", "missing-asset", "snippet-unknown-source", "no-alt-text",
                    "link-not-absolute", "no-static-pair", "pair-unknown-asset"}
        if Image is not None:
            expected |= {"plays-mismatch", "static-animates"}
        assert expected <= codes and bad["status"] == "FAIL", expected - codes
    return {"status": "PASS", "checked_codes": sorted(expected)}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("manifest", nargs="?")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        emit_json(_self_test())
        return 0
    if not args.manifest:
        parser.error("give a manifest or --self-test")
    result = validate(args.manifest)
    emit_json(result, args.output, args.force, sources=[args.manifest])
    return 1 if result["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())

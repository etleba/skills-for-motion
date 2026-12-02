#!/usr/bin/env python3
"""Check a visual-development variant board against its real proof images.

A board is a set of candidate directions, each with the parameters that define it and the rendered proof
images that show it. This tool confirms the board is what it claims to be:

  * variant ids are unique and every required comparison parameter is given;
  * every proof file exists, decodes as an image, and is hashed (SHA-256) so the reviewed file is identifiable;
  * the proofs share a size, so cells are compared at one scale;
  * every declared parameter that should vary does vary, and at least one structural (non-cosmetic) parameter
    varies, so the board is made of alternatives and not of accessories;
  * the first proof of each variant is measurably different from the others in layout (a 16 x 16 grid of
    CIE L*) and in colour (mean CIELAB), so near-identical candidates are found before anyone compares them.
    A learned-feature distance is NOT RUN here: no embedding model is installed.

Input JSON (see assets/variant-board.schema.json):
  {"base_dir": ".", "required_parameters": ["silhouette", "edge"], "cosmetic_parameters": ["palette"],
   "min_layout_distance": 0.04, "min_colour_distance": 0.06,
   "variants": [{"id": "a", "label": "angular, hard edge", "parameters": {"silhouette": "angular", "edge": "hard"},
                 "proofs": ["a.png"]}]}
`items` is accepted in place of `variants`. Relative proof paths resolve against base_dir (default: the
folder of the input file). Distances are normalised: layout is the RMS L* difference over 100, colour the
CIE76 difference of mean colour over 50. A distance is a flag to look, not a verdict. Exit 0 for PASS or
WARN, 1 for FAIL, 2 for unusable input.

Usage
  variant_board_manifest.py board.json [--output report.json] [--force]
  variant_board_manifest.py --input board.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import _vd_core as core  # noqa: E402
from _schema_check import require_valid  # noqa: E402


def proof_features(path):
    from PIL import Image
    with Image.open(path) as im:
        im.seek(0)
        rgba = im.convert("RGBA")
    rgb = core.composite_rgb(rgba)
    small = np.asarray(Image.fromarray((rgb * 255 + 0.5).astype(np.uint8)).resize((16, 16), Image.BOX), dtype=np.float64) / 255
    lab = core.lab_from_rgb(rgb)
    return rgba.size, core.lstar_from_rgb(small), lab.reshape(-1, 3).mean(axis=0)


def analyse(spec, base=None):
    require_valid(spec, "variant-board.schema.json")
    variants = spec.get("variants", spec.get("items"))
    base_dir = Path(spec.get("base_dir") or base or ".").resolve()
    required = [str(p) for p in spec.get("required_parameters", [])]
    cosmetic = set(str(p) for p in spec.get("cosmetic_parameters", []))
    min_layout, min_colour = float(spec.get("min_layout_distance", 0.04)), float(spec.get("min_colour_distance", 0.06))
    findings, rows, seen = [], [], set()
    coverage = {k: set() for k in required}
    feats = {}
    for i, v in enumerate(variants):
        vid = str(v.get("id", i))
        if vid in seen:
            findings.append(core.finding("FAIL", "duplicate-id", f"variant id '{vid}' repeats", "give every variant its own id"))
        seen.add(vid)
        params = v.get("parameters") or {}
        missing = sorted(set(required) - set(params))
        if missing:
            findings.append(core.finding("FAIL", "missing-parameter", f"variant '{vid}' lacks required comparison parameter(s) {', '.join(missing)}",
                                         "state the value, even when it is the held default, so the comparison is complete"))
        for k in required:
            if k in params:
                coverage[k].add(json.dumps(params[k], sort_keys=True))
        if not v.get("label"):
            findings.append(core.finding("WARN", "no-label", f"variant '{vid}' has no comparison label", "label what this candidate is a hypothesis about"))
        proofs, sizes = [], []
        if not v.get("proofs"):
            findings.append(core.finding("WARN", "missing-proof", f"variant '{vid}' has no rendered proof", "render the variant before it is compared"))
        for pth in v.get("proofs") or []:
            p = Path(pth)
            p = p if p.is_absolute() else base_dir / p
            entry = {"path": str(p), "exists": p.exists(), "sha256": None}
            if not p.exists():
                findings.append(core.finding("FAIL", "missing-proof-file", f"variant '{vid}': proof file missing: {p}", "render it or correct the path"))
            else:
                entry["sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
                if p.suffix.lower() in core.IMAGE_SUFFIXES:
                    try:
                        size, grid, mean = proof_features(p)
                        entry["size"] = list(size)
                        sizes.append(size)
                        feats.setdefault(vid, (grid, mean))
                    except Exception as exc:
                        findings.append(core.finding("FAIL", "proof-unreadable", f"variant '{vid}': {p.name} does not decode as an image ({exc})", "re-export the proof"))
            proofs.append(entry)
        rows.append({"id": vid, "label": v.get("label"), "parameters": params, "proofs": proofs, "first_proof_size": list(sizes[0]) if sizes else None})
    cov = {k: {"unique_values": len(vs), "values": sorted(vs)} for k, vs in coverage.items()}
    for k, c in cov.items():
        if c["unique_values"] < 2 and len(variants) > 1:
            findings.append(core.finding("WARN", "no-variation", f"the board does not vary declared comparison parameter '{k}'",
                                         "vary it or drop it from required_parameters; a held parameter is a constant, not a comparison"))
    structural = [k for k in required if k not in cosmetic and cov[k]["unique_values"] >= 2]
    if len(variants) > 1 and required and not structural:
        findings.append(core.finding("WARN", "no-structural-variation", "only cosmetic parameters vary across the board",
                                     "change a governing idea (proportion, silhouette, edge logic, causal model, camera or timing), not only colour or surface"))
    first_sizes = {tuple(r["first_proof_size"]) for r in rows if r["first_proof_size"]}
    if len(first_sizes) > 1:
        findings.append(core.finding("WARN", "mixed-proof-sizes", f"the first proofs have {len(first_sizes)} different sizes",
                                     "re-render to one size so the candidates are compared at one scale"))
    pairs = []
    ids = [r["id"] for r in rows if r["id"] in feats]
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            ga, ma = feats[ids[a]]
            gb, mb = feats[ids[b]]
            layout = float(np.sqrt(((ga - gb) ** 2).mean()) / 100.0)
            colour = float(np.linalg.norm(ma - mb) / 50.0)
            row = {"a": ids[a], "b": ids[b], "layout_distance": round(layout, 4), "colour_distance": round(colour, 4)}
            if layout < min_layout and colour < min_colour:
                row["near_identical"] = True
                findings.append(core.finding("WARN", "near-identical-proofs", f"'{ids[a]}' and '{ids[b]}' differ by {layout:.3f} in layout and {colour:.3f} in colour",
                                             "they are one candidate shown twice; replace one with a different governing idea"))
            pairs.append(row)
    status = core.status_of(findings)
    return {"tool": "variant_board_manifest", "status": status, "variants": rows, "coverage": cov, "structural_parameters_varied": structural,
            "pairwise_distance": pairs,
            "distance_representations": {"layout": "16x16 CIE L* grid, RMS difference / 100", "colour": "mean CIELAB, CIE76 / 50",
                                         "learned_features": "NOT RUN (no embedding model is installed)"},
            "limits": {"min_layout_distance": min_layout, "min_colour_distance": min_colour}, "findings": findings}


def self_test():
    from PIL import Image, ImageDraw
    checks = 0
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)
        a = Image.new("RGB", (160, 120), (230, 230, 230))
        ImageDraw.Draw(a).ellipse((40, 20, 120, 100), fill=(30, 30, 30))
        a.save(td / "a.png")
        a.save(td / "a2.png")
        b = Image.new("RGB", (160, 120), (30, 30, 80))
        ImageDraw.Draw(b).rectangle((10, 70, 150, 110), fill=(240, 200, 60))
        b.save(td / "b.png")
        spec = {"required_parameters": ["silhouette", "palette"], "cosmetic_parameters": ["palette"],
                "variants": [{"id": "a", "label": "round", "parameters": {"silhouette": "round", "palette": "dark"}, "proofs": ["a.png"]},
                             {"id": "a2", "label": "round, other palette", "parameters": {"silhouette": "round", "palette": "light"}, "proofs": ["a2.png"]},
                             {"id": "b", "label": "wide", "parameters": {"silhouette": "wide", "palette": "dark"}, "proofs": ["b.png"]}]}
        rep = analyse(spec, td)
        assert rep["status"] == "WARN" and rep["structural_parameters_varied"] == ["silhouette"], rep["findings"]
        near = [p for p in rep["pairwise_distance"] if p.get("near_identical")]
        assert len(near) == 1 and {near[0]["a"], near[0]["b"]} == {"a", "a2"}
        assert all(len(p["sha256"]) == 64 for v in rep["variants"] for p in v["proofs"])
        checks += 3
        # cosmetic-only board, duplicate id, missing file, bad parameter
        bad = {"required_parameters": ["silhouette", "palette"], "cosmetic_parameters": ["silhouette", "palette"],
               "variants": [{"id": "a", "parameters": {"silhouette": "round"}, "proofs": ["a.png"]},
                            {"id": "a", "parameters": {"silhouette": "round", "palette": "x"}, "proofs": ["nope.png"]}]}
        rep = analyse(bad, td)
        codes = {f["code"] for f in rep["findings"]}
        assert rep["status"] == "FAIL" and {"duplicate-id", "missing-parameter", "missing-proof-file", "no-structural-variation"} <= codes, codes
        checks += 1
        # an input the schema rejects is an error, not a silent pass
        try:
            analyse({"variants": "nope"}, td)
            raise AssertionError("schema accepted a bad board")
        except ValueError:
            checks += 1
        (td / "board.json").write_text(json.dumps(spec))
        import contextlib
        import io
        quiet = io.StringIO()
        with contextlib.redirect_stdout(quiet), contextlib.redirect_stderr(quiet):
            first = main([str(td / "board.json"), "--output", str(td / "r.json")])
            again = main([str(td / "board.json"), "--output", str(td / "r.json")])
        assert first == 0 and (td / "r.json").exists() and again == 2
        checks += 2
    print('{"self_test": "PASS", "checks": %d}' % checks)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="board JSON (positional form)")
    ap.add_argument("--input", dest="input_flag", help="board JSON (flag form; equivalent to the positional input)")
    ap.add_argument("--output", help="also write the JSON report here")
    ap.add_argument("--force", action="store_true", help="replace an existing --output")
    ap.add_argument("--pretty", action="store_true", help="accepted for compatibility; reports are always indented")
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    args = ap.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    path = args.input_flag or args.input
    if not path:
        ap.error("give a board JSON file or --self-test")
    try:
        spec = core.load_json(path)
        report = analyse(spec, Path(path).resolve().parent)
        core.emit_json(report, args.output, args.force, sources=[path])
        return core.exit_code(report)
    except (ValueError, FileNotFoundError, FileExistsError, OSError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

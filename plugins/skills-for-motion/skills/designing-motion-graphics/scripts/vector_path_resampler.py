#!/usr/bin/env python3
"""Arc-length resample two polylines or closed outlines to the same point count so they can be morphed.

Input JSON (checked against assets/vector-resample.schema.json before anything runs):
  {"count": 48, "closed": true, "source": [[x, y], ...], "target": [[x, y], ...],
   "align": true, "keep_corners": true}
count is the number of points each side gets. closed treats both as loops (count points, first not repeated);
open paths keep both ends. With align the closed target is rotated and, if needed, reversed to the best start
point; with keep_corners the outline's own corners stay among the samples. Output is printed as JSON; --output
also writes it (--force replaces an existing file).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _mg_core as core  # noqa: E402
from _schema_check import require_valid  # noqa: E402


def resample(pts, n, closed=False, keep_corners=False):
    p = np.array([[float(x) for x in pt[:2]] for pt in pts], dtype=float)
    if closed and len(p) > 1 and np.allclose(p[0], p[-1]):
        p = p[:-1]
    if keep_corners and closed:
        return core.resample_keeping_corners(p, n, True).tolist()
    return core.resample_polyline(p, n, closed).tolist()


def solve(d):
    n = int(d["count"])
    closed = bool(d.get("closed"))
    keep = bool(d.get("keep_corners"))
    a = np.array(resample(d["source"], n, closed, keep))
    b = np.array(resample(d["target"], n, closed, keep))
    info = {"closed": closed, "count": n}
    if d.get("align"):
        if closed:
            shift, rev, rms = core.best_cyclic_shift(a, b)
            b = b[::-1] if rev else b
            b = np.roll(b, -shift, axis=0)
            info.update({"shift": int(shift), "reversed": bool(rev), "rms_after_centring": float(rms)})
        else:
            _, b2, ainfo = core.align_open(a, b, n)
            b = b2
            info.update({"reversed": ainfo["reversed"]})
    return {"count": n, "source": a.tolist(), "target": b.tolist(), "alignment": info}


def checked_input(spec):
    try:
        require_valid(spec, "vector-resample.schema.json")
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
    return spec


def self_test():
    r = solve({"count": 5, "source": [[0, 0], [1, 0]], "target": [[0, 0], [0, 1]]})
    sq = [[0, 0], [4, 0], [4, 4], [0, 4]]
    c = solve({"count": 8, "closed": True, "source": sq, "target": sq[::-1], "align": True})
    corner = solve({"count": 8, "closed": True, "keep_corners": True, "source": sq, "target": sq})
    checks = {
        "open endpoints kept": r["source"][0] == [0, 0] and r["source"][-1] == [1, 0] and len(r["source"]) == 5,
        "open spacing equal": abs(r["source"][1][0] - 0.25) < 1e-12,
        "closed does not repeat the first point": c["source"][0] != c["source"][-1] and len(c["source"]) == 8,
        "reversed target is aligned": c["alignment"]["reversed"] is True and np.allclose(c["source"], c["target"]),
        "corners kept": all(any(np.allclose(pt, q) for pt in corner["source"]) for q in sq),
    }
    try:
        require_valid({"count": 1, "source": [[0, 0]], "target": [[0, 0]]}, "vector-resample.schema.json")
        checks["schema rejects count 1"] = False
    except ValueError:
        checks["schema rejects count 1"] = True
    bad = [k for k, v in checks.items() if not v]
    print(json.dumps({"tool": "vector_path_resampler", "self_test": "ok" if not bad else "failed", "checks": len(checks), "failed": bad}))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="JSON file as described above")
    ap.add_argument("--output", help="also write the JSON result here")
    ap.add_argument("--force", action="store_true", help="replace --output if it exists")
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and print a summary")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if not a.input:
        ap.error("give an input JSON file or --self-test")
    try:
        spec = checked_input(json.loads(Path(a.input).read_text(encoding="utf-8-sig")))
        core.emit_json(solve(spec), a.output, a.force, sources=[a.input])
        return 0
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Check authored immersive/virtual-production review coverage.

The input follows assets/immersive-virtual-production-review.schema.json. This
helper verifies that required view roles and seam-test types have reviewed
records and reports unreviewed conditions. It never inspects the physical venue,
tracking system, calibration, or visual quality by itself.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

class VenueError(ValueError):
    pass


def load(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise VenueError(f"cannot read JSON {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise VenueError("input root must be an object")
    return value


def unique_nonempty(values: list[str], label: str) -> list[str]:
    if not all(isinstance(value, str) and value for value in values):
        raise VenueError(f"{label} values must be non-empty strings")
    return list(dict.fromkeys(values))


def analyse(review: dict[str, Any], required_roles: list[str], required_seams: list[str]) -> dict[str, Any]:
    views = review.get("representative_views")
    seams = review.get("seam_tests")
    tiers = review.get("performance_tiers")
    if not isinstance(views, list) or not isinstance(seams, list) or not isinstance(tiers, list):
        raise VenueError("representative_views, seam_tests and performance_tiers must be arrays")
    required_roles = unique_nonempty(required_roles, "required view role")
    required_seams = unique_nonempty(required_seams, "required seam type")
    view_rows: list[dict[str, Any]] = []
    seen_view_ids: set[str] = set()
    for index, row in enumerate(views):
        if not isinstance(row, dict):
            raise VenueError(f"representative_views[{index}] must be an object")
        ident, role = row.get("id"), row.get("role")
        if not isinstance(ident, str) or not ident or ident in seen_view_ids:
            raise VenueError(f"representative_views[{index}].id must be unique and non-empty")
        if not isinstance(role, str) or not role:
            raise VenueError(f"representative_views[{index}].role must be non-empty")
        seen_view_ids.add(ident)
        view_rows.append({"id": ident, "role": role, "reviewed": row.get("reviewed") is True,
                          "viewpoint": row.get("viewpoint"), "observation": row.get("observation")})

    seam_rows: list[dict[str, Any]] = []
    seen_seam_ids: set[str] = set()
    for index, row in enumerate(seams):
        if not isinstance(row, dict):
            raise VenueError(f"seam_tests[{index}] must be an object")
        ident, kind = row.get("id"), row.get("type")
        if not isinstance(ident, str) or not ident or ident in seen_seam_ids:
            raise VenueError(f"seam_tests[{index}].id must be unique and non-empty")
        if not isinstance(kind, str) or not kind:
            raise VenueError(f"seam_tests[{index}].type must be non-empty")
        seen_seam_ids.add(ident)
        seam_rows.append({"id": ident, "type": kind, "reviewed": row.get("reviewed") is True,
                          "condition": row.get("condition"), "observation": row.get("observation")})

    missing_roles = [role for role in required_roles if not any(row["role"] == role for row in view_rows)]
    unreviewed_roles = [role for role in required_roles if any(row["role"] == role for row in view_rows)
                        and not any(row["role"] == role and row["reviewed"] for row in view_rows)]
    missing_seams = [kind for kind in required_seams if not any(row["type"] == kind for row in seam_rows)]
    unreviewed_seams = [kind for kind in required_seams if any(row["type"] == kind for row in seam_rows)
                        and not any(row["type"] == kind and row["reviewed"] for row in seam_rows)]
    failures = []
    if missing_roles: failures.append({"code": "missing-view-role", "values": missing_roles})
    if unreviewed_roles: failures.append({"code": "unreviewed-view-role", "values": unreviewed_roles})
    if missing_seams: failures.append({"code": "missing-seam-type", "values": missing_seams})
    if unreviewed_seams: failures.append({"code": "unreviewed-seam-type", "values": unreviewed_seams})
    return {
        "status": "FAIL" if failures else "PASS",
        "operation": "review-coverage",
        "experience_id": review.get("experience_id"),
        "candidate_id": review.get("candidate_id"),
        "required_view_roles": required_roles,
        "required_seam_types": required_seams,
        "reviewed_view_roles": sorted({row["role"] for row in view_rows if row["reviewed"]}),
        "reviewed_seam_types": sorted({row["type"] for row in seam_rows if row["reviewed"]}),
        "unreviewed_views": [row["id"] for row in view_rows if not row["reviewed"]],
        "unreviewed_seams": [row["id"] for row in seam_rows if not row["reviewed"]],
        "performance_tier_count": len(tiers),
        "failures": failures,
        "interpretation": "coverage of authored review records only; physical/perceptual review quality remains external"
    }


def self_test() -> dict[str, Any]:
    review = {
        "experience_id": "stage-a", "candidate_id": "v1",
        "representative_views": [
            {"id": "h", "role": "hero", "reviewed": True, "viewpoint": "centre", "observation": "ok"},
            {"id": "e", "role": "edge", "reviewed": True, "viewpoint": "edge", "observation": "ok"}
        ],
        "seam_tests": [{"id": "p", "type": "parallax", "reviewed": True, "condition": "edge", "observation": "ok"}],
        "performance_tiers": [{"id": "fallback"}]
    }
    passing = analyse(review, ["hero", "edge"], ["parallax"])
    failing = analyse(review, ["hero", "recovery"], ["tracking"])
    checks = {
        "pass_fixture": passing["status"] == "PASS",
        "missing_role": any(item["code"] == "missing-view-role" for item in failing["failures"]),
        "missing_seam": any(item["code"] == "missing-seam-type" for item in failing["failures"]),
    }
    return {"status": "PASS" if all(checks.values()) else "FAIL", "operation": "self-test", "checks": checks}

def emit(payload: dict[str, Any], output: Path | None) -> None:
    text = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text, encoding="utf-8")
    print(text, end="")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="immersive review JSON")
    parser.add_argument("--require-view-role", action="append", default=[], help="role that must have a reviewed record")
    parser.add_argument("--require-seam-type", action="append", default=[], help="seam type that must have a reviewed record")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            payload = self_test()
        elif args.input is not None:
            payload = analyse(load(args.input), args.require_view_role, args.require_seam_type)
        else:
            parser.error("provide --input FILE or --self-test")
        emit(payload, args.output)
        return 1 if payload["status"] == "FAIL" else 0
    except VenueError as exc:
        emit({"status": "FAIL", "operation": "review-coverage", "error": str(exc)}, None)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
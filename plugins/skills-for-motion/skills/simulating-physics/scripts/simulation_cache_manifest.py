#!/usr/bin/env python3
"""Validate simulation-cache identity, dependency state, frame coverage and optional on-disk files/hashes."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from pathlib import Path

from _safe_output import emit_json_text
from _schema_check import require_valid


def finite(value, label):
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} must be finite")
    return number


def integer(value, label):
    number = finite(value, label)
    if not number.is_integer():
        raise ValueError(f"{label} must be an integer")
    return int(number)


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_files(raw, mode):
    if not isinstance(raw, list) or not raw:
        raise ValueError("files must be a non-empty array")
    rows = []
    for index, item in enumerate(raw):
        item = {"path": item} if isinstance(item, str) else item
        if not isinstance(item, dict):
            raise ValueError(f"files[{index}] must be a path or object")
        path = str(item.get("path", "")).strip()
        if not path:
            raise ValueError(f"files[{index}].path must be non-empty")
        frame = item.get("frame")
        frame = None if frame is None else integer(frame, f"files[{index}].frame")
        declared_hash = item.get("sha256")
        if declared_hash is not None:
            declared_hash = str(declared_hash).lower()
            if len(declared_hash) != 64 or any(c not in "0123456789abcdef" for c in declared_hash):
                raise ValueError(f"files[{index}].sha256 must be a SHA-256 hex digest")
        rows.append({"path": path, "frame": frame, "sha256": declared_hash})
    if mode == "per-frame" and any(row["frame"] is None for row in rows):
        raise ValueError("per-frame cache entries require frame")
    return rows


def dependency_changes(snapshot, current):
    if not isinstance(snapshot, dict) or not isinstance(current, dict):
        raise ValueError("dependency snapshots must be objects")
    keys = sorted(set(snapshot) | set(current))
    return [{"dependency": key, "cached": snapshot.get(key), "current": current.get(key)}
            for key in keys if snapshot.get(key) != current.get(key)]


def analyse(spec):
    required = ["cache_id", "source_scene", "solver", "solver_version", "fps", "frame_start", "frame_end", "files"]
    missing = [key for key in required if key not in spec or spec[key] in (None, "", [])]
    if missing:
        raise ValueError(f"missing required cache fields: {missing}")
    fps = finite(spec["fps"], "fps")
    start = integer(spec["frame_start"], "frame_start")
    end = integer(spec["frame_end"], "frame_end")
    substeps = integer(spec.get("substeps", 1), "substeps")
    if fps <= 0 or end < start or substeps < 1:
        raise ValueError("fps/substeps must be positive and end_frame >= start_frame")
    mode = str(spec.get("storage_mode", "per-frame"))
    if mode not in {"per-frame", "container"}:
        raise ValueError("storage_mode must be per-frame or container")
    files = parse_files(spec["files"], mode)
    errors, warnings = [], []
    missing_frames, duplicate_frames = [], []
    if mode == "per-frame":
        by_frame = {}
        for row in files:
            by_frame.setdefault(row["frame"], []).append(row)
        expected = set(range(start, end + 1))
        missing_frames = sorted(expected - set(by_frame))
        duplicate_frames = sorted(frame for frame, rows in by_frame.items() if len(rows) > 1)
        out_of_range = sorted(frame for frame in by_frame if frame < start or frame > end)
        if missing_frames: errors.append({"code": "missing-frames", "frames": missing_frames})
        if duplicate_frames: errors.append({"code": "duplicate-frames", "frames": duplicate_frames})
        if out_of_range: warnings.append({"code": "out-of-range-files", "frames": out_of_range})
    elif len(files) != 1:
        warnings.append({"code": "multiple-container-files", "count": len(files)})
    changes = []
    if "dependency_snapshot" in spec or "current_dependencies" in spec:
        changes = dependency_changes(spec.get("dependency_snapshot", {}), spec.get("current_dependencies", {}))
        if changes:
            errors.append({"code": "dependency-changed", "changes": changes})

    checks = []
    verify = bool(spec.get("verify_files", False))
    base_dir = Path(str(spec.get("base_dir", "."))).expanduser()
    for row in files:
        path = Path(row["path"]).expanduser()
        if not path.is_absolute():
            path = base_dir / path
        check = {"path": str(path), "frame": row["frame"]}
        if verify:
            check["exists"] = path.is_file()
            if not check["exists"]:
                errors.append({"code": "missing-file", "path": str(path)})
            else:
                check["bytes"] = path.stat().st_size
                if row["sha256"] is not None:
                    actual = sha256(path)
                    check["sha256"] = actual
                    check["hash_matches"] = actual == row["sha256"]
                    if not check["hash_matches"]:
                        errors.append({"code": "hash-mismatch", "path": str(path)})
        checks.append(check)
    size_outliers = []
    if verify:
        sized = [check for check in checks if check.get("exists")]
        empty = [check["path"] for check in sized if check["bytes"] == 0]
        if empty:
            errors.append({"code": "empty-file", "paths": empty})
        ratio_limit = finite(spec.get("size_outlier_ratio", 4.0), "size_outlier_ratio")
        if ratio_limit <= 1:
            raise ValueError("size_outlier_ratio must be greater than 1")
        nonzero = sorted(check["bytes"] for check in sized if check["bytes"] > 0)
        if mode == "per-frame" and len(nonzero) >= 3:
            middle = len(nonzero) // 2
            median = nonzero[middle] if len(nonzero) % 2 else 0.5 * (nonzero[middle - 1] + nonzero[middle])
            for check in sized:
                if check["bytes"] == 0:
                    continue
                ratio = check["bytes"] / median
                check["size_to_median"] = ratio
                if ratio >= ratio_limit or ratio <= 1.0 / ratio_limit:
                    size_outliers.append({"frame": check["frame"], "path": check["path"],
                                          "bytes": check["bytes"], "size_to_median": ratio})
            if size_outliers:
                warnings.append({"code": "size-outlier", "median_bytes": median, "ratio_limit": ratio_limit,
                                 "frames": size_outliers,
                                 "message": "decode and inspect these frames; size alone cannot show whether state is missing, blank or legitimately different"})
    if not verify:
        warnings.append({"code": "files-not-opened", "message": "file paths and hashes were not verified on disk"})
    restart = spec.get("restart_checkpoint")
    if restart is not None:
        if not isinstance(restart, dict):
            raise ValueError("restart_checkpoint must be an object")
        frame = integer(restart.get("frame"), "restart_checkpoint.frame")
        state_fields = restart.get("state_fields")
        if frame < start or frame > end or not isinstance(state_fields, list) or not state_fields:
            raise ValueError("restart checkpoint frame/state_fields are invalid")
        if any(not str(field).strip() for field in state_fields):
            raise ValueError("restart state fields must be non-empty")
    return {"cache_id": str(spec["cache_id"]), "frame_range": [start, end], "fps": fps,
            "storage_mode": mode, "file_checks": checks, "missing_frames": missing_frames,
            "duplicate_frames": duplicate_frames, "dependency_changes": changes,
            "size_outliers": size_outliers,
            "restart_checkpoint": restart, "errors": errors, "warnings": warnings,
            "status": "FAIL" if errors else ("WARN" if warnings else "PASS"),
            "interpretation_boundary": "This validates declared cache files, frame identity and dependency state. It does not prove that decoded solver state is physically correct or sufficient to restart unless the receiving solver actually loads and continues from that checkpoint.",
            }


def self_test():
    source = Path(__file__).resolve()
    digest = sha256(source)
    result = analyse({"cache_id": "probe", "source_scene": "scene", "solver": "probe",
                      "solver_version": "1", "fps": 24, "frame_start": 1, "frame_end": 2,
                      "storage_mode": "container", "base_dir": str(source.parent),
                      "files": [{"path": source.name, "sha256": digest}], "verify_files": True,
                      "dependency_snapshot": {"geometry": "a"}, "current_dependencies": {"geometry": "a"}})
    assert result["status"] == "PASS" and result["file_checks"][0]["hash_matches"]
    stale = dict(result)
    changed = analyse({"cache_id": "probe", "source_scene": "scene", "solver": "probe",
                       "solver_version": "1", "fps": 24, "frame_start": 1, "frame_end": 1,
                       "storage_mode": "container", "files": [source.name],
                       "dependency_snapshot": {"geometry": "a"}, "current_dependencies": {"geometry": "b"}})
    assert changed["status"] == "FAIL"
    # A truncated frame in an otherwise uniform per-frame cache is flagged for inspection.
    import tempfile
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        entries = []
        for frame, size in ((1, 4000), (2, 4100), (3, 120), (4, 3900), (5, 4050)):
            (root / f"sim.{frame:04d}.bin").write_bytes(b"x" * size)
            entries.append({"path": f"sim.{frame:04d}.bin", "frame": frame})
        sized = analyse({"cache_id": "seq", "source_scene": "scene", "solver": "probe",
                         "solver_version": "1", "fps": 24, "frame_start": 1, "frame_end": 5,
                         "base_dir": folder, "files": entries, "verify_files": True})
    assert sized["status"] == "WARN" and [row["frame"] for row in sized["size_outliers"]] == [3]
    return {"status": "PASS", "hash_verified": True, "size_outlier_frames": [3]}


def checked_input(spec):
    try:
        require_valid(spec, "cache-manifest.schema.json")
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        raise SystemExit(2)
    return spec


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON cache-manifest specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else analyse(checked_input(json.loads(Path(args.input).read_text(encoding="utf-8")))) if args.input else parser.error("input required unless --self-test")
    emit_json_text(json.dumps(result, indent=2, sort_keys=True) + "\n", args.output, args.input, args.force)
    return 1 if result.get("status") == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())

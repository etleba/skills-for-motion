#!/usr/bin/env python3
"""Internal helpers for the Animating Data scripts: atomic, overwrite-protected writes,
JSON loading and emission, number checks and PASS/WARN/FAIL findings.

Import only; this module has no command line.
"""
from __future__ import annotations

import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

SEVERITY = {"PASS": 0, "WARN": 1, "FAIL": 2}


def _target(path, force, sources=()):
    target = Path(path).expanduser().resolve()
    for source in sources:
        if source is not None and target == Path(source).expanduser().resolve():
            raise ValueError(f"output {target} would overwrite an input file")
    if target.exists() and not force:
        raise FileExistsError(f"output exists: {target}; pass --force to replace it")
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _replace(temp, target, attempts=6, delay=0.05):
    """os.replace, retried briefly on Windows, where a virus scanner or indexer can hold a file just written."""
    for attempt in range(attempts):
        try:
            os.replace(temp, target)
            return
        except PermissionError:
            if os.name != "nt" or attempt == attempts - 1:
                raise
            time.sleep(delay * (attempt + 1))


def write_bytes(path, data, force=False, sources=()):
    """Write to a temporary sibling, then rename into place, so a failed write leaves no half file."""
    target = _target(path, force, sources)
    handle, temp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
        _replace(temp_name, target)
    except Exception:
        Path(temp_name).unlink(missing_ok=True)
        raise
    return str(target)


def write_text(path, text, force=False, sources=()):
    return write_bytes(path, text.encode("utf-8"), force, sources)


def save_png(image, path, force=False, sources=()):
    """Save a Pillow image as PNG atomically."""
    target = _target(path, force, sources)
    handle, temp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    os.close(handle)
    try:
        image.save(temp_name, format="PNG")
        _replace(temp_name, target)
    except Exception:
        Path(temp_name).unlink(missing_ok=True)
        raise
    return str(target)


def prepare_dir(path, force=False, pattern="*.png"):
    """Create an output folder; refuse to mix new frames with old ones unless --force clears them."""
    folder = Path(path).expanduser().resolve()
    if folder.exists():
        old = sorted(folder.glob(pattern))
        if old and not force:
            raise FileExistsError(f"{folder} already holds {len(old)} {pattern} files; pass --force to replace them")
        for item in old:
            item.unlink()
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def emit_json(obj, output=None, force=False, sources=()):
    """Print the JSON report, and also write it to OUTPUT when one is given."""
    text = json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    if output:
        write_text(output, text, force, sources)
    sys.stdout.write(text)
    return text


def load_json(path):
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except FileNotFoundError as exc:
        raise ValueError(f"input does not exist: {path}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path}: invalid JSON at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{path}: the JSON root must be an object")
    return data


def finite(value, name, minimum=None, maximum=None, allow_none=False):
    """Return VALUE as float, rejecting booleans, strings, NaN and infinities."""
    if value is None and allow_none:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number, got {value!r}")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be >= {minimum}, got {value}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be <= {maximum}, got {value}")
    return value


def finding(status, code, message, **details):
    item = {"status": status, "code": code, "message": message}
    if details:
        item["details"] = details
    return item


def overall(findings):
    return max((f["status"] for f in findings), key=lambda s: SEVERITY[s], default="PASS")


def counts(findings):
    out = {"PASS": 0, "WARN": 0, "FAIL": 0}
    for item in findings:
        out[item["status"]] += 1
    return out


def run_cli(main):
    """Run a script's main(); print input and file errors as JSON with exit 2 instead of a traceback."""
    try:
        raise SystemExit(main())
    except (ValueError, FileExistsError, FileNotFoundError, KeyError, TypeError) as exc:
        sys.stdout.write(json.dumps({"status": "ERROR", "error": f"{type(exc).__name__}: {exc}"}, indent=2) + "\n")
        raise SystemExit(2)

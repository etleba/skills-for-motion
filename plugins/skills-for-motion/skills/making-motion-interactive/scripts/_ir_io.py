#!/usr/bin/env python3
"""Internal helpers for Making Motion Interactive scripts.

Import only; this module has no command line. It provides findings, number checks, atomic
overwrite-protected writes, JSON emission to stdout and an optional file, and the shared
command-line harness (input path, --output, --force, --pretty, --self-test).
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
import time
from pathlib import Path

SEV = {"PASS": 0, "WARN": 1, "FAIL": 2}


def finding(status, code, message, **details):
    item = {"status": status, "code": code, "message": message}
    if details:
        item["details"] = details
    return item


def worst(findings):
    return max((f.get("status", "PASS") for f in findings), key=lambda s: SEV.get(s, 0), default="PASS")


def num(value, name="value", minimum=None, maximum=None, exclusive_min=None):
    """Return value as a finite float; reject booleans, strings and non-finite numbers."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    value = float(value)
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if minimum is not None and value < minimum:
        raise ValueError(f"{name} must be >= {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be <= {maximum}")
    if exclusive_min is not None and value <= exclusive_min:
        raise ValueError(f"{name} must be > {exclusive_min}")
    return value


def nums(values, name="values", minimum_count=1):
    if not isinstance(values, (list, tuple)) or len(values) < minimum_count:
        raise ValueError(f"{name} must be an array of at least {minimum_count} numbers")
    return [num(v, f"{name}[{i}]") for i, v in enumerate(values)]


def percentile(values, p):
    """Linear-interpolated percentile (the numpy default), p in 0..1."""
    if not values:
        return None
    ys = sorted(values)
    q = (len(ys) - 1) * p
    lo, hi = int(math.floor(q)), int(math.ceil(q))
    return ys[lo] if lo == hi else ys[lo] * (hi - q) + ys[hi] * (q - lo)


def load_json(path):
    text = Path(path).read_text(encoding="utf-8-sig")
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("input JSON root must be an object")
    return data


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


def emit(obj, output=None, force=False, sources=(), pretty=True):
    """Print the JSON report to stdout, and also write it to --output when given."""
    text = json.dumps(obj, indent=2 if pretty else None, sort_keys=False, ensure_ascii=False) + "\n"
    if output:
        write_text(output, text, force, sources)
    sys.stdout.write(text)
    return text


def base_parser(tool, purpose, epilog=""):
    ap = argparse.ArgumentParser(prog=tool, description=purpose, epilog=epilog or None,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", nargs="?", help="JSON input path (positional form)")
    ap.add_argument("--input", dest="input_flag", help="JSON input path (flag form; same as the positional input)")
    ap.add_argument("--output", help="write the JSON report here as well as printing it")
    ap.add_argument("--force", action="store_true", help="allow --output to replace an existing file")
    ap.add_argument("--self-test", action="store_true", help="run the built-in fixtures and exit")
    return ap


def run_self_test(tool, checks):
    """checks: list of (name, ok, detail). Print a PASS/FAIL report; return the exit code."""
    items = [{"name": n, "pass": bool(ok), "detail": d} for n, ok, d in checks]
    ok = all(i["pass"] for i in items)
    sys.stdout.write(json.dumps({"tool": tool, "self_test": "PASS" if ok else "FAIL", "checks": items},
                                indent=2, ensure_ascii=False) + "\n")
    return 0 if ok else 1


def input_path(ns):
    return getattr(ns, "input_flag", None) or getattr(ns, "input", None)


def main_wrapper(tool, fn):
    """Run fn() -> exit code; convert exceptions into a JSON error report with exit code 2."""
    try:
        return fn()
    except SystemExit:
        raise
    except Exception as exc:  # noqa: BLE001 - report every failure as data
        sys.stdout.write(json.dumps({"tool": tool, "status": "FAIL", "error": str(exc),
                                     "error_type": type(exc).__name__}, indent=2) + "\n")
        return 2

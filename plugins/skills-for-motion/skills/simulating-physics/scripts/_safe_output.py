#!/usr/bin/env python3
"""Internal atomic JSON-output guard for Simulating Physics scripts."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path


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


def emit_json_text(text, output=None, source=None, force=False):
    json.loads(text)
    if output is None:
        sys.stdout.write(text)
        return None
    target = Path(output).expanduser().resolve()
    if source is not None and target == Path(source).expanduser().resolve():
        raise ValueError("output must not overwrite the input file")
    if target.exists() and not force:
        raise FileExistsError(f"output exists: {target}; pass --force to replace it")
    target.parent.mkdir(parents=True, exist_ok=True)
    handle, temp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=target.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
        json.loads(Path(temp_name).read_text(encoding="utf-8"))
        _replace(temp_name, target)
    except Exception:
        Path(temp_name).unlink(missing_ok=True)
        raise
    return str(target)

#!/usr/bin/env python3
"""Bind a generation run to actual input/output files and minimal regeneration settings."""
from __future__ import annotations

import argparse
import hashlib
import json
import tempfile
from pathlib import Path
from _schema_check import require_valid


def file_record(path_text: str, label: str) -> dict:
    if not isinstance(path_text, str) or not path_text.strip():
        raise ValueError(f"{label} path must be a non-empty string")
    path = Path(path_text)
    if not path.is_file():
        raise ValueError(f"{label} file not found: {path}")
    data = path.read_bytes()
    return {"path": str(path.resolve()), "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest()}


def analyse(spec: dict) -> dict:
    if not isinstance(spec, dict):
        raise ValueError("input root must be an object")
    require_valid(spec, "generation-run.schema.json")
    run_id = spec.get("run_id")
    backend = spec.get("backend")
    model = spec.get("model")
    if not isinstance(run_id, str) or not run_id or not isinstance(backend, str) or not backend or not isinstance(model, str) or not model:
        raise ValueError("run_id, backend and model must be non-empty strings")
    settings = spec.get("settings", {})
    if not isinstance(settings, dict):
        raise ValueError("settings must be an object")
    inputs = spec.get("inputs", [])
    outputs = spec.get("outputs", [])
    if not isinstance(inputs, list) or not isinstance(outputs, list) or not outputs:
        raise ValueError("inputs/outputs must be arrays and outputs must be non-empty")
    input_rows = [file_record(item, f"inputs[{i}]") for i, item in enumerate(inputs)]
    output_rows = [file_record(item, f"outputs[{i}]") for i, item in enumerate(outputs)]
    return {"status": "PASS", "operation": "generation-run-manifest", "run_id": run_id,
            "backend": backend, "model": model, "settings": settings,
            "inputs": input_rows, "outputs": output_rows,
            "seed": spec.get("seed"), "timebase": spec.get("timebase"),
            "interpretation": "Hashes identify actual files and settings for reproduction/cache use; they do not prove visual correctness or factual truth."}


def self_test() -> dict:
    with tempfile.TemporaryDirectory(prefix="generation-run-") as tmp:
        root = Path(tmp)
        inp, out = root / "input.bin", root / "output.bin"
        inp.write_bytes(b"input")
        out.write_bytes(b"output")
        result = analyse({"run_id": "r1", "backend": "fixture", "model": "fixture-v1",
                          "settings": {"steps": 4}, "inputs": [str(inp)], "outputs": [str(out)]})
    checks = {"hash_input": result["inputs"][0]["sha256"] == hashlib.sha256(b"input").hexdigest(),
              "hash_output": result["outputs"][0]["sha256"] == hashlib.sha256(b"output").hexdigest()}
    return {"status": "PASS" if all(checks.values()) else "FAIL", "operation": "self-test", "checks": checks}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        result = self_test() if args.self_test else analyse(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else None
        if result is None:
            parser.error("input JSON is required unless --self-test is used")
        text = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            output = Path(args.output)
            if output.exists() and not args.force:
                raise ValueError(f"output exists; use --force to replace: {output}")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(text, encoding="utf-8")
        print(text, end="")
        return 0 if result.get("status") == "PASS" else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "FAIL", "operation": "generation-run-manifest", "error": str(exc)},
                         indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

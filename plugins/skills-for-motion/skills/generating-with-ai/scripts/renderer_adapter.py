"""Run an authorised renderer or model command in a secret-scrubbed, time-bounded process, then check the frames and manifest it wrote."""
from __future__ import annotations

import json
import os
import signal
import subprocess
import time
from pathlib import Path
from typing import Any, Sequence

def bounded_text(value, limit=12000):
    value=str(value)
    if len(value)<=limit:
        return value, False
    return value[:limit//2]+"\n...<truncated>...\n"+value[-limit//2:], True

SECRET_MARKERS = (
    "TOKEN", "SECRET", "PASSWORD", "PASSWD", "API_KEY", "PRIVATE_KEY", "CREDENTIAL",
    "AWS_", "AZURE_", "GCP_", "GOOGLE_APPLICATION_CREDENTIALS", "GITHUB_TOKEN",
)
ENV_ALLOWLIST = {
    "PATH", "HOME", "USER", "USERNAME", "SHELL", "SYSTEMROOT", "WINDIR",
    "TEMP", "TMP", "TMPDIR", "LANG", "LC_ALL", "PYTHONPATH", "VIRTUAL_ENV",
    "FONTCONFIG_PATH", "FONTCONFIG_FILE",
}


def clean_environment(extra: dict[str, str] | None = None) -> dict[str, str]:
    env: dict[str, str] = {}
    for key, value in os.environ.items():
        upper = key.upper()
        if upper in ENV_ALLOWLIST and not any(marker in upper for marker in SECRET_MARKERS):
            env[key] = value
    if extra:
        for raw_key, raw_value in extra.items():
            key = str(raw_key)
            upper = key.upper()
            if any(marker in upper for marker in SECRET_MARKERS):
                raise ValueError(f"refusing secret-like renderer environment key: {key}")
            env[key] = str(raw_value)
    return env


def _kill_tree(process: subprocess.Popen[str], grace_seconds: float) -> None:
    if process.poll() is not None:
        return
    if os.name == "posix":
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            return
        deadline = time.monotonic() + grace_seconds
        while time.monotonic() < deadline and process.poll() is None:
            time.sleep(0.05)
        if process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
    else:
        process.terminate()
        try:
            process.wait(timeout=grace_seconds)
        except subprocess.TimeoutExpired:
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                    capture_output=True,
                    check=False,
                    timeout=max(1.0, grace_seconds),
                )
            except subprocess.TimeoutExpired:
                pass


def _inventory(root: Path, max_files: int, max_bytes: int) -> tuple[list[str], int, list[str]]:
    files: list[str] = []
    total = 0
    errors: list[str] = []
    if not root.exists():
        return files, total, errors
    root_resolved = root.resolve()
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            errors.append(f"Symlink output is forbidden: {path.relative_to(root)}")
            continue
        if not path.is_file():
            continue
        try:
            path.resolve().relative_to(root_resolved)
        except ValueError:
            errors.append(f"Output escapes root: {path}")
            continue
        files.append(path.relative_to(root).as_posix())
        total += path.stat().st_size
        if len(files) > max_files:
            errors.append(f"Output file count exceeds {max_files}")
            break
        if total > max_bytes:
            errors.append(f"Output bytes exceed {max_bytes}")
            break
    return files, total, errors


def validate_frame_manifest(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("contract") != "motion.frame-manifest/v1":
        raise ValueError("Unsupported frame manifest contract")
    frames = data.get("frames")
    if not isinstance(frames, list) or not frames:
        raise ValueError("frame manifest requires a non-empty frames array")
    seen = set()
    previous = None
    errors = []
    for index, frame in enumerate(frames):
        if not isinstance(frame, dict):
            raise ValueError(f"frames[{index}] must be an object")
        number = frame.get("frame")
        rel = frame.get("path")
        if isinstance(number, bool) or not isinstance(number, int) or not isinstance(rel, str) or not rel:
            raise ValueError(f"frames[{index}] requires integer frame and non-empty path")
        if number in seen:
            errors.append(f"duplicate frame number: {number}")
        if previous is not None and number <= previous:
            errors.append(f"frame numbers are not strictly increasing at {number}")
        seen.add(number)
        previous = number
        target = (path.parent / rel).resolve()
        try:
            target.relative_to(path.parent.resolve())
        except ValueError:
            errors.append(f"frame path escapes manifest directory: {rel}")
        if not target.is_file():
            errors.append(f"frame file missing: {rel}")
    return {"status": "PASS" if not errors else "FAIL", "errors": errors,
            "frame_count": len(frames)}


def run_renderer(
    argv: Sequence[str], *, output_dir: Path, timeout: int, cwd: Path | None = None,
    request: Path | None = None, result: Path | None = None, grace_seconds: float = 2.0,
    max_files: int = 5000, max_output_bytes: int = 512 * 1024 * 1024,
    extra_environment: dict[str, str] | None = None,
) -> dict[str, Any]:
    if not argv:
        raise ValueError("Renderer command is empty")
    if timeout <= 0 or grace_seconds < 0 or max_files < 1 or max_output_bytes < 1:
        raise ValueError("timeout/max_files/max_output_bytes must be positive and grace_seconds non-negative")
    output_dir = output_dir.expanduser().resolve()
    if output_dir.exists() and any(output_dir.iterdir()):
        raise ValueError("output_dir must be empty to avoid overwriting unrelated files")
    output_dir.mkdir(parents=True, exist_ok=True)
    cwd = (cwd or Path.cwd()).expanduser().resolve()
    request_path = request.expanduser().resolve() if request else None
    result_path = result.expanduser().resolve() if result else None
    if result_path is not None:
        try:
            result_path.relative_to(output_dir)
        except ValueError as exc:
            raise ValueError("result path must be inside output_dir") from exc
    request_data: dict[str, Any] | None = None
    if request_path:
        request_data = json.loads(request_path.read_text(encoding="utf-8"))
        if request_data.get("contract") != "motion.renderer-request/v1":
            raise ValueError("Unsupported renderer request contract")
    renderer_environment = {
        "MOTION_OUTPUT_DIR": str(output_dir),
        "MOTION_REQUEST": str(request_path) if request_path else "",
    }
    if extra_environment:
        renderer_environment.update(extra_environment)
    env = clean_environment(renderer_environment)
    creationflags = 0
    kwargs: dict[str, Any] = {}
    if os.name == "posix":
        kwargs["start_new_session"] = True
    elif hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP"):
        creationflags = subprocess.CREATE_NEW_PROCESS_GROUP
    started = time.monotonic()
    process = subprocess.Popen(
        list(argv),
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        shell=False,
        creationflags=creationflags,
        **kwargs,
    )
    timed_out = False
    try:
        stdout, stderr = process.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        _kill_tree(process, grace_seconds)
        stdout, stderr = process.communicate()
    elapsed = time.monotonic() - started
    stdout, stdout_truncated = bounded_text(stdout)
    stderr, stderr_truncated = bounded_text(stderr)
    files, bytes_total, inventory_errors = _inventory(output_dir, max_files, max_output_bytes)
    errors = list(inventory_errors)
    result_data = None
    frame_validation = None
    if timed_out:
        errors.append(f"Renderer timed out after {timeout} seconds")
    if process.returncode != 0:
        errors.append(f"Renderer exited with code {process.returncode}")
    if result_path:
        if not result_path.exists():
            errors.append(f"Renderer result is missing: {result_path}")
        else:
            try:
                result_data = json.loads(result_path.read_text(encoding="utf-8"))
                if result_data.get("contract") != "motion.renderer-result/v1":
                    errors.append("Unsupported renderer result contract")
                if request_data and result_data.get("request_id") != request_data.get("request_id"):
                    errors.append("Renderer result request_id does not match request")
                manifest_raw = result_data.get("frames_manifest")
                if isinstance(manifest_raw, str):
                    manifest = (result_path.parent / manifest_raw).resolve()
                    try:
                        manifest.relative_to(output_dir)
                    except ValueError:
                        errors.append("Frame manifest escapes output_dir")
                    else:
                        frame_validation = validate_frame_manifest(manifest)
                        if frame_validation["status"] != "PASS":
                            errors.extend(f"Frame manifest: {error}" for error in frame_validation["errors"])
            except Exception as exc:
                errors.append(f"Invalid renderer result: {type(exc).__name__}: {exc}")
    return {
        "status": "PASS" if not errors else "FAIL",
        "operation": "renderer-adapter",
        "argv": list(argv),
        "cwd": str(cwd),
        "output_dir": str(output_dir),
        "returncode": process.returncode,
        "timed_out": timed_out,
        "duration_seconds": elapsed,
        "stdout": stdout,
        "stderr": stderr,
        "stdout_truncated": stdout_truncated,
        "stderr_truncated": stderr_truncated,
        "output_files": files[:500],
        "output_count": len(files),
        "output_bytes": bytes_total,
        "result": result_data,
        "frame_validation": frame_validation,
        "errors": errors,
        "containment": "process-wrapper",
    }



def self_test() -> dict[str, Any]:
    import sys
    import tempfile
    with tempfile.TemporaryDirectory(prefix="renderer-adapter-") as td:
        root = Path(td)
        out = root / "out"
        request = root / "request.json"
        result = out / "result.json"
        request.write_text(json.dumps({"contract": "motion.renderer-request/v1", "request_id": "r1"}), encoding="utf-8")
        code = (
            "from pathlib import Path; import json,os; "
            "p=Path(os.environ['MOTION_OUTPUT_DIR']); p.mkdir(parents=True,exist_ok=True); "
            "(p/'frame.txt').write_text('frame'); "
            "(p/'frames.json').write_text(json.dumps({'contract':'motion.frame-manifest/v1','frames':[{'frame':0,'path':'frame.txt'}]})); "
            "(p/'result.json').write_text(json.dumps({'contract':'motion.renderer-result/v1','request_id':'r1','frames_manifest':'frames.json'}))"
        )
        run = run_renderer([sys.executable, "-c", code], output_dir=out, timeout=5,
                           request=request, result=result, max_files=10, max_output_bytes=10000)
        checks = {"status": run["status"] == "PASS", "frame_manifest": run["frame_validation"]["status"] == "PASS",
                  "output_inspected": "frame.txt" in run["output_files"]}
    return {"status": "PASS" if all(checks.values()) else "FAIL", "operation": "self-test", "checks": checks}


def _cli() -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Run an authorised renderer/model command in a secret-scrubbed bounded process contract.")
    ap.add_argument("--output-dir", type=Path)
    ap.add_argument("--timeout", type=int, default=120)
    ap.add_argument("--request", type=Path)
    ap.add_argument("--result", type=Path)
    ap.add_argument("--cwd", type=Path)
    ap.add_argument("--max-files", type=int, default=5000)
    ap.add_argument("--max-output-bytes", type=int, default=512 * 1024 * 1024)
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("command", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    try:
        if a.self_test:
            payload = self_test()
        else:
            if not a.output_dir:
                ap.error("--output-dir required unless --self-test")
            cmd = a.command[1:] if a.command and a.command[0] == "--" else a.command
            if not cmd:
                ap.error("renderer command required after --")
            payload = run_renderer(cmd, output_dir=a.output_dir, timeout=a.timeout, cwd=a.cwd,
                                   request=a.request, result=a.result, max_files=a.max_files,
                                   max_output_bytes=a.max_output_bytes)
        print(json.dumps(payload, indent=2, sort_keys=True))
        return 0 if payload.get("status") == "PASS" else 1
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "FAIL", "operation": "renderer-adapter", "error": str(exc)}, indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(_cli())

#!/usr/bin/env python3
"""Run every bundled script's self-test and summarise the result.

Standard library only; works on Linux, macOS and Windows.

    python tools/run_self_tests.py                         # whole suite
    python tools/run_self_tests.py --skill animating-text  # one skill (repeatable)
    python tools/run_self_tests.py --workers 4 --timeout 120 --json results.json
    python tools/run_self_tests.py --skip-known            # mark known environment-dependent scripts as skipped
    python tools/run_self_tests.py --python /path/to/other/python

Entry points are the non-underscore files matching
<root>/plugins/<plugin>/skills/<skill>/scripts/*.py (or <root>/skills/<skill>/scripts/*.py).
Files starting with "_" are shared helper modules and are not run.  Each entry point is run
from a fresh temporary directory, so a self-test that writes into its working directory
cannot dirty the repository.  The self-test spelling is taken from the source (`--self-test`
flag, or a `self-test` sub-command); if the first spelling is rejected the other is tried.

Statuses
  pass              exit status 0
  fail              non-zero exit, or an assertion/crash inside the script
  timeout           exceeded --timeout
  error-on-import   a third-party import failed with a traceback (dependency not installed)
  no-self-test      neither spelling is accepted
  needs-optional-dep / needs-binary
                    the script reported "NOT RUN" or a missing module in its own words
  skipped           a script listed in KNOWN_ENV_DEPENDENT whose requirement is absent,
                    and --skip-known was given; the reason is recorded

fail, timeout, error-on-import and no-self-test always make the run exit 1.
needs-optional-dep, needs-binary and skipped make it exit 1 only with --strict.
A script that fails or times out is rerun once, alone, after the parallel phase (--retries); if it
then passes it is counted as pass and listed as FLAKY, and the first failure is kept in the JSON.
A passing script that prints "NOT RUN" for some of its checks stays "pass" but is counted
in "partial" and listed, so a half-run self-test is never reported as a clean one.
Exit status 2 means no entry points were found.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FAILURES = ("fail", "timeout", "error-on-import", "no-self-test")
SOFT = ("needs-optional-dep", "needs-binary", "skipped")

# Scripts whose self-test depends on something pip cannot install.  With --skip-known the
# runner probes (in the interpreter under test) and, if the requirement is absent, records
# status "skipped" with the reason instead of running and either failing or half-passing.
# Key: "<skill>/<script>.py".  Probe kinds: "browser" (the script's own find_browser()),
# "module:<name>" (importable in the interpreter under test).
KNOWN_ENV_DEPENDENT = {
    "making-motion-interactive/browser_frame_capture.py": {
        "probe": "browser",
        "reason": "live capture needs a Chrome, Edge or Chromium executable (set BROWSER_EXE or put one on PATH)",
    },
}


def find_root(start: Path) -> Path:
    for p in (start, *start.parents):
        if any(p.glob("skills/*/scripts")) or any(p.glob("plugins/*/skills/*/scripts")):
            return p
    return Path.cwd()


def discover(root: Path, skills: list[str] | None) -> list[Path]:
    found = set(root.glob("plugins/*/skills/*/scripts/*.py")) | set(root.glob("skills/*/scripts/*.py"))
    found = {p for p in found if not p.name.startswith("_")}
    if skills:
        found = {p for p in found if p.parent.parent.name in skills}
    return sorted(found)


def self_test_forms(script: Path) -> list[list[str]]:
    text = script.read_text(encoding="utf-8", errors="replace")
    sub = re.search(r"""add_parser\(\s*["']self-test["']""", text) and not re.search(r"""["']--self-test["']""", text)
    return [["self-test"], ["--self-test"]] if sub else [["--self-test"], ["self-test"]]


def classify(rc: int | None, out: str, err: str, timed_out: bool) -> tuple[str, str]:
    if timed_out:
        return "timeout", "exceeded the time limit"
    if rc == 0:
        return "pass", ""
    if re.search(r"unrecognized arguments|invalid choice|unknown (option|argument)|invalid command", err) and "self" in err:
        return "no-self-test", "script rejected the self-test argument"
    mod = re.search(r"No module named ['\"]([\w.]+)['\"]", err + out)
    if mod:  # a traceback is a crash; a message inside the script's own report is a reported gap
        return ("error-on-import" if "Traceback" in err else "needs-optional-dep"), f"missing module {mod.group(1)}"
    if "SyntaxError" in err:
        return "error-on-import", "syntax error"
    if "NOT RUN" in out + err:  # the scripts' own convention for a missing prerequisite
        m = re.search(r'"reason": "([^"]+)"', out) or re.search(r"([^\n]*NOT RUN[^\n]*)", out + err)
        reason = (m.group(1) if m else "NOT RUN").strip()[:200]
        kind = "needs-binary" if re.search(r"(?i)ffmpeg|ffprobe|\bgit\b|chrom|browser", reason) else "needs-optional-dep"
        return kind, reason
    try:  # the shared harness reports failed checks as JSON on stdout
        bad = [c for c in json.loads(out).get("checks", []) if isinstance(c, dict) and c.get("pass") is False]
        if bad:
            return "fail", ("failed check: " + "; ".join(f"{c.get('name')} [{c.get('detail')}]" for c in bad))[:200]
    except (ValueError, AttributeError):
        pass
    last = next((ln for ln in reversed(err.strip().splitlines()) if ln.strip()), "")
    return "fail", (last or f"exit status {rc}")[:200]


def probe_missing(script: Path, python: str, env: dict) -> str | None:
    """Return the reason a known environment-dependent script cannot run here, else None."""
    entry = KNOWN_ENV_DEPENDENT.get(f"{script.parent.parent.name}/{script.name}")
    if not entry:
        return None
    kind = entry["probe"]
    if kind == "browser":
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import importlib; "
                "m = importlib.import_module(sys.argv[2]); sys.exit(0 if m.find_browser() else 3)")
        cmd = [python, "-c", code, str(script.parent), script.stem]
    elif kind.startswith("module:"):
        cmd = [python, "-c", f"import importlib.util, sys; sys.exit(0 if importlib.util.find_spec({kind[7:]!r}) else 3)"]
    else:
        return None
    try:
        p = subprocess.run(cmd, env=env, capture_output=True, timeout=60)
    except (subprocess.TimeoutExpired, OSError):
        return None  # cannot tell: run the test and let it speak
    return entry["reason"] if p.returncode == 3 else None


def run_one(script: Path, root: Path, python: str, timeout: float, skip_known: bool) -> dict:
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    rel = script.relative_to(root).as_posix()
    base = {"script": rel, "skill": script.parent.parent.name}
    if skip_known:
        why = probe_missing(script, python, env)
        if why:
            return {**base, "args": [], "status": "skipped", "exit_code": None, "seconds": 0.0, "not_run": 0, "reason": why}
    start = time.monotonic()
    for form in self_test_forms(script):
        rc, out, err, timed_out = None, "", "", False
        with tempfile.TemporaryDirectory(prefix="selftest-", ignore_cleanup_errors=True) as tmp:
            try:
                p = subprocess.run([python, str(script), *form], cwd=tmp, env=env, capture_output=True, text=True,
                                   encoding="utf-8", errors="replace", timeout=timeout)
                rc, out, err = p.returncode, p.stdout, p.stderr
            except subprocess.TimeoutExpired as exc:
                timed_out = True
                e = exc.stderr
                err = e.decode("utf-8", "replace") if isinstance(e, bytes) else (e or "")
        status, reason = classify(rc, out, err, timed_out)
        if status != "no-self-test":
            break
    result = {**base, "args": form, "status": status, "exit_code": rc,
              "seconds": round(time.monotonic() - start, 2), "not_run": len(re.findall(r"NOT RUN", out + err))}
    if status != "pass":
        result["reason"] = reason
        result["stderr_tail"] = err.strip().splitlines()[-20:]
    if status == "pass" and result["not_run"]:
        result["partial_reason"] = (re.search(r"([^\n]*NOT RUN[^\n]*)", out + err).group(1).strip()[:200])
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    ap.add_argument("--root", type=Path, help="repository root (default: found above this file, else cwd)")
    ap.add_argument("--skill", action="append", help="only run scripts of this skill directory name (repeatable)")
    ap.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 2), help="parallel scripts (default min(4, CPUs))")
    ap.add_argument("--timeout", type=float, default=120, help="seconds per script (default 120)")
    ap.add_argument("--python", default=sys.executable, help="interpreter to test with (default: this one)")
    ap.add_argument("--json", type=Path, metavar="FILE", help="write full results as JSON")
    ap.add_argument("--retries", type=int, default=1,
                    help="rerun a failed or timed-out script this many times, one at a time after the parallel phase, "
                         "to separate load-sensitive scripts (such as live browser capture) from real failures; "
                         "a script that passes on retry is counted as pass and listed as FLAKY (default 1; 0 disables)")
    ap.add_argument("--skip-known", action="store_true",
                    help="mark scripts in KNOWN_ENV_DEPENDENT as skipped, with the reason, when their requirement is absent")
    ap.add_argument("--strict", action="store_true", help="also fail on needs-optional-dep, needs-binary and skipped")
    ap.add_argument("--list", action="store_true", help="list the entry points and exit")
    ap.add_argument("--quiet", action="store_true", help="print only the summary")
    args = ap.parse_args(argv)

    for stream in (sys.stdout, sys.stderr):  # a Windows console may not encode every character in a reason
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    if Path(args.python).exists():
        args.python = os.path.abspath(args.python)  # cwd changes per script; do not resolve venv links
    root = (args.root or find_root(Path(__file__).resolve().parent)).resolve()
    scripts = discover(root, args.skill)
    if not scripts:
        print(f"no entry points found under {root}" + (f" for skill(s) {', '.join(args.skill)}" if args.skill else ""),
              file=sys.stderr)
        return 2
    if args.list:
        for s in scripts:
            print(s.relative_to(root).as_posix())
        return 0
    t0 = time.monotonic()
    results = []
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        for r in pool.map(lambda s: run_one(s, root, args.python, args.timeout, args.skip_known), scripts):
            results.append(r)
            if not args.quiet and r["status"] != "pass":
                print(f"{r['status'].upper():<18} {r['script']}  ({r.get('reason', '')})", flush=True)
                for line in r.get("stderr_tail", [])[-5:] if r["status"] in FAILURES else []:
                    print(f"    | {line}", flush=True)

    flaky = []
    for i, r in enumerate(results):
        if r["status"] in ("fail", "timeout") and args.retries > 0:
            first = {"status": r["status"], "reason": r.get("reason", ""), "seconds": r["seconds"]}
            for _ in range(args.retries):
                again = run_one(root / r["script"], root, args.python, args.timeout, args.skip_known)
                if again["status"] == "pass":
                    again["retried"] = True
                    again["first_attempt"] = first
                    results[i] = again
                    flaky.append(again)
                    break
                r["retry_status"] = again["status"]

    counts: dict[str, int] = {}
    for r in results:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    ver = subprocess.run([args.python, "-c", "import platform;print(platform.python_version())"],
                         capture_output=True, text=True).stdout.strip()
    wall = round(time.monotonic() - t0, 1)
    partial = [r for r in results if r["status"] == "pass" and r["not_run"]]
    print(f"\n{len(results)} entry points, Python {ver} on {sys.platform}, {args.workers} worker(s), {wall}s: "
          + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    for r in flaky:
        print(f"FLAKY              {r['script']}  (failed first with {r['first_attempt']['status']}: "
              f"{r['first_attempt']['reason']}; passed on retry)")
    for r in partial:
        print(f"PARTIAL            {r['script']}  ({r['not_run']} check(s) NOT RUN: {r.get('partial_reason', '')})")
    for r in sorted(results, key=lambda r: -r["seconds"])[:3]:
        print(f"  slowest: {r['seconds']:>6.1f}s  {r['script']}")

    bad = set(FAILURES) | (set(SOFT) if args.strict else set())
    failed = [r for r in results if r["status"] in bad]
    summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary_file:
        with open(summary_file, "a", encoding="utf-8") as fh:
            fh.write(f"### Self-tests: Python {ver} on {sys.platform}\n\n"
                     + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) + f" ({len(results)} entry points)\n\n")
            for r in [x for x in results if x["status"] != "pass"] + partial + flaky:
                label = r["status"] if r["status"] != "pass" else ("flaky" if r.get("retried") else "partial")
                fh.write(f"- `{label}` {r['script']}: {r.get('reason') or r.get('partial_reason', '') or r.get('first_attempt', {}).get('reason', '')}\n")
    if args.json:
        args.json.parent.mkdir(parents=True, exist_ok=True)
        args.json.write_text(json.dumps({"python": ver, "platform": sys.platform, "root": str(root), "workers": args.workers,
                                         "timeout": args.timeout, "skip_known": args.skip_known, "strict": args.strict,
                                         "wall_seconds": wall, "counts": counts, "partial": len(partial), "flaky": len(flaky),
                                         "results": results}, indent=1), encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Check that an experiment did what it said: that the runs moved only the variables meant to move, held the
rest, and left evidence that exists; and compare two parameter records one variable at a time.

Subcommands:
  diff   compare two records (parameter sets, specs, concepts) recursively, with a numeric tolerance. It lists
         every changed path, and given --independent, whether the change is confined to the variables the
         comparison is about. A second variable changing is a confounded comparison: the difference seen cannot
         be assigned to either. An independent variable that did not change means the two runs are the same
         test. (Replaces the earlier top-level diff; the input {"before", "after", "ignore"} is unchanged.)
  audit  check each experiment in a record (assets/experiment-record.schema.json) against its own runs:
         hypothesis and independent variables present; no variable both moved and held; every controlled
         variable constant across the runs; every independent variable actually varied; two or more runs to
         compare; evidence files that exist (with their SHA-256 when --root is given); a decision and a next
         step. FAIL means the experiment cannot support its conclusion; WARN means a gap to close.

The audit reads parameters as they were run, so it catches what a prose record hides, such as a "controlled"
duration that changed between renders. It does not judge whether the experiment was well chosen or what the
renders mean; that is done by looking at them.

Usage:
  experiment_log.py diff --before a.json --after b.json [--ignore notes,date] [--independent speed,damping] [--tolerance 1e-9]
  experiment_log.py diff --input spec.json
  experiment_log.py audit --input record.json [--root renders/] [--output report.json] [--force]
  experiment_log.py --self-test
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _exp_io import emit_json, finding, load_json, overall, sha256_file  # noqa: E402
from _schema_check import require_valid  # noqa: E402

TOOL = "experiment_log"


def walk(before, after, path, tol, ignore, out):
    if path and path.split(".")[0].split("[")[0] in ignore:
        return
    if isinstance(before, dict) and isinstance(after, dict):
        for k in sorted(set(before) | set(after)):
            p = f"{path}.{k}" if path else str(k)
            if k not in before:
                out.append({"path": p, "change": "added", "after": after[k]})
            elif k not in after:
                out.append({"path": p, "change": "removed", "before": before[k]})
            else:
                walk(before[k], after[k], p, tol, ignore, out)
    elif isinstance(before, list) and isinstance(after, list):
        if len(before) != len(after):
            out.append({"path": path, "change": "length", "before": len(before), "after": len(after)})
        for i, (x, y) in enumerate(zip(before, after)):
            walk(x, y, f"{path}[{i}]", tol, ignore, out)
    else:
        num = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
        if num(before) and num(after):
            if abs(before - after) > tol * max(1.0, abs(before), abs(after)):
                out.append({"path": path, "change": "changed", "before": before, "after": after})
        elif before != after:
            out.append({"path": path, "change": "changed", "before": before, "after": after})


def diff(spec, independent=None, tolerance=1e-9):
    before, after = spec.get("before", {}), spec.get("after", {})
    if not isinstance(before, dict) or not isinstance(after, dict):
        raise ValueError("before and after must be objects")
    ignore = set(spec.get("ignore", []))
    changes = []
    walk(before, after, "", tolerance, ignore, changes)
    top = lambda c: c["path"].split(".")[0].split("[")[0]
    variables = sorted({top(c) for c in changes})
    findings = []
    report = {"tool": TOOL, "operation": "diff", "changed_count": len(changes), "variables_changed": variables, "changes": changes,
              "tolerance": tolerance}
    if independent:
        extra = [v for v in variables if v not in independent]
        still = [v for v in independent if v not in variables]
        report["independent"] = independent
        if extra:
            findings.append(finding("WARN", "confounded", f"{extra} changed as well as the variable(s) under test, so the difference "
                                    "between the two cannot be assigned to either; change one thing at a time or run the combinations", also_changed=extra))
        if still:
            findings.append(finding("WARN", "independent-unchanged", f"{still} did not change: these two runs are the same test of it", unchanged=still))
        if not extra and not still:
            findings.append(finding("PASS", "controlled", "only the declared variable(s) changed"))
    report.update(findings=findings, status=overall(findings))
    return report


def audit(record, root=None):
    exps = record["experiments"]
    findings, rows, ids = [], [], set()
    for e in exps:
        eid = e["id"]
        if eid in ids:
            findings.append(finding("FAIL", "duplicate-id", f"two experiments are called {eid}", id=eid))
        ids.add(eid)
        iv, cv = set(e["independent_variables"]), set(e.get("controlled_variables", []))
        both = sorted(iv & cv)
        if both:
            findings.append(finding("FAIL", "variable-role-conflict", f"{both} are listed as both moved and held", id=eid, variables=both))
        runs = e.get("runs", [])
        varied, constant = {}, {}
        if len(runs) >= 2:
            names = set().union(*[set(r["params"]) for r in runs])
            for n in sorted(names):
                values = {json.dumps(r["params"].get(n), sort_keys=True) for r in runs}
                (varied if len(values) > 1 else constant)[n] = sorted(values)
            for n in sorted(cv):
                if n in varied:
                    findings.append(finding("FAIL", "control-varied", f"{n} is declared held but takes {len(varied[n])} values across the "
                                            "runs; the comparison is confounded", id=eid, variable=n, values=varied[n]))
            for n in sorted(iv):
                if n not in varied:
                    findings.append(finding("FAIL", "independent-not-varied", f"{n} is declared as moved but is the same in every run", id=eid, variable=n))
            undeclared = sorted(set(varied) - iv - cv)
            if undeclared:
                findings.append(finding("WARN", "undeclared-variation", f"{undeclared} varied between the runs and are neither moved nor held "
                                        "in the record: declare them, or hold them", id=eid, variables=undeclared))
        elif runs:
            findings.append(finding("WARN", "single-run", "one run cannot show an effect; make a second run that moves the variable", id=eid))
        else:
            findings.append(finding("WARN", "no-runs", "no runs are listed, so the plan cannot be checked against what was done", id=eid))
        evidence = list(e.get("evidence", [])) + [p for r in runs for p in r.get("evidence", [])]
        files = []
        if not evidence:
            findings.append(finding("WARN", "missing-evidence", "no render or note is linked to this experiment", id=eid))
        elif root:
            for p in evidence:
                path = Path(root) / p
                if path.is_file():
                    files.append({"path": p, "sha256": sha256_file(path)})
                elif path.is_dir():
                    files.append({"path": p, "folder": True, "files": sum(1 for _ in path.iterdir())})
                else:
                    findings.append(finding("WARN", "evidence-not-found", f"{p} does not exist under {root}", id=eid, path=p))
        if not e.get("decision"):
            findings.append(finding("WARN", "missing-decision", "no decision is recorded", id=eid))
        if not e.get("next_step"):
            findings.append(finding("WARN", "missing-next-step", "no follow-up or stop decision is recorded", id=eid))
        rows.append({"id": eid, "hypothesis": e["hypothesis"], "moved": sorted(iv), "held": sorted(cv), "runs": len(runs),
                     "varied_in_runs": sorted(varied), "evidence": evidence, "evidence_files": files,
                     "decision": e.get("decision"), "next_step": e.get("next_step")})
    return {"tool": TOOL, "operation": "audit", "experiments": rows, "findings": findings, "status": overall(findings),
            "note": "this checks the plan against the runs; it does not judge the experiment or what the renders show"}


def self_test():
    checks = []
    spec = {"before": {"duration": 1, "easing": "linear", "scale": 1.0, "notes": "a", "path": {"pts": [1, 2, 3]}},
            "after": {"duration": 0.7, "easing": "spring", "scale": 1.0 + 1e-12, "notes": "b", "path": {"pts": [1, 2, 4]}}, "ignore": ["notes"]}
    r = diff(spec)
    paths = {c["path"] for c in r["changes"]}
    assert paths == {"duration", "easing", "path.pts[2]"}, paths
    assert diff(spec, independent=["duration", "easing", "path"])["status"] == "PASS"
    checks.append("a nested diff finds path.pts[2], ignores notes and a 1e-12 float difference")
    c = diff(spec, independent=["duration"])
    assert c["status"] == "WARN" and c["findings"][0]["code"] == "confounded" and set(c["findings"][0]["details"]["also_changed"]) == {"easing", "path"}
    same = diff({"before": {"a": 1, "b": 2}, "after": {"a": 1, "b": 2}}, independent=["a"])
    assert same["findings"][0]["code"] == "independent-unchanged"
    checks.append("a second variable changing is reported as confounded; an unchanged independent variable as the same test")
    with tempfile.TemporaryDirectory(prefix="exp_log_") as td:
        root = Path(td)
        (root / "render-a").mkdir()
        (root / "render-a" / "f.png").write_bytes(b"x")
        (root / "note.txt").write_text("seen", encoding="utf-8")
        good = {"experiments": [{"id": "e1", "hypothesis": "more damping reduces overshoot", "independent_variables": ["damping"],
                                 "controlled_variables": ["mass", "stiffness"],
                                 "runs": [{"id": "r1", "params": {"damping": 0.2, "mass": 1, "stiffness": 40}, "evidence": ["render-a"]},
                                          {"id": "r2", "params": {"damping": 0.6, "mass": 1, "stiffness": 40}, "evidence": ["note.txt"]}],
                                 "outcomes": {"overshoot": [0.2, 0.05]}, "decision": "retain higher damping", "next_step": "test interruption"}]}
        schema_ok = audit(good, root)
        assert schema_ok["status"] == "PASS" and len(schema_ok["experiments"][0]["evidence_files"]) == 2, schema_ok["findings"]
        checks.append("a consistent experiment passes and its evidence is found and hashed")
        bad = json.loads(json.dumps(good))
        e = bad["experiments"][0]
        e["runs"][1]["params"]["mass"] = 2
        e["runs"][1]["params"]["duration"] = 3
        e["runs"][0]["params"]["duration"] = 1
        e["independent_variables"] = ["damping", "colour"]
        e["evidence"] = ["missing.png"]
        e.pop("decision")
        r = audit(bad, root)
        codes = {f["code"] for f in r["findings"]}
        assert {"control-varied", "independent-not-varied", "undeclared-variation", "evidence-not-found", "missing-decision"} <= codes, codes
        assert r["status"] == "FAIL"
        checks.append("a held variable that changed, a moved variable that did not, undeclared variation, missing evidence and no decision are all caught")
        # the earlier tool's fixture still audits cleanly
        old = {"experiments": [{"id": "e1", "hypothesis": "more damping reduces overshoot", "independent_variables": ["damping"],
                                "controlled_variables": ["mass", "stiffness"], "outcomes": {"overshoot": [0.2, 0.05]},
                                "evidence": ["render-a", "render-b"], "decision": "retain higher damping", "next_step": "test interruption"}]}
        require_valid(old, "experiment-record.schema.json")
        old_r = audit(old)
        assert {f["code"] for f in old_r["findings"]} == {"no-runs"}
        conflict = {"experiments": [{"id": "x", "hypothesis": "h", "independent_variables": ["a"], "controlled_variables": ["a"]}]}
        assert any(f["code"] == "variable-role-conflict" for f in audit(conflict)["findings"])
        try:
            require_valid({"experiments": [{"id": "x", "independent_variables": []}]}, "experiment-record.schema.json")
        except ValueError:
            checks.append("the earlier record format is still read; a record with no hypothesis or no independent variable fails the schema")
        else:
            raise AssertionError("an empty record was accepted")
        one = {"experiments": [{"id": "x", "hypothesis": "h", "independent_variables": ["a"], "runs": [{"id": "r", "params": {"a": 1}}]}]}
        assert any(f["code"] == "single-run" for f in audit(one)["findings"])
        checks.append("a single run is flagged: it cannot show an effect")
    return {"tool": TOOL, "status": "PASS", "checks": checks}


def build_parser():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--self-test", action="store_true")
    sp = ap.add_subparsers(dest="cmd")
    p = sp.add_parser("diff")
    p.add_argument("--input")
    p.add_argument("--before")
    p.add_argument("--after")
    p.add_argument("--ignore", default="")
    p.add_argument("--independent")
    p.add_argument("--tolerance", type=float, default=1e-9)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sp.add_parser("audit")
    p.add_argument("--input", required=True)
    p.add_argument("--root")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if a.self_test:
        r = self_test()
        emit_json(r)
        return 0
    if not a.cmd:
        ap.error("choose diff or audit, or --self-test")
    try:
        if a.cmd == "diff":
            if a.input:
                spec = load_json(a.input)
            elif a.before and a.after:
                spec = {"before": load_json(a.before), "after": load_json(a.after), "ignore": [x for x in a.ignore.split(",") if x]}
            else:
                raise ValueError("give --input, or --before and --after")
            report = diff(spec, a.independent.split(",") if a.independent else None, a.tolerance)
        else:
            record = load_json(a.input)
            require_valid(record, "experiment-record.schema.json")
            report = audit(record, a.root)
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    try:
        emit_json(report, a.output, a.force, sources=[p for p in (getattr(a, "input", None), getattr(a, "before", None), getattr(a, "after", None)) if p])
    except (ValueError, FileExistsError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    return 1 if report["status"] == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())

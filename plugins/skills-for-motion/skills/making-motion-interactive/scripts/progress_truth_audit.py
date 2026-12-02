#!/usr/bin/env python3
"""Audit a progress display against the work it claims to show: determinate progress against completed and total work, an indeterminate waiting contract, and stale results from superseded requests.

Determinate mode compares displayed progress with completed/total at each event and checks the event times, range, regression that
the work did not cause, progress that creeps while no work completes, a plateau parked near the end, a jump to complete, a total that
grows, and any ETA against the actual remaining time. Indeterminate mode forbids invented numbers and checks the waiting signals and
the escalation after a long wait. A requests list checks that an older generative or network result cannot overwrite a newer request.
"""
from __future__ import annotations

import sys

from _ir_io import base_parser, emit, finding, input_path, load_json, main_wrapper, num, run_self_test, worst

TOOL = "progress_truth_audit"
PURPOSE = __doc__.strip().splitlines()[0]
EPILOG = """Inputs:
  determinate   {"mode": "determinate", "events": [{"t": 0, "progress": 0, "completed": 0, "total": 10, "eta_s": 12}, ...], "max_error": 0.05,
                 "require_complete": true, "stall_s": 3, "plateau_s": 2, "plateau_at": 0.9, "jump_limit": 0.25}
  indeterminate {"mode": "indeterminate", "events": [...], "signals": ["waiting", "cancel"], "required_signals": ["waiting"], "elapsed_s": 40,
                 "escalate_after_s": 10, "escalation_signals": ["status-text", "retry"]}
  requests      {"requests": [{"id": "a", "started_t": 0, "committed_t": 5}, {"id": "b", "started_t": 2, "committed_t": 4}]}   (may accompany either mode)
Exit status: 0 no FAIL, 1 a FAIL finding, 2 invalid input."""


def audit_determinate(spec, findings):
    events = spec.get("events", [])
    if not isinstance(events, list) or len(events) < 2:
        raise ValueError("determinate mode requires >=2 events")
    rows, prev_p, prev_t, maxerr = [], -1e18, -1e18, 0.0
    prev_truth, prev_total, last_change_t, flat_since = None, None, None, None
    tol = num(spec.get("max_error", 0.05), "max_error", minimum=0)
    stall_s = num(spec.get("stall_s", 3), "stall_s", minimum=0)
    for i, e in enumerate(events):
        t, p = num(e.get("t"), "t"), num(e.get("progress"), "progress")
        if t < prev_t:
            findings.append(finding("FAIL", "event-order", "event times go backwards; sort by time before judging", index=i))
        if not 0 <= p <= 1:
            findings.append(finding("FAIL", "range", "progress outside [0,1]", index=i, progress=p))
        truth, err = None, None
        if e.get("completed") is not None and e.get("total") is not None:
            completed, total = num(e["completed"], "completed", minimum=0), num(e["total"], "total")
            if total <= 0:
                raise ValueError("total must be positive")
            truth = completed / total
            err = abs(p - truth)
            maxerr = max(maxerr, err)
            if prev_total is not None and total > prev_total:
                findings.append(finding("WARN", "denominator-grew", "the total grew during the run, so a fair display must move backwards or say the estimate changed; do not hide it by holding the bar still", index=i, total=total, previous=prev_total))
            if prev_truth is not None:
                if p > prev_p + 1e-9 and abs(truth - prev_truth) < 1e-12:
                    findings.append(finding("FAIL", "creep", "the display advances while no work completed; progress must be bound to completed work, not to elapsed time", index=i, t=t))
                if truth == prev_truth and p == prev_p and last_change_t is not None and t - last_change_t > stall_s and p < 1:
                    findings.append(finding("WARN", "stall-without-signal", f"no work completed for {t - last_change_t:.1f} s; a stalled determinate bar needs a status, retry or cancel path", index=i))
            if prev_truth is None or truth != prev_truth:
                last_change_t = t
            prev_truth, prev_total = truth, total
        if p < prev_p - 1e-12:
            # going backwards is honest only when the measured work itself went backwards (for example a total that grew)
            reg_ok = truth is not None and i > 0 and rows[-1]["truth"] is not None and truth < rows[-1]["truth"] - 1e-12
            if not reg_ok:
                findings.append(finding("FAIL", "regression", "displayed progress goes backwards although the work did not", index=i, progress=p, previous=prev_p))
        prev_p, prev_t = p, t
        rows.append({"t": t, "displayed": p, "truth": truth, "error": err})
    if any(r["error"] is not None and r["error"] > tol for r in rows):
        findings.append(finding("FAIL", "truth-error", "displayed progress diverges from the completed-work fraction", max_error=maxerr, tolerance=tol))
    if spec.get("require_complete", True) and rows[-1]["displayed"] < 1:
        findings.append(finding("FAIL", "incomplete", "final displayed progress is below 1"))
    jl = num(spec.get("jump_limit", 0.25), "jump_limit", minimum=0)
    if len(rows) >= 2 and rows[-1]["displayed"] >= 1 and rows[-1]["displayed"] - rows[-2]["displayed"] > jl:
        findings.append(finding("WARN", "jump-to-complete", f"the bar jumps {rows[-1]['displayed'] - rows[-2]['displayed']:.2f} to complete in one step; the earlier values were not tracking the work"))
    pa, ps = num(spec.get("plateau_at", 0.9), "plateau_at", minimum=0, maximum=1), num(spec.get("plateau_s", 2), "plateau_s", minimum=0)
    t_hi = next((r["t"] for r in rows if r["displayed"] >= pa), None)
    if t_hi is not None and rows[-1]["t"] - t_hi > ps and (rows[-1]["displayed"] < 1 or rows[-1]["t"] - t_hi > ps) and any(r["truth"] is not None and r["truth"] < pa - 0.05 for r in rows if r["t"] >= t_hi):
        findings.append(finding("FAIL", "fake-plateau", f"the bar sat at {pa:.0%} or more for over {ps:g} s while the work was still well short; it was parked, not measured"))
    etas = [(r["t"], e.get("eta_s")) for r, e in zip(rows, events) if e.get("eta_s") is not None]
    if etas:
        end_t = rows[-1]["t"]
        worst_rel = max(abs(eta - (end_t - t)) / max(end_t - t, 1e-9) for t, eta in etas if end_t - t > 1e-9) if any(end_t - t > 1e-9 for t, _ in etas) else 0.0
        if worst_rel > 0.5:
            findings.append(finding("WARN", "eta-unreliable", f"the ETA was off by up to {worst_rel:.0%} of the time remaining; show a range or no time until the rate is steady", worst_relative_error=worst_rel))
    return {"mode": "determinate", "events": rows, "max_truth_error": maxerr if any(r["error"] is not None for r in rows) else None}


def audit_indeterminate(spec, findings):
    for e in spec.get("events") or []:
        if e.get("progress") is not None:
            findings.append(finding("FAIL", "invented-progress", "an indeterminate state exposes a number; show activity, not a percentage"))
            break
    required = set(map(str, spec.get("required_signals", ["waiting"])))
    present = set(map(str, spec.get("signals", [])))
    missing = sorted(required - present)
    if missing:
        findings.append(finding("FAIL", "missing-waiting-signal", "the indeterminate state lacks required communication", missing=missing))
    elapsed, after = spec.get("elapsed_s"), spec.get("escalate_after_s")
    if elapsed is not None and after is not None and num(elapsed, "elapsed_s") > num(after, "escalate_after_s"):
        esc = set(map(str, spec.get("escalation_signals", [])))
        have = esc & present
        if not have:
            findings.append(finding("WARN", "no-escalation", f"the wait has run {float(elapsed):g} s, past {float(after):g} s, with no added status, retry or cancel; a longer spinner is not an answer", elapsed_s=elapsed))
    if "cancel" not in present and spec.get("cancellable", True) and elapsed is not None and num(elapsed, "elapsed_s") > 5:
        findings.append(finding("WARN", "no-cancel-path", "a wait over five seconds offers no cancel; add one where the operation can be stopped"))
    return {"mode": "indeterminate"}


def audit_requests(reqs, findings):
    rows = []
    for i, r in enumerate(reqs):
        rows.append({"id": str(r.get("id", i)), "started": num(r.get("started_t"), "started_t"),
                     "committed": None if r.get("committed_t") is None else num(r["committed_t"], "committed_t")})
    rows.sort(key=lambda r: r["started"])
    for i, a in enumerate(rows):
        for b in rows[i + 1:]:
            if a["committed"] is not None and a["committed"] > b["started"] and (b["committed"] is None or a["committed"] > b["committed"]):
                findings.append(finding("FAIL", "stale-result-committed", f"request {a['id']} was superseded by {b['id']} at {b['started']:g} but its result was committed at {a['committed']:g} over the newer intent; cancel or ignore results whose request is no longer current",
                                        stale=a["id"], newer=b["id"]))
    return {"requests": rows}


def analyse(spec):
    findings = []
    out = {"tool": TOOL}
    mode = str(spec.get("mode", "determinate" if spec.get("events") else "requests"))
    if mode == "indeterminate":
        out.update(audit_indeterminate(spec, findings))
    elif mode == "determinate":
        out.update(audit_determinate(spec, findings))
    elif mode != "requests":
        raise ValueError("mode must be determinate or indeterminate")
    if spec.get("requests"):
        out.update(audit_requests(spec["requests"], findings))
    if len(out) == 1:
        raise ValueError("provide events or requests")
    out["status"], out["findings"] = worst(findings), findings
    return out


def _self_test():
    checks = []
    original_form = {"mode": "determinate", "events": [{"t": 0, "progress": 0, "completed": 0, "total": 10}, {"t": 1, "progress": 0.3, "completed": 3, "total": 10},
                                              {"t": 2, "progress": 0.8, "completed": 8, "total": 10}, {"t": 3, "progress": 1.0, "completed": 10, "total": 10}], "max_error": 0.02}
    r = analyse(original_form)
    codes = {f["code"] for f in r["findings"]}
    checks.append(("original fixture passes", r["status"] in ("PASS", "WARN") and "truth-error" not in codes and "regression" not in codes, sorted(codes)))
    creep = {"mode": "determinate", "events": [{"t": 0, "progress": 0.1, "completed": 1, "total": 10}, {"t": 5, "progress": 0.4, "completed": 1, "total": 10}, {"t": 6, "progress": 1.0, "completed": 10, "total": 10}]}
    cc = {f["code"] for f in analyse(creep)["findings"]}
    checks.append(("progress that creeps with no work done fails, and the jump to complete is reported", "creep" in cc and "jump-to-complete" in cc and "truth-error" in cc, sorted(cc)))
    plateau = {"mode": "determinate", "events": [{"t": 0, "progress": 0.0, "completed": 0, "total": 100}, {"t": 2, "progress": 0.9, "completed": 20, "total": 100},
                                                  {"t": 8, "progress": 0.9, "completed": 60, "total": 100}, {"t": 10, "progress": 1.0, "completed": 100, "total": 100}], "max_error": 1.0}
    checks.append(("a bar parked at 90 percent while 20 percent of work is done fails", any(f["code"] == "fake-plateau" for f in analyse(plateau)["findings"]), ""))
    reg = {"mode": "determinate", "events": [{"t": 0, "progress": 0.5, "completed": 5, "total": 10}, {"t": 1, "progress": 0.3, "completed": 5, "total": 10}, {"t": 2, "progress": 1, "completed": 10, "total": 10}], "max_error": 1.0}
    checks.append(("regression with unchanged work fails", any(f["code"] == "regression" for f in analyse(reg)["findings"]), ""))
    grew = {"mode": "determinate", "events": [{"t": 0, "progress": 0.5, "completed": 5, "total": 10}, {"t": 1, "progress": 0.25, "completed": 5, "total": 20}, {"t": 2, "progress": 1, "completed": 20, "total": 20}], "max_error": 0.1}
    cg = {f["code"] for f in analyse(grew)["findings"]}
    checks.append(("a growing total allows the bar to fall back and warns", "denominator-grew" in cg and "regression" not in cg, sorted(cg)))
    ind = analyse({"mode": "indeterminate", "events": [{"t": 0, "progress": 0.4}], "signals": [], "required_signals": ["waiting"]})
    checks.append(("indeterminate with a number and no waiting signal fails twice", {f["code"] for f in ind["findings"]} >= {"invented-progress", "missing-waiting-signal"}, ""))
    esc = analyse({"mode": "indeterminate", "signals": ["waiting"], "elapsed_s": 40, "escalate_after_s": 10, "escalation_signals": ["status-text"]})
    checks.append(("a 40 s wait with no escalation warns", any(f["code"] == "no-escalation" for f in esc["findings"]), ""))
    rq = analyse({"requests": [{"id": "a", "started_t": 0, "committed_t": 5}, {"id": "b", "started_t": 2, "committed_t": 4}]})
    checks.append(("an older request committing after a newer one fails", any(f["code"] == "stale-result-committed" for f in rq["findings"]), ""))
    okq = analyse({"requests": [{"id": "a", "started_t": 0, "committed_t": 1}, {"id": "b", "started_t": 2, "committed_t": 4}]})
    checks.append(("requests that finish in order pass", okq["status"] == "PASS", ""))
    return run_self_test(TOOL, checks)


def main():
    ap = base_parser(TOOL, PURPOSE, EPILOG)
    ap.add_argument("--pretty", action="store_true", help="accepted for compatibility; output is always indented")
    ns = ap.parse_args()
    if ns.self_test:
        return _self_test()
    path = input_path(ns)
    if not path:
        ap.error("provide an input JSON path or --self-test")
    out = analyse(load_json(path))
    emit(out, ns.output, ns.force, [path])
    return 1 if out["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main_wrapper(TOOL, main))

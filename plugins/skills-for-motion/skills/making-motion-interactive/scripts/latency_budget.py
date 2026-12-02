#!/usr/bin/env python3
"""Analyse input-to-motion latency: measured stage traces, an input trace against the displayed response (onset delay and tracking lag), and an authored stage budget.

traces: per-event timestamps through the pipeline (input, dispatch, compute_end, render_end, present), reported by stage and end to end
as p50, p95, p99 and max against a budget. response: a recorded input trace and the displayed position it drives, giving the onset
delay and the tracking lag that best aligns the two (cross-correlation on a 1 ms grid). stages: an authored allocation, labelled as a
plan and never as a measurement.
"""
from __future__ import annotations

import math
import sys

from _ir_io import base_parser, emit, finding, input_path, load_json, main_wrapper, num, percentile, run_self_test, worst

TOOL = "latency_budget"
PURPOSE = __doc__.strip().splitlines()[0]
EPILOG = """Inputs (JSON object, milliseconds):
  traces    {"traces": [{"input": 0, "compute_end": 4, "render_end": 9, "present": 14}, ...], "stage_order": [...], "budget_ms": 20, "refresh_hz": 60}
  response  {"response": {"input": [{"t": 0, "x": 0}, ...], "output": [{"t": 0, "y": 0}, ...], "max_lag_ms": 200, "threshold": 1.0}, "budget_ms": 50}
  stages    {"stages": [{"name": "decode", "ms": 4}, ...], "budget_ms": 100}
A refresh_hz adds the expected wait for the next refresh (half a frame on average, one frame at worst) to a trace that stops before presentation.
Exit status: 0 no FAIL, 1 a FAIL finding, 2 invalid input."""


def summarise(values):
    return {"n": len(values), "p50_ms": percentile(values, .5), "p95_ms": percentile(values, .95), "p99_ms": percentile(values, .99), "max_ms": max(values)}


def analyse_traces(spec, findings):
    traces = spec["traces"]
    if not isinstance(traces, list) or not traces:
        raise ValueError("traces must be a non-empty array")
    stage_vals, end = {}, []
    keys0 = spec.get("stage_order")
    for i, tr in enumerate(traces):
        if not isinstance(tr, dict):
            raise ValueError("trace must be an object")
        keys = keys0 or [k for k in ["input", "dispatch", "compute_end", "render_end", "present"] if k in tr]
        if len(keys) < 2:
            raise ValueError("each trace needs at least two timestamp fields")
        ts = [num(tr[k], f"traces[{i}].{k}") for k in keys]
        if any(b < a for a, b in zip(ts, ts[1:])):
            findings.append(finding("FAIL", "timestamp-order", "trace timestamps go backwards; the clocks differ or a stage was logged out of order", trace=i))
        for a, b, ta, tb in zip(keys, keys[1:], ts, ts[1:]):
            stage_vals.setdefault(f"{a}->{b}", []).append(tb - ta)
        end.append(ts[-1] - ts[0])
    summary = {k: summarise(v) for k, v in stage_vals.items()}
    e = summarise(end)
    out = {"mode": "measured-traces", "stage_summary": summary, "end_to_end": e,
           "dominant_stage_by_p95": max(summary, key=lambda k: summary[k]["p95_ms"])}
    scope = (keys0 or [k for k in ["input", "dispatch", "compute_end", "render_end", "present"] if k in traces[0]])[-1]
    out["scope"] = f"input to {scope}"
    if spec.get("refresh_hz") and scope != "present":
        hz = num(spec["refresh_hz"], "refresh_hz", exclusive_min=0)
        out["added_by_display"] = {"mean_ms": 500.0 / hz, "worst_ms": 1000.0 / hz,
                                   "note": "the trace ends before the frame is shown; add the wait for the next refresh and the display's own processing"}
        findings.append(finding("WARN", "not-photon-latency", f"the trace ends at {scope}; the user sees the result after the next refresh, about {500.0 / hz:.1f} ms later on average"))
    if spec.get("budget_ms") is not None:
        b = num(spec["budget_ms"], "budget_ms", minimum=0)
        if e["p95_ms"] > b:
            findings.append(finding("WARN", "p95-budget", "measured p95 latency exceeds the budget", p95_ms=e["p95_ms"], budget_ms=b))
        if e["max_ms"] > 2 * b:
            findings.append(finding("WARN", "worst-case-spike", "the worst trace is more than twice the budget; spikes read as stalls even when the median is fine", max_ms=e["max_ms"], budget_ms=b))
    return out


def _resample(points, key, t0, t1):
    pts = sorted((num(p["t"], "t"), num(p[key], key)) for p in points)
    if len(pts) < 2:
        raise ValueError("each trace needs at least two points")
    out, j = [], 0
    n = int(t1 - t0) + 1
    for i in range(n):
        t = t0 + i
        while j + 1 < len(pts) - 1 and pts[j + 1][0] < t:
            j += 1
        (ta, ya), (tb, yb) = pts[j], pts[j + 1]
        f = 0.0 if tb == ta else min(1.0, max(0.0, (t - ta) / (tb - ta)))
        out.append(ya + f * (yb - ya))
    return out


def analyse_response(spec, findings):
    r = spec["response"]
    inp, outp = r.get("input"), r.get("output")
    if not inp or not outp:
        raise ValueError("response needs input and output point lists")
    t0 = max(min(p["t"] for p in inp), min(p["t"] for p in outp))
    t1 = min(max(p["t"] for p in inp), max(p["t"] for p in outp))
    if t1 - t0 < 20:
        raise ValueError("input and output traces overlap by less than 20 ms")
    x = _resample(inp, "x", t0, t1)
    y = _resample(outp, "y", t0, t1)
    max_lag = int(num(r.get("max_lag_ms", 200), "max_lag_ms", minimum=1))
    max_lag = min(max_lag, len(x) // 2)
    errs = []
    for lag in range(0, max_lag + 1):
        n = len(x) - lag
        errs.append(math.sqrt(sum((y[i + lag] - x[i]) ** 2 for i in range(n)) / n))
    k = min(range(len(errs)), key=lambda i: errs[i])
    lag = float(k)
    if 0 < k < len(errs) - 1:
        a, b, c = errs[k - 1], errs[k], errs[k + 1]
        denom = a - 2 * b + c
        if denom > 1e-12:
            lag = k + 0.5 * (a - c) / denom
    thr = num(r.get("threshold", 0.02 * (max(x) - min(x) or 1.0)), "threshold", exclusive_min=0)
    t_in = next((t0 + i for i, v in enumerate(x) if abs(v - x[0]) > thr), None)
    t_out = next((t0 + i for i, v in enumerate(y) if abs(v - y[0]) > thr), None)
    res = {"mode": "response", "tracking_lag_ms": lag, "rmse_at_best_lag": errs[k], "rmse_at_zero_lag": errs[0], "max_lag_searched_ms": max_lag,
           "onset_input_ms": t_in, "onset_output_ms": t_out, "onset_delay_ms": (t_out - t_in) if t_in is not None and t_out is not None else None,
           "scope": "recorded input to the displayed response"}
    if k == max_lag:
        findings.append(finding("WARN", "lag-at-search-limit", "the best alignment is at the edge of the search range; raise max_lag_ms"))
    if res["onset_delay_ms"] is not None and res["onset_delay_ms"] < 0:
        findings.append(finding("FAIL", "response-before-input", "the output moves before the input; the two recordings are not on one clock"))
    if spec.get("budget_ms") is not None:
        b = num(spec["budget_ms"], "budget_ms", minimum=0)
        worst_ms = max(lag, res["onset_delay_ms"] or 0.0)
        if worst_ms > b:
            findings.append(finding("WARN", "response-over-budget", f"the response trails the input by {worst_ms:.0f} ms against a budget of {b:g} ms; look at the stage that adds the delay (smoothing, queued frames, a spring that is too soft)",
                                    tracking_lag_ms=lag, onset_delay_ms=res["onset_delay_ms"]))
    return res


def analyse(spec):
    findings = []
    if "traces" in spec:
        out = analyse_traces(spec, findings)
    elif "response" in spec:
        out = analyse_response(spec, findings)
    else:
        stages = spec.get("stages", [])
        if not stages:
            raise ValueError("provide measured traces, a response recording or authored stages")
        ms = [num(s.get("ms"), f"stages[{i}].ms", minimum=0) for i, s in enumerate(stages)]
        total = sum(ms)
        budget = num(spec.get("budget_ms", math.inf), "budget_ms", minimum=0)
        if total > budget:
            findings.append(finding("WARN", "authored-budget", "the authored stage allocation exceeds the budget", total_ms=total, budget_ms=budget))
        findings.append(finding("WARN", "not-measured", "stage values are an authored plan, not measured latency"))
        out = {"mode": "authored-budget", "total_ms": total, "budget_ms": None if budget == math.inf else budget,
               "largest_stage": max(stages, key=lambda s: s.get("ms", 0)).get("name")}
    return {"tool": TOOL, "status": worst(findings), **out, "findings": findings}


def _self_test():
    checks = []
    original_form = {"traces": [{"input": 0.0, "compute_end": 4.0, "render_end": 9.0, "present": 14.0}, {"input": 100.0, "compute_end": 105.0, "render_end": 111.0, "present": 117.0},
                      {"input": 200.0, "compute_end": 204.0, "render_end": 210.0, "present": 216.0}], "budget_ms": 20}
    r = analyse(original_form)
    checks.append(("original traces: p50 end to end is 16 ms and the budget holds", r["status"] == "PASS" and abs(r["end_to_end"]["p50_ms"] - 16.0) < 1e-9, r["end_to_end"]))
    r = analyse({"traces": [{"input": 0, "dispatch": 2, "compute_end": 6}, {"input": 10, "dispatch": 12, "compute_end": 15}], "refresh_hz": 60})
    checks.append(("a trace that stops before present is flagged as not photon latency", any(f["code"] == "not-photon-latency" for f in r["findings"]), ""))
    checks.append(("regressing timestamps fail", analyse({"traces": [{"input": 5, "present": 1}]})["status"] == "FAIL", ""))
    st = analyse({"stages": [{"name": "a", "ms": 10}, {"name": "b", "ms": 30}], "budget_ms": 25})
    checks.append(("authored stages are labelled not-measured and over budget", {"authored-budget", "not-measured"} <= {f["code"] for f in st["findings"]} and st["largest_stage"] == "b", ""))
    inp = [{"t": i * 4, "x": 100 * math.sin(i * 4 / 200.0)} for i in range(200)]
    out = [{"t": i * 4, "y": 100 * math.sin((i * 4 - 48.0) / 200.0)} for i in range(200)]
    rr = analyse({"response": {"input": inp, "output": out, "max_lag_ms": 150}, "budget_ms": 30})
    checks.append(("a 48 ms trailing copy is found at 48 ms", abs(rr["tracking_lag_ms"] - 48.0) < 0.5 and any(f["code"] == "response-over-budget" for f in rr["findings"]), rr["tracking_lag_ms"]))
    step_in = [{"t": t, "x": 0 if t < 100 else 50} for t in range(0, 400, 2)]
    step_out = [{"t": t, "y": 0 if t < 133 else 50} for t in range(0, 400, 2)]
    sr = analyse({"response": {"input": step_in, "output": step_out, "threshold": 5}})
    checks.append(("onset delay of a step is 33 ms", abs(sr["onset_delay_ms"] - 33.0) <= 2.0, sr["onset_delay_ms"]))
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

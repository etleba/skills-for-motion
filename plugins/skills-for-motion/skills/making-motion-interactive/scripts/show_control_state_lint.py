#!/usr/bin/env python3
"""Check a live show-control contract: cue list, clock authority and drift, devices, operator controls, recovery points and rehearsal coverage.

The input is the show contract (assets/live-show-control.schema.json). The check parses timecode at the show frame rate
(drop-frame included), orders cues, flags ambiguous or unreachable cues, compares worst-case clock drift with the stated
tolerance, finds stretches with no recovery point, confirms that every state can reach the safe state, and lists the
failure classes that have no rehearsal case. It does not run the show; show_cue_rehearsal.py does.
"""
from __future__ import annotations

import re
import sys
from collections import deque

from _ir_io import base_parser, emit, finding, input_path, load_json, main_wrapper, num, run_self_test, worst
from _schema_check import require_valid, validate

TOOL = "show_control_state_lint"
PURPOSE = __doc__.strip().splitlines()[0]
FAILURE_CLASSES = ("duplicate", "skipped", "late", "early", "restart", "clock-jump", "device-loss", "takeover")
EPILOG = """Cue fields: id, at (seconds or "HH:MM:SS:FF"; ";" before FF means drop-frame), trigger (timecode | operator | external),
from, to, priority, retrigger (ignore | restart | toggle | queue), early (ignore | hold | fire), late (skip | catchup | chase | fire),
late_window_ms, idempotent, chase, recovery_point, device, duration.
Rehearsal case 'covers' values: """ + ", ".join(FAILURE_CLASSES) + """.
Exit status: 0 no FAIL, 1 a FAIL finding, 2 invalid input."""

_TC = re.compile(r"^(\d+):(\d{2}):(\d{2})([:;])(\d{2})$")


def timecode_to_seconds(text, fps, drop_frame=False):
    m = _TC.match(str(text).strip())
    if not m:
        raise ValueError(f"timecode {text!r} must look like HH:MM:SS:FF")
    h, mi, s, sep, f = int(m[1]), int(m[2]), int(m[3]), m[4], int(m[5])
    drop = drop_frame or sep == ";"
    nominal = int(round(fps))
    if f >= nominal:
        raise ValueError(f"timecode {text!r} has frame {f} but the rate is {nominal} frames per second")
    if drop:
        if nominal not in (30, 60):
            raise ValueError("drop-frame applies to 29.97 and 59.94 only")
        d = 2 if nominal == 30 else 4
        minutes = 60 * h + mi
        frames = ((h * 3600 + mi * 60 + s) * nominal + f) - d * (minutes - minutes // 10)
        return frames / (nominal * 1000.0 / 1001.0)
    return h * 3600 + mi * 60 + s + f / fps


def seconds_of(value, fps, drop, name):
    if isinstance(value, str):
        return timecode_to_seconds(value, fps, drop)
    return num(value, name, minimum=0)


def parse_show(spec):
    """Return the normalised model shared by the lint and the rehearsal simulator."""
    if not str(spec.get("show_id", "")):
        raise ValueError("show_id is required")
    fps = num(spec.get("fps", 30), "fps", exclusive_min=0)
    drop = bool(spec.get("drop_frame", False))
    states = {}
    for i, s in enumerate(spec.get("states") or []):
        item = {"id": s} if isinstance(s, str) else dict(s)
        if not item.get("id"):
            raise ValueError(f"states[{i}] needs an id")
        states[str(item["id"])] = {"kind": item.get("kind", "stable")}
    cues = []
    seen = set()
    for i, c in enumerate(spec.get("cues") or []):
        if not isinstance(c, dict) or not c.get("id"):
            raise ValueError(f"cues[{i}] needs an id")
        cid = str(c["id"])
        if cid in seen:
            raise ValueError(f"duplicate cue id {cid!r}")
        seen.add(cid)
        trigger = c.get("trigger") or ("timecode" if c.get("at") is not None else "operator")
        at = None
        if c.get("at") is not None:
            at = seconds_of(c["at"], fps, drop, f"cues[{i}].at")
        cues.append({"id": cid, "at": at, "trigger": trigger, "from": c.get("from"), "to": c.get("to"),
                     "priority": int(c.get("priority", 0)), "retrigger": c.get("retrigger"), "early": c.get("early"),
                     "late": c.get("late"), "late_window_ms": num(c.get("late_window_ms", 0), "late_window_ms", minimum=0),
                     "idempotent": bool(c.get("idempotent", False)), "chase": bool(c.get("chase", True)),
                     "recovery_point": bool(c.get("recovery_point", False)), "device": c.get("device"),
                     "duration": num(c.get("duration", 0), "duration", minimum=0)})
    devices = {}
    for i, d in enumerate(spec.get("devices") or []):
        if not isinstance(d, dict) or not d.get("id"):
            raise ValueError(f"devices[{i}] needs an id")
        devices[str(d["id"])] = {"role": d.get("role", "playback"), "latency_ms": num(d.get("latency_ms", 0), "latency_ms", minimum=0),
                                 "jitter_ms": num(d.get("jitter_ms", 0), "jitter_ms", minimum=0),
                                 "timeout_ms": num(d.get("timeout_ms", 0), "timeout_ms", minimum=0)}
    clock = dict(spec.get("clock") or {})
    recovery = dict(spec.get("recovery") or {})
    controls = [dict(c) for c in (spec.get("operator_controls") or [])]
    start_state = str(spec.get("start_state") or (next(iter(states)) if states else ""))
    return {"show_id": str(spec["show_id"]), "fps": fps, "drop": drop, "states": states, "cues": cues, "devices": devices,
            "clock": clock, "recovery": recovery, "controls": controls, "start_state": start_state,
            "cases": list(spec.get("rehearsal_cases") or [])}


def show_end(model):
    ends = [c["at"] + c["duration"] for c in model["cues"] if c["at"] is not None]
    return max(ends) if ends else 0.0


def lint(spec):
    m = parse_show(spec)
    findings = []
    cues, states, devices = m["cues"], m["states"], m["devices"]
    if not cues:
        findings.append(finding("FAIL", "no-cues", "the contract declares no cues"))
    if not states:
        findings.append(finding("FAIL", "no-states", "declare the states the show can be in, including the safe state"))
    safe = m["recovery"].get("safe_state")
    if not safe:
        findings.append(finding("FAIL", "no-safe-state", "recovery.safe_state is missing; name the state the output returns to when anything fails"))
    elif safe not in states:
        findings.append(finding("FAIL", "unknown-safe-state", f"safe state {safe!r} is not in states"))
    for c in cues:
        for key in ("from", "to"):
            if c[key] is not None and c[key] not in states:
                findings.append(finding("FAIL", "unknown-state", f"cue {c['id']} names undeclared state {c[key]!r} in {key}"))
        if c["device"] is not None and c["device"] not in devices:
            findings.append(finding("FAIL", "unknown-device", f"cue {c['id']} targets undeclared device {c['device']!r}"))
        if c["trigger"] in ("operator", "external") and not c["retrigger"]:
            findings.append(finding("WARN", "retrigger-undeclared", f"cue {c['id']} is {c['trigger']}-triggered with no retrigger policy; declare ignore, restart, toggle or queue"))
        if c["trigger"] == "external" and not c["idempotent"] and c["retrigger"] != "ignore":
            findings.append(finding("FAIL", "external-not-idempotent", f"external cue {c['id']} can arrive twice; make it idempotent or set retrigger to ignore"))
        if c["at"] is not None and c["trigger"] != "timecode" and not (c["early"] and c["late"]):
            findings.append(finding("WARN", "early-late-undeclared", f"cue {c['id']} has a nominal time but no early/late policy; decide whether a cue fired out of place holds, skips, chases or fires", ))
        if c["at"] is not None:
            dev = devices.get(c["device"] or "")
            if dev and dev["latency_ms"] > 0 and c["late_window_ms"] and c["late_window_ms"] < dev["latency_ms"]:
                findings.append(finding("WARN", "window-below-latency", f"cue {c['id']} late window {c['late_window_ms']} ms is shorter than device latency {dev['latency_ms']} ms; it can never count as on time"))
    ids = [c["id"] for c in cues]
    timed = sorted((c for c in cues if c["at"] is not None and c["trigger"] == "timecode"), key=lambda c: (c["at"], -c["priority"]))
    for a, b in zip(timed, timed[1:]):
        if abs(a["at"] - b["at"]) < 1e-9 and a["priority"] == b["priority"] and (a["device"] == b["device"] or a["device"] is None or b["device"] is None):
            findings.append(finding("FAIL", "ambiguous-simultaneous", f"cues {a['id']} and {b['id']} fire at one time with equal priority; set distinct priorities", at=a["at"]))
    # state graph from cue from/to, entered from start
    edges = {s: set() for s in states}
    for c in cues:
        if c["to"] in states:
            for src in ([c["from"]] if c["from"] in states else list(states)):
                if src != c["to"]:
                    edges[src].add(c["to"])
    start = m["start_state"]
    reach, queue = {start}, deque([start])
    while queue and start in states:
        for n in edges.get(queue.popleft(), ()):
            if n not in reach:
                reach.add(n)
                queue.append(n)
    unreachable = sorted(set(states) - reach - {safe})  # the safe state is entered by recovery, not by a cue
    if unreachable:
        findings.append(finding("WARN", "state-unreachable", "states no cue leads to; remove them or add the cue", states=unreachable))
    reset_any = any(str(c.get("action")) in ("reset", "takeover") for c in m["controls"])
    if safe in states:
        no_exit = [s for s in sorted(reach) if s != safe and safe not in _reaches(edges, s) and not reset_any]
        if no_exit:
            findings.append(finding("FAIL", "no-path-to-safe", "states with no cue path to the safe state and no operator reset or takeover; add a reset control or a cue",
                                    states=no_exit))
    # operator controls
    actions = {str(c.get("action")) for c in m["controls"]}
    for need in ("go", "hold", "reset", "takeover", "release"):
        if need not in actions:
            findings.append(finding("WARN" if need in ("go", "release") else "FAIL" if need in ("hold", "reset") else "WARN", f"control-{need}-missing",
                                    f"no operator control with action {need!r}" + ("; takeover needs a release that returns to automation" if need == "release" else "")))
    for c in m["controls"]:
        if not c.get("feedback"):
            findings.append(finding("WARN", "control-no-feedback", f"operator control {c.get('id', c.get('action'))} has no visible feedback; the operator cannot confirm it took effect"))
    # clock authority and drift
    clock = m["clock"]
    if not clock.get("authority"):
        findings.append(finding("FAIL", "no-clock-authority", "clock.authority is missing; name the single source of show time"))
    tol = clock.get("tolerance_ms")
    dev_spread = max((d["latency_ms"] + d["jitter_ms"] for d in devices.values()), default=0.0) - min((d["latency_ms"] for d in devices.values()), default=0.0)
    if tol is None:
        findings.append(finding("WARN", "no-sync-tolerance", "clock.tolerance_ms is missing; state how much offset between devices the show allows"))
    else:
        tol = num(tol, "clock.tolerance_ms", minimum=0)
        if dev_spread > tol:
            findings.append(finding("WARN", "device-spread-over-tolerance", f"device latency spread plus jitter is {dev_spread:.1f} ms, above the tolerance {tol:.1f} ms; compensate per-device offsets or loosen the tolerance"))
        ppm = clock.get("drift_ppm")
        if ppm is not None:
            ppm = num(ppm, "clock.drift_ppm", minimum=0)
            end = show_end(m)
            resync = sorted(float(x) for x in (clock.get("resync_points_s") or []))
            pts = [0.0] + resync + [max(end, resync[-1] if resync else 0.0)]
            gap = max(b - a for a, b in zip(pts, pts[1:])) if len(pts) > 1 else end
            worst_ms = ppm * 1e-6 * gap * 1000.0
            if worst_ms > tol:
                findings.append(finding("WARN", "drift-over-tolerance", f"free-running drift of {ppm:g} ppm reaches {worst_ms:.1f} ms across the longest span between resyncs ({gap:.0f} s), above the tolerance {tol:.1f} ms; add resync points or lock to the authority",
                                        worst_ms=round(worst_ms, 3), longest_span_s=round(gap, 3)))
    # devices
    for did, d in devices.items():
        if d["timeout_ms"] <= 0:
            findings.append(finding("WARN", "no-failure-detection", f"device {did} has no timeout_ms; a lost output would go unnoticed"))
    rec = m["recovery"]
    for key in ("on_device_loss", "on_clock_loss", "reconnect"):
        if not rec.get(key):
            findings.append(finding("WARN", f"recovery-{key}-undeclared", f"recovery.{key} is not declared"))
    # recovery points
    points = sorted(c["at"] for c in cues if c["recovery_point"] and c["at"] is not None)
    end = show_end(m)
    max_gap = rec.get("max_recovery_gap_s")
    if end > 0:
        if not points:
            findings.append(finding("WARN", "no-recovery-points", "no cue is marked recovery_point; a resume can only restart from the top"))
        else:
            spans = [points[0]] + [b - a for a, b in zip(points, points[1:])] + [end - points[-1]]
            if max_gap is not None and max(spans) > num(max_gap, "recovery.max_recovery_gap_s"):
                findings.append(finding("WARN", "recovery-gap", f"the longest stretch without a recovery point is {max(spans):.1f} s, over the allowed {float(max_gap):.1f} s",
                                        longest_s=round(max(spans), 3)))
    # rehearsal coverage
    covered = {str(x) for case in m["cases"] if isinstance(case, dict) for x in (case.get("covers") or [])}
    missing = [k for k in FAILURE_CLASSES if k not in covered]
    if missing:
        findings.append(finding("WARN", "rehearsal-gaps", "failure classes with no rehearsal case; rehearse them on the real hardware before the show", classes=missing))
    return {"tool": TOOL, "status": worst(findings), "show_id": m["show_id"], "cue_count": len(cues), "timed_cue_order": [c["id"] for c in timed],
            "show_end_s": round(end, 6), "reachable_states": sorted(reach), "unreachable_states": unreachable,
            "recovery_points_s": points, "findings": findings,
            "interpretation_boundary": "The contract is checked, not the show. Readiness needs the rehearsal on the actual playback and display hardware."}


def _reaches(edges, start):
    seen, queue = {start}, deque([start])
    while queue:
        for n in edges.get(queue.popleft(), ()):
            if n not in seen:
                seen.add(n)
                queue.append(n)
    return seen


SAMPLE = {"show_id": "lobby-wall", "fps": 30, "start_state": "idle",
          "states": ["idle", "intro", "main", "outro", {"id": "safe-hold", "kind": "safe"}],
          "clock": {"authority": "timecode", "source": "LTC", "tolerance_ms": 40, "drift_ppm": 20, "resync_points_s": [0, 300, 600]},
          "devices": [{"id": "media-server", "latency_ms": 33, "jitter_ms": 4, "timeout_ms": 500},
                      {"id": "led-wall", "latency_ms": 50, "jitter_ms": 6, "timeout_ms": 500}],
          "cues": [{"id": "intro", "at": "00:00:00:00", "from": "idle", "to": "intro", "recovery_point": True, "priority": 1},
                   {"id": "main", "at": "00:01:00:00", "from": "intro", "to": "main", "recovery_point": True},
                   {"id": "outro", "at": "00:09:00:00", "from": "main", "to": "outro", "recovery_point": True, "duration": 60},
                   {"id": "go-live", "trigger": "external", "to": "intro", "idempotent": True, "retrigger": "ignore"}],
          "operator_controls": [{"id": "b1", "action": "go", "feedback": "next-cue-lamp"}, {"id": "b2", "action": "hold", "feedback": "hold-lamp"},
                                {"id": "b3", "action": "reset", "feedback": "state-readout"}, {"id": "b4", "action": "takeover", "feedback": "manual-banner"},
                                {"id": "b5", "action": "release", "feedback": "manual-banner"}],
          "recovery": {"safe_state": "safe-hold", "on_device_loss": "hold", "on_clock_loss": "hold", "reconnect": "resync-to-clock", "max_recovery_gap_s": 300},
          "rehearsal_cases": [{"name": "led wall unplugged", "covers": ["device-loss"]}]}


def _self_test():
    checks = []
    checks.append(("non-drop timecode 00:00:01:15 at 30 fps is 1.5 s", abs(timecode_to_seconds("00:00:01:15", 30) - 1.5) < 1e-12, ""))
    df = timecode_to_seconds("01:00:00;00", 30)
    checks.append(("drop-frame 01:00:00;00 is 107892 frames = 3599.9964 s", abs(df - 107892 / (30000 / 1001)) < 1e-9 and abs(df - 3599.9964) < 1e-3, df))
    ten = timecode_to_seconds("00:10:00;00", 30)
    checks.append(("drop-frame 00:10:00;00 is 17982 frames", abs(ten - 17982 / (30000 / 1001)) < 1e-9, ten))
    try:
        timecode_to_seconds("00:00:00:31", 30)
        bad = False
    except ValueError:
        bad = True
    checks.append(("frame number above the rate is rejected", bad, ""))
    checks.append(("the sample contract is valid against live-show-control.schema.json", validate(SAMPLE, "live-show-control.schema.json") == [], validate(SAMPLE, "live-show-control.schema.json")[:3]))
    checks.append(("the schema rejects an unknown retrigger policy and a missing cue list", validate(dict(SAMPLE, cues=[{"id": "x", "retrigger": "sometimes"}]), "live-show-control.schema.json") != []
                   and validate({"show_id": "a", "states": ["x"]}, "live-show-control.schema.json") != [], ""))
    r = lint(SAMPLE)
    codes = {f["code"] for f in r["findings"]}
    checks.append(("sample contract has no FAIL", r["status"] != "FAIL", sorted(codes)))
    checks.append(("rehearsal gaps are listed", "rehearsal-gaps" in codes, sorted(codes)))
    checks.append(("recovery gap beyond the allowance is warned", "recovery-gap" in codes, r["recovery_points_s"]))
    bad = dict(SAMPLE, cues=SAMPLE["cues"] + [{"id": "dup", "at": "00:01:00:00", "from": "intro", "to": "main"}], recovery=dict(SAMPLE["recovery"], safe_state="nowhere"))
    rb = lint(bad)
    bc = {f["code"] for f in rb["findings"]}
    checks.append(("equal-priority simultaneous cues and an unknown safe state fail", rb["status"] == "FAIL" and "ambiguous-simultaneous" in bc and "unknown-safe-state" in bc, sorted(bc)))
    drift = dict(SAMPLE, clock=dict(SAMPLE["clock"], resync_points_s=[], drift_ppm=200))
    checks.append(("drift of 200 ppm over the show exceeds 40 ms", "drift-over-tolerance" in {f["code"] for f in lint(drift)["findings"]}, ""))
    ext = json_copy = dict(SAMPLE)
    ext = dict(SAMPLE, cues=[dict(c) for c in SAMPLE["cues"]])
    ext["cues"][-1] = {"id": "go-live", "trigger": "external", "to": "intro"}
    checks.append(("external cue that can double-fire fails", "external-not-idempotent" in {f["code"] for f in lint(ext)["findings"]}, ""))
    return run_self_test(TOOL, checks)


def main():
    ap = base_parser(TOOL, PURPOSE, EPILOG)
    ns = ap.parse_args()
    if ns.self_test:
        return _self_test()
    path = input_path(ns)
    if not path:
        ap.error("provide an input JSON path or --self-test")
    spec = load_json(path)
    require_valid(spec, "live-show-control.schema.json")
    out = lint(spec)
    emit(out, ns.output, ns.force, [path])
    return 1 if out["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main_wrapper(TOOL, main))

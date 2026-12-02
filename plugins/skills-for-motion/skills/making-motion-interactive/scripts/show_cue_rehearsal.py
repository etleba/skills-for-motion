#!/usr/bin/env python3
"""Rehearse a live cue list against injected faults and report what state it ends in and how it recovers.

The show contract is the one show_control_state_lint.py checks. Each rehearsal case is a list of timed events (operator
triggers, double or early or late triggers, timecode jumps, clock loss, device loss and return, takeover and release,
restart). The engine applies the contract's early, late and retrigger policies, the clock-loss and device-loss
policies and the reconnect policy, then reports the state timeline, skipped, late and duplicated cues, time to the safe
state, any sync error after recovery and the recovery plan (recovery point and cues to chase). It models the control
logic, not the hardware; rehearse the same cases on the real playback and display system as well.
"""
from __future__ import annotations

import sys

from _ir_io import base_parser, emit, finding, input_path, load_json, main_wrapper, num, run_self_test, worst
from _schema_check import require_valid, validate
from show_control_state_lint import parse_show, show_end

TOOL = "show_cue_rehearsal"
PURPOSE = __doc__.strip().splitlines()[0]
EPILOG = """Case: {"name": "...", "covers": ["device-loss"], "duration_s": 60, "events": [...], "expect": {...}}
Event kinds ("do"): start {position}, trigger {cue, source}, clock_jump {delta_s}, clock_loss, clock_return {offset_ms},
device_loss {device}, device_return {device}, operator {action: hold|resume|takeover|release|reset|back|skip}, restart.
Every event has t (wall seconds). Expect keys: final_state, automation (auto|manual), held (bool), max_time_to_safe_ms, max_sync_error_ms.
Use --case NAME to run one case; otherwise every rehearsal_cases entry that has events runs.
Exit status: 0 no FAIL, 1 a FAIL finding, 2 invalid input."""


class Engine:
    def __init__(self, show, case):
        self.m = show
        self.cues = show["cues"]
        self.timed = sorted((c for c in self.cues if c["trigger"] == "timecode" and c["at"] is not None), key=lambda c: (c["at"], -c["priority"]))
        self.by_id = {c["id"]: c for c in self.cues}
        rec = show["recovery"]
        self.safe = rec.get("safe_state") or next(iter(show["states"]), "")
        self.on_device = rec.get("on_device_loss", "hold")
        self.on_clock = rec.get("on_clock_loss", "hold")
        self.reconnect = rec.get("reconnect", "resync-to-clock")
        self.tol_s = num(show["clock"].get("tolerance_ms", 0), "tolerance_ms", minimum=0) / 1000.0
        self.drift = num(show["clock"].get("drift_ppm", 0), "drift_ppm", minimum=0) * 1e-6
        self.wall = 0.0
        self.pos = 0.0
        self.running = False
        self.held = False
        self.auto = True
        self.clock_ok = True
        self.state = show["start_state"]
        self.fired = {}
        self.queue = []
        self.down = {}
        self.log = []
        self.issues = []
        self.metrics = {"skipped": [], "late": [], "early": [], "duplicates": [], "suppressed": [], "time_to_safe_ms": None, "sync_error_ms": 0.0}
        self.fault_t = None
        self.auth0 = None            # (wall, position) when the authority clock started
        self.auth_jump = 0.0         # timecode discontinuities applied to the authority

    # -- helpers
    def note(self, what, **extra):
        self.log.append({"wall_s": round(self.wall, 4), "pos_s": round(self.pos, 4), "state": self.state, "event": what, **extra})

    def chase_state(self, pos):
        st = self.m["start_state"]
        for c in self.timed:
            if c["at"] <= pos + 1e-9 and c["chase"] and c["to"] in self.m["states"]:
                st = c["to"]
        return st

    def recovery_point(self, pos):
        pts = [c for c in self.timed if c["recovery_point"] and c["at"] <= pos + 1e-9]
        return max(pts, key=lambda c: c["at"]) if pts else None

    def recovery_plan(self, pos):
        rp = self.recovery_point(pos)
        start = rp["at"] if rp else 0.0
        replay = [c["id"] for c in self.timed if start - 1e-9 <= c["at"] <= pos + 1e-9 and c["chase"]]
        return {"position_s": round(pos, 4), "recovery_point": rp["id"] if rp else None, "resume_from_s": round(start, 4),
                "cues_to_chase": replay, "state_after_chase": self.chase_state(pos)}

    def authority_pos(self):
        if self.auth0 is None:
            return self.pos
        return max(0.0, self.auth0[1] + (self.wall - self.auth0[0]) + self.auth_jump)

    def device_down(self, name):
        return name is not None and name in self.down

    def fire(self, cue, how="timecode", at_wall=None):
        wall = self.wall if at_wall is None else at_wall
        prior = self.fired.get(cue["id"], 0)
        if prior and not cue["idempotent"] and cue["retrigger"] != "ignore":
            self.metrics["duplicates"].append(cue["id"])
            self.issues.append(finding("FAIL", "duplicate-effect", f"cue {cue['id']} fired {prior + 1} times and is not idempotent; make it idempotent or set retrigger to ignore", cue=cue["id"]))
        if self.device_down(cue["device"]):
            self.metrics["suppressed"].append(cue["id"])
            self.issues.append(finding("WARN", "cue-lost-to-device", f"cue {cue['id']} fired while device {cue['device']} was down and had no effect; it must be chased after the device returns", cue=cue["id"]))
            self.log.append({"wall_s": round(wall, 4), "pos_s": round(self.pos, 4), "state": self.state, "event": f"cue {cue['id']} suppressed (device down)", "how": how})
            return
        self.fired[cue["id"]] = prior + 1
        if cue["to"] in self.m["states"]:
            self.state = cue["to"]
        self.log.append({"wall_s": round(wall, 4), "pos_s": round(self.pos, 4), "state": self.state, "event": f"cue {cue['id']} fired", "how": how})

    def advance(self, wall_to):
        dt = wall_to - self.wall
        if dt < 0:
            raise ValueError("events must be in time order")
        if dt == 0:
            return
        if self.running and self.clock_ok and not self.held:
            new = self.pos + dt
            for c in self.timed:
                if self.pos < c["at"] <= new + 1e-12:
                    when = self.wall + (c["at"] - self.pos)
                    if self.auto:
                        self.pos_at = c["at"]
                        self._timed_fire(c, when)
                    else:
                        self.metrics["skipped"].append(c["id"])
                        self.log.append({"wall_s": round(when, 4), "pos_s": round(c["at"], 4), "state": self.state, "event": f"cue {c['id']} passed under manual control"})
            self.pos = new
        elif self.running and not self.clock_ok and self.on_clock == "freerun" and not self.held:
            self.pos += dt
        # queued retriggers whose cue duration ended
        self.wall = wall_to

    def _timed_fire(self, c, when):
        keep = self.pos
        self.pos = c["at"]
        self.fire(c, "timecode", when)
        self.pos = keep

    # -- events
    def apply(self, ev):
        do = ev.get("do")
        t = num(ev.get("t"), "event.t", minimum=0)
        self.advance(t)
        if do == "start":
            self.running = True
            self.pos = num(ev.get("position", 0), "position", minimum=0)
            self.state = self.chase_state(self.pos) if self.pos > 0 else self.m["start_state"]
            self.auth0 = (self.wall, self.pos)
            self.note("start")
        elif do == "trigger":
            self.trigger(ev)
        elif do == "clock_jump":
            self.clock_jump(num(ev.get("delta_s"), "delta_s"))
        elif do == "clock_loss":
            self.clock_ok = False
            self.fault_t = self.wall
            self.lost_at = self.wall
            if self.on_clock == "safe":
                self.state = self.safe
                self.held = True
                self.metrics["time_to_safe_ms"] = 0.0
            elif self.on_clock == "hold":
                self.held = True
            self.note(f"clock lost; policy {self.on_clock}")
        elif do == "clock_return":
            self.clock_return(ev)
        elif do == "device_loss":
            name = str(ev.get("device"))
            if name not in self.m["devices"]:
                raise ValueError(f"unknown device {name!r}")
            self.down[name] = self.wall
            self.fault_t = self.wall
            timeout = self.m["devices"][name]["timeout_ms"] / 1000.0
            self.note(f"device {name} lost (detected after {timeout * 1000:g} ms)")
            if timeout <= 0:
                self.issues.append(finding("FAIL", "loss-not-detected", f"device {name} has no timeout_ms, so its loss is never detected"))
            else:
                self.pending_detect = (name, self.wall + timeout)
        elif do == "device_return":
            self.device_return(str(ev.get("device")))
        elif do == "operator":
            self.operator(str(ev.get("action")))
        elif do == "restart":
            self.fired = {}
            self.state = self.m["start_state"]
            self.running = True
            self.fault_t = self.wall
            self.note("process restarted; show state lost")
            self.reconnect_now("restart")
        else:
            raise ValueError(f"unknown event kind {do!r}")

    def settle_detection(self, until):
        pd = getattr(self, "pending_detect", None)
        if pd and pd[1] <= until and pd[0] in self.down:
            name, when = pd
            self.pending_detect = None
            save = self.wall
            self.wall = max(self.wall, when)
            if self.on_device == "safe":
                self.state = self.safe
                self.held = True
                if self.fault_t is not None and self.metrics["time_to_safe_ms"] is None:
                    self.metrics["time_to_safe_ms"] = round((when - self.fault_t) * 1000.0, 3)
            elif self.on_device == "hold":
                self.held = True
            self.note(f"loss of {name} detected; policy {self.on_device}")
            self.wall = max(save, self.wall)

    def trigger(self, ev):
        cue = self.by_id.get(str(ev.get("cue")))
        if cue is None:
            raise ValueError(f"unknown cue {ev.get('cue')!r}")
        if self.held and cue["trigger"] != "operator":
            self.log.append({"wall_s": round(self.wall, 4), "pos_s": round(self.pos, 4), "state": self.state, "event": f"trigger {cue['id']} ignored: output held"})
            return
        prior = self.fired.get(cue["id"], 0)
        if prior:
            pol = cue["retrigger"] or "restart"
            if not cue["retrigger"]:
                self.issues.append(finding("WARN", "retrigger-undeclared", f"cue {cue['id']} was re-triggered with no declared policy; the engine assumed restart"))
            if pol == "ignore":
                self.log.append({"wall_s": round(self.wall, 4), "pos_s": round(self.pos, 4), "state": self.state, "event": f"re-trigger of {cue['id']} ignored (idempotent)"})
                return
            if pol == "toggle":
                self.state = cue["from"] if cue["from"] in self.m["states"] else self.state
                self.fired[cue["id"]] = 0
                self.note(f"cue {cue['id']} toggled back")
                return
            if pol == "queue":
                self.queue.append(cue["id"])
                self.note(f"cue {cue['id']} queued")
                return
        if cue["at"] is not None:
            if self.pos < cue["at"] - self.tol_s:
                self.metrics["early"].append(cue["id"])
                pol = cue["early"]
                if not pol:
                    self.issues.append(finding("WARN", "early-undeclared", f"cue {cue['id']} was triggered {cue['at'] - self.pos:.2f} s early with no declared policy; the engine fired it"))
                if pol == "ignore":
                    self.note(f"cue {cue['id']} early trigger ignored")
                    return
                if pol == "hold":
                    self.note(f"cue {cue['id']} early trigger held until {cue['at']:g} s")
                    return
            elif self.pos > cue["at"] + cue["late_window_ms"] / 1000.0 + self.tol_s:
                self.metrics["late"].append(cue["id"])
                pol = cue["late"]
                if not pol:
                    self.issues.append(finding("WARN", "late-undeclared", f"cue {cue['id']} was triggered {self.pos - cue['at']:.2f} s late with no declared policy; the engine fired it"))
                if pol == "skip":
                    self.metrics["skipped"].append(cue["id"])
                    self.note(f"cue {cue['id']} late trigger skipped")
                    return
        self.fire(cue, str(ev.get("source", "operator")))

    def clock_jump(self, delta):
        old, new = self.pos, max(0.0, self.pos + delta)
        self.auth_jump += delta
        if delta > 0:
            passed = [c for c in self.timed if old < c["at"] <= new]
            for c in passed:
                pol = c["late"] or "skip"
                if not c["late"]:
                    self.issues.append(finding("WARN", "late-undeclared", f"timecode jump skipped cue {c['id']} with no declared late policy; the engine skipped it"))
                if pol in ("catchup", "fire"):
                    self.pos = c["at"]
                    self.fire(c, "catch-up")
                else:
                    self.metrics["skipped"].append(c["id"])
            self.pos = new
            if any((c["late"] or "skip") in ("chase", "skip") for c in passed) and self.auto:
                self.state = self.chase_state(new)
        else:
            again = [c for c in self.timed if new < c["at"] <= old]
            self.pos = new
            for c in again:
                if self.fired.get(c["id"], 0) and not c["idempotent"] and c["retrigger"] != "ignore":
                    self.issues.append(finding("FAIL", "rewind-refires-cue", f"a backward timecode jump of {-delta:g} s will fire {c['id']} again and it is not idempotent", cue=c["id"]))
                    self.metrics["duplicates"].append(c["id"])
            self.state = self.chase_state(new)
        self.note(f"timecode jump {delta:+g} s")

    def clock_return(self, ev):
        self.clock_ok = True
        spent = self.wall - getattr(self, "lost_at", self.wall)
        err = ev.get("offset_ms")
        err_s = num(err, "offset_ms") / 1000.0 if err is not None else (self.drift * spent if self.on_clock == "freerun" else 0.0)
        self.metrics["sync_error_ms"] = max(self.metrics["sync_error_ms"], abs(err_s) * 1000.0)
        if abs(err_s) > self.tol_s:
            resync = (self.m["clock"].get("resync") or "hard")
            self.issues.append(finding("WARN", "sync-error", f"after the clock returned the playhead was {abs(err_s) * 1000:.0f} ms off the authority, over the {self.tol_s * 1000:.0f} ms tolerance; resync policy {resync}"))
            self.pos += err_s if resync == "hard" else 0.0
        self.held = False if self.on_clock in ("hold", "freerun") else self.held
        if self.on_clock == "safe":
            self.held = False
            self.reconnect_now("clock")
        self.note("clock returned")

    def device_return(self, name):
        if name not in self.down:
            raise ValueError(f"device {name!r} was not down")
        self.advance_detect()
        del self.down[name]
        self.note(f"device {name} returned")
        self.reconnect_now(f"device {name}")

    def advance_detect(self):
        self.settle_detection(self.wall)

    def reconnect_now(self, why):
        authority = self.authority_pos()
        if self.reconnect == "resync-to-clock":
            self.held = False
            self.pos = authority
            self.state = self.chase_state(authority)
            self.note(f"reconnect ({why}): resynced to clock, chased to {self.state}", plan=self.recovery_plan(authority))
        elif self.reconnect == "restart-from-recovery-point":
            rp = self.recovery_point(authority)
            back = authority - (rp["at"] if rp else 0.0)
            self.pos = rp["at"] if rp else 0.0
            self.held = False
            self.state = self.chase_state(self.pos)
            self.metrics["sync_error_ms"] = max(self.metrics["sync_error_ms"], back * 1000.0)
            if self.m["clock"].get("authority") not in (None, "operator", "local") and back * 1000.0 > self.tol_s * 1000.0:
                self.issues.append(finding("WARN", "restart-out-of-sync", f"restarting from recovery point {rp['id'] if rp else 'start'} leaves the playhead {back:.1f} s behind the {self.m['clock'].get('authority')} authority; other devices are no longer aligned", behind_s=round(back, 3)))
            self.note(f"reconnect ({why}): restarted from recovery point {rp['id'] if rp else 'start'}", plan=self.recovery_plan(authority))
        else:
            self.held = True
            self.note(f"reconnect ({why}): waiting for the operator", plan=self.recovery_plan(authority))

    def operator(self, action):
        if action == "hold":
            self.held = True
        elif action == "resume":
            self.held = False
            self.state = self.chase_state(self.pos) if self.state == self.safe else self.state
        elif action == "takeover":
            self.auto = False
        elif action == "release":
            self.auto = True
            self.state = self.chase_state(self.pos)
        elif action == "reset":
            self.state = self.safe
            self.held = True
            self.fired = {}
            if self.fault_t is not None and self.metrics["time_to_safe_ms"] is None:
                self.metrics["time_to_safe_ms"] = round((self.wall - self.fault_t) * 1000.0, 3)
        elif action == "back":
            rp = self.recovery_point(max(0.0, self.pos - 1e-6))
            self.pos = rp["at"] if rp else 0.0
            self.state = self.chase_state(self.pos)
        elif action == "skip":
            nxt = next((c for c in self.timed if c["at"] > self.pos), None)
            if nxt:
                self.pos = nxt["at"]
                self.fire(nxt, "skip")
        else:
            raise ValueError(f"unknown operator action {action!r}")
        self.note(f"operator {action}")


def run_case(show, case):
    eng = Engine(show, case)
    events = sorted(case.get("events") or [], key=lambda e: (num(e.get("t"), "event.t", minimum=0)))
    end = num(case.get("duration_s", (events[-1]["t"] if events else 0) + 1), "duration_s", minimum=0)
    for ev in events:
        eng.settle_detection(ev["t"])
        eng.apply(ev)
    eng.settle_detection(end)
    eng.advance(end)
    findings = list(eng.issues)
    if eng.state not in show["states"]:
        findings.append(finding("FAIL", "unknown-final-state", f"the show ended in {eng.state!r}, which is not a declared state"))
    exp = case.get("expect") or {}
    if "final_state" in exp and exp["final_state"] != eng.state:
        findings.append(finding("FAIL", "expect-final-state", f"expected final state {exp['final_state']!r}, got {eng.state!r}"))
    if "automation" in exp and exp["automation"] != ("auto" if eng.auto else "manual"):
        findings.append(finding("FAIL", "expect-automation", f"expected automation {exp['automation']!r}, got {'auto' if eng.auto else 'manual'!r}"))
    if "held" in exp and bool(exp["held"]) != eng.held:
        findings.append(finding("FAIL", "expect-held", f"expected held={exp['held']}, got {eng.held}"))
    if not eng.auto and "automation" not in exp:
        findings.append(finding("FAIL", "stuck-in-manual", "the case ended under manual takeover with no release; automation never resumed"))
    mts = exp.get("max_time_to_safe_ms")
    if mts is not None and (eng.metrics["time_to_safe_ms"] is None or eng.metrics["time_to_safe_ms"] > float(mts)):
        findings.append(finding("FAIL", "slow-to-safe", f"time to the safe state was {eng.metrics['time_to_safe_ms']} ms against a limit of {mts} ms"))
    ms = exp.get("max_sync_error_ms")
    if ms is not None and eng.metrics["sync_error_ms"] > float(ms):
        findings.append(finding("FAIL", "expect-sync-error", f"sync error {eng.metrics['sync_error_ms']:.0f} ms exceeds {ms} ms"))
    return {"name": case.get("name", "case"), "covers": case.get("covers", []), "status": worst(findings), "final_state": eng.state,
            "final_position_s": round(eng.pos, 4), "automation": "auto" if eng.auto else "manual", "held": eng.held,
            "metrics": eng.metrics, "recovery_plan_at_end": eng.recovery_plan(eng.pos), "timeline": eng.log, "findings": findings}


def rehearse(spec, case_name=None):
    show = parse_show(spec)
    cases = [c for c in show["cases"] if isinstance(c, dict) and c.get("events") is not None]
    if case_name:
        cases = [c for c in cases if c.get("name") == case_name]
    if not cases:
        raise ValueError("no rehearsal case with events to run" + (f" named {case_name!r}" if case_name else ""))
    results = [run_case(show, c) for c in cases]
    allf = [f for r in results for f in r["findings"]]
    return {"tool": TOOL, "status": worst(allf), "show_id": show["show_id"], "show_end_s": round(show_end(show), 4), "cases": results,
            "interpretation_boundary": "This models the control logic and its stated policies. Timing, latency and failure behaviour on the real playback and display hardware still have to be rehearsed."}


def _fixture():
    from show_control_state_lint import SAMPLE
    show = dict(SAMPLE)
    show["recovery"] = dict(SAMPLE["recovery"], on_device_loss="safe", reconnect="resync-to-clock")
    show["cues"] = [dict(c) for c in SAMPLE["cues"]]
    show["cues"][0].update(late="chase", idempotent=True)
    show["cues"][1].update(late="chase", idempotent=True, retrigger="ignore")
    show["cues"][2].update(late="chase", idempotent=True)
    show["cues"].append({"id": "flash", "trigger": "operator", "at": "00:01:30:00", "to": "main", "retrigger": "restart", "early": "fire", "late": "fire", "device": "led-wall"})
    show["rehearsal_cases"] = [
        {"name": "wall unplugged at 70 s", "covers": ["device-loss"], "duration_s": 100,
         "events": [{"t": 0, "do": "start"}, {"t": 70, "do": "device_loss", "device": "led-wall"}, {"t": 80, "do": "device_return", "device": "led-wall"}],
         "expect": {"final_state": "main", "held": False, "max_time_to_safe_ms": 700}},
        {"name": "timecode jumps over main", "covers": ["clock-jump", "skipped"], "duration_s": 80,
         "events": [{"t": 0, "do": "start"}, {"t": 30, "do": "clock_jump", "delta_s": 45}], "expect": {"final_state": "main"}},
        {"name": "operator double press on a restart cue", "covers": ["duplicate"], "duration_s": 120,
         "events": [{"t": 0, "do": "start", "position": 85}, {"t": 4, "do": "trigger", "cue": "flash", "source": "operator"}, {"t": 4.2, "do": "trigger", "cue": "flash", "source": "operator"}]},
        {"name": "takeover never released", "covers": ["takeover"], "duration_s": 20, "events": [{"t": 0, "do": "start"}, {"t": 5, "do": "operator", "action": "takeover"}]},
    ]
    return show


def _self_test():
    checks = []
    spec = _fixture()
    checks.append(("the rehearsal fixture, with its cases and expectations, is valid against live-show-control.schema.json", validate(spec, "live-show-control.schema.json") == [], validate(spec, "live-show-control.schema.json")[:3]))
    rep = rehearse(spec)
    byname = {c["name"]: c for c in rep["cases"]}
    a = byname["wall unplugged at 70 s"]
    checks.append(("device loss goes safe after the 500 ms timeout then chases back to main", a["metrics"]["time_to_safe_ms"] == 500.0 and a["final_state"] == "main" and a["status"] != "FAIL", (a["metrics"]["time_to_safe_ms"], a["final_state"])))
    plan = [e for e in a["timeline"] if "plan" in e]
    checks.append(("reconnect plan names the recovery point and cues to chase", bool(plan) and plan[-1]["plan"]["recovery_point"] == "main", plan[-1]["plan"] if plan else None))
    b = byname["timecode jumps over main"]
    checks.append(("a jump over a chase cue lands in the chased state and records the skip", b["final_state"] == "main" and "main" in b["metrics"]["skipped"], (b["final_state"], b["metrics"]["skipped"])))
    c = byname["operator double press on a restart cue"]
    checks.append(("second press of a non-idempotent restart cue is a FAIL", any(f["code"] == "duplicate-effect" for f in c["findings"]), [f["code"] for f in c["findings"]]))
    d = byname["takeover never released"]
    checks.append(("takeover left on at the end is a FAIL", any(f["code"] == "stuck-in-manual" for f in d["findings"]), ""))
    one = rehearse(spec, "timecode jumps over main")
    checks.append(("--case selects one case", len(one["cases"]) == 1, ""))
    bad = _fixture()
    bad["rehearsal_cases"] = [{"name": "wall lost", "events": [{"t": 0, "do": "start"}, {"t": 10, "do": "device_loss", "device": "led-wall"}], "duration_s": 12, "expect": {"max_time_to_safe_ms": 100}}]
    rb = rehearse(bad)
    checks.append(("a detection timeout longer than the limit is a FAIL", any(f["code"] == "slow-to-safe" for f in rb["cases"][0]["findings"]), ""))
    return run_self_test(TOOL, checks)


def main():
    ap = base_parser(TOOL, PURPOSE, EPILOG)
    ap.add_argument("--case", help="run only the rehearsal case with this name")
    ns = ap.parse_args()
    if ns.self_test:
        return _self_test()
    path = input_path(ns)
    if not path:
        ap.error("provide an input JSON path or --self-test")
    spec = load_json(path)
    require_valid(spec, "live-show-control.schema.json")
    out = rehearse(spec, ns.case)
    emit(out, ns.output, ns.force, [path])
    return 1 if out["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main_wrapper(TOOL, main))

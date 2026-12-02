#!/usr/bin/env python3
"""Work out scroll-linked behaviour from real geometry and a scroll trace: scroll ranges for scrubbed animation, reveal triggers, show-and-hide chrome, continuation cues, sticky overlap and section context.

Modes: range (CSS view-timeline ranges cover, contain, entry, exit and the crossings as scroll offsets for a subject in a scroller, and the
progress reached at the top and bottom of the page), reveal (viewport-intersection triggers on a scroll trace: first entry, re-entry, cancelled
and replayed reveals, time visible but still hidden), chrome (navigation that shows on reverse scrolling, naive against thresholded), continuation
(scroll positions where an item boundary lands on the viewport edge and hides that more content follows), sticky (what a sticky bar covers and
the scroll padding that keeps focus visible) and context (windows where no heading of the current section is on screen).
"""
from __future__ import annotations

import math
import sys

from _ir_io import base_parser, emit, finding, input_path, load_json, main_wrapper, num, run_self_test, worst

TOOL = "scroll_trigger_sim"
PURPOSE = __doc__.strip().splitlines()[0]
EPILOG = """Input: {"mode": "range" | "reveal" | "chrome" | "continuation" | "sticky" | "context", ...}. Lengths are CSS px, times milliseconds.
range          {"viewport_h", "content_h", "subject_top", "subject_h", "inset_top": 0, "inset_bottom": 0, "ranges": {"name": [start_name, start_pct, end_name, end_pct]}}
reveal         {"viewport_h", "subject_top", "subject_h", "threshold": 0.25, "root_margin_bottom": 0, "trace": [{"t": ms, "y": scroll}], "anim_ms": 400, "delay_ms": 0, "once": true}
chrome         {"trace": [...], "reveal_after_px": 48, "hide_after_px": 24, "top_visible_px": 24, "persist_ms": 0, "focus_inside": false}
continuation   {"viewport_h", "items": [{"top", "h"}], "content_h", "step": 8, "min_peek_px": 16, "false_end_px": 6}
sticky         {"viewport_h", "top_bar_h": 56, "bottom_bar_h": 0, "scroll_padding_top": 0, "scroll_padding_bottom": 0, "focusables": [{"id", "top", "h"}]}
context        {"viewport_h", "sections": [{"id", "top", "h", "heading_h"}], "step": 8, "keep_context_px": 0}
Exit status: 0 no FAIL, 1 a FAIL finding, 2 invalid input."""

NAMED = ("cover", "contain", "entry", "exit", "entry-crossing", "exit-crossing")


def view_ranges(viewport_h, subject_top, subject_h, inset_top=0.0, inset_bottom=0.0):
    """Scroll offsets (scroller top edge) at the start and end of each named view-timeline range."""
    vh = viewport_h - inset_top - inset_bottom
    lead_in = subject_top - viewport_h + inset_bottom        # subject top edge meets the scrollport end edge
    trail_in = subject_top + subject_h - viewport_h + inset_bottom   # subject bottom edge meets the end edge
    lead_out = subject_top - inset_top                       # subject top edge meets the scrollport start edge
    trail_out = subject_top + subject_h - inset_top          # subject bottom edge leaves the start edge
    contain = (min(trail_in, lead_out), max(trail_in, lead_out))  # fully inside, or (for a subject taller than the scrollport) covering it
    # entry runs from the start of cover to the start of contain; exit from the end of contain to the end of cover. The crossing ranges are the
    # edge definitions: the subject's end edge crossing the scrollport's end edge, and its start edge crossing the scrollport's start edge.
    return {"cover": (lead_in, trail_out), "entry": (lead_in, contain[0]), "exit": (contain[1], trail_out), "contain": contain,
            "entry-crossing": (lead_in, trail_in), "exit-crossing": (lead_out, trail_out)}, vh


def progress_at(scroll, start, end):
    if end == start:
        return 1.0 if scroll >= end else 0.0
    return min(1.0, max(0.0, (scroll - start) / (end - start)))


def mode_range(d):
    vh, ch = num(d["viewport_h"], "viewport_h", exclusive_min=0), num(d["content_h"], "content_h", exclusive_min=0)
    top, h = num(d["subject_top"], "subject_top"), num(d["subject_h"], "subject_h", exclusive_min=0)
    it, ib = num(d.get("inset_top", 0), "inset_top", minimum=0), num(d.get("inset_bottom", 0), "inset_bottom", minimum=0)
    smax = max(0.0, ch - vh)
    rng, _ = view_ranges(vh, top, h, it, ib)
    findings, rows = [], {}
    custom = d.get("ranges") or {}
    use = {k: rng[k] for k in NAMED}
    for name, spec in custom.items():
        a, pa, b, pb = spec
        for edge in (a, b):
            if edge not in rng:
                raise ValueError(f"unknown range name {edge!r}")
        sa, ea = rng[a]
        sb, eb = rng[b]
        use[name] = (sa + (ea - sa) * pa / 100.0, sb + (eb - sb) * pb / 100.0)
    for name, (s, e) in use.items():
        row = {"start_scroll": s, "end_scroll": e, "length_px": e - s, "progress_at_page_top": progress_at(0.0, s, e), "progress_at_page_bottom": progress_at(smax, s, e)}
        if e < s:
            row["note"] = "end before start for this subject; the browser clamps the range"
        if s < 0:
            findings.append(finding("WARN", "starts-before-top", f"range {name} starts at scroll {s:.0f}, above the top of the page, so the animation is already {row['progress_at_page_top']:.0%} through on load; move the subject down or choose a later start", range=name))
        if e > smax + 1e-9:
            findings.append(finding("WARN", "cannot-complete", f"range {name} ends at scroll {e:.0f} but the page scrolls only to {smax:.0f}; the animation stops at {row['progress_at_page_bottom']:.0%}. Add {e - smax:.0f} px of runway below the content or end the range earlier", range=name, runway_px=e - smax))
        rows[name] = row
    if h > vh - it - ib:
        findings.append(finding("WARN", "subject-taller-than-scrollport", "the subject is taller than the scrollport, so contain is a range where it covers the viewport; check entry and exit instead of contain"))
    return {"mode": "range", "max_scroll": smax, "ranges": rows, "findings": findings,
            "css": "animation-timeline: view(); animation-range: entry 0% entry 100%;  /* the browser computes these offsets; this tool shows which of them the page can reach */"}


def _visible_ratio(y, vh, top, h, margin_bottom=0.0):
    lo, hi = y, y + vh + margin_bottom
    overlap = max(0.0, min(top + h, hi) - max(top, lo))
    return overlap / h


def mode_reveal(d):
    vh = num(d["viewport_h"], "viewport_h", exclusive_min=0)
    top, h = num(d["subject_top"], "subject_top"), num(d["subject_h"], "subject_h", exclusive_min=0)
    thr = num(d.get("threshold", 0.25), "threshold", minimum=0, maximum=1)
    mb = num(d.get("root_margin_bottom", 0), "root_margin_bottom")
    anim = num(d.get("anim_ms", 400), "anim_ms", minimum=0)
    delay = num(d.get("delay_ms", 0), "delay_ms", minimum=0)
    once = bool(d.get("once", True))
    trace = sorted(((num(p["t"], "trace.t"), num(p["y"], "trace.y")) for p in d["trace"]))
    inside, started, revealed_once = False, None, False
    events, hidden_visible_ms, cancelled, starts = [], 0.0, 0, 0
    prev_t = trace[0][0]
    for t, y in trace:
        ratio = _visible_ratio(y, vh, top, h, mb)
        # time the subject is on screen (at least 10 percent) but the reveal has not finished
        if started is not None and t - started < delay + anim and ratio >= 0.1:
            hidden_visible_ms += t - prev_t
        elif started is None and not revealed_once and ratio >= 0.1:
            hidden_visible_ms += t - prev_t
        prev_t = t
        now_in = ratio >= thr if thr > 0 else ratio > 0
        if now_in and not inside:
            inside = True
            if not (once and revealed_once):
                started = t
                starts += 1
                events.append({"t": t, "event": "reveal-start", "ratio": round(ratio, 3)})
                revealed_once = True
        elif not now_in and inside:
            inside = False
            if started is not None and t - started < delay + anim:
                cancelled += 1
                events.append({"t": t, "event": "left-before-finished", "elapsed_ms": t - started})
            else:
                events.append({"t": t, "event": "exit", "ratio": round(ratio, 3)})
            if not once:
                started = None
    findings = []
    if cancelled:
        findings.append(finding("WARN", "reveal-cancelled", f"the subject left view before its reveal finished {cancelled} time(s); decide whether to finish, reverse or snap it, and never leave it half revealed"))
    if starts > 2 and not once:
        findings.append(finding("WARN", "reveal-replays", f"the reveal restarted {starts} times on this trace; replay only on a deliberate re-entry (after leaving by more than a viewport) or reveal once"))
    if hidden_visible_ms > 300:
        findings.append(finding("WARN", "content-hidden-while-visible", f"the subject was at least 10 percent on screen for {hidden_visible_ms:.0f} ms while still hidden or mid-reveal; start earlier (a lower threshold or a positive margin), shorten the reveal, or keep text readable throughout", hidden_visible_ms=hidden_visible_ms))
    return {"mode": "reveal", "reveals_started": starts, "cancelled": cancelled, "hidden_while_visible_ms": hidden_visible_ms, "events": events[:200], "findings": findings,
            "note": "Visibility starts a clock; it does not drive the frames. Content must stay available when the trigger or the animation cannot run."}


def mode_chrome(d):
    trace = sorted(((num(p["t"], "trace.t"), num(p["y"], "trace.y")) for p in d["trace"]))
    reveal = num(d.get("reveal_after_px", 48), "reveal_after_px", minimum=0)
    hide = num(d.get("hide_after_px", 24), "hide_after_px", minimum=0)
    top_px = num(d.get("top_visible_px", 24), "top_visible_px", minimum=0)
    persist = num(d.get("persist_ms", 0), "persist_ms", minimum=0)
    focus_in = bool(d.get("focus_inside", False))
    naive, naive_t = True, 0
    state, tog, last_toggle, anchor = True, 0, -1e18, trace[0][1]
    direction, run, log = 0, 0.0, []
    prev_y = trace[0][1]
    naive_dir = 0
    for t, y in trace[1:]:
        dy = y - prev_y
        prev_y = y
        if dy == 0:
            continue
        sgn = 1 if dy > 0 else -1
        # naive: show whenever the last movement was upward
        want_naive = sgn < 0 or y <= top_px
        if want_naive != naive:
            naive, naive_t = want_naive, naive_t + 1
        if sgn != direction:
            direction, run = sgn, 0.0
        run += abs(dy)
        target = state
        if y <= top_px:
            target = True
        elif direction < 0 and run >= reveal:
            target = True
        elif direction > 0 and run >= hide and not focus_in:
            target = False
        if target != state and t - last_toggle >= persist:
            state, tog, last_toggle = target, tog + 1, t
            log.append({"t": t, "visible": state, "scroll_y": y})
    span = max(1.0, (trace[-1][0] - trace[0][0]) / 1000.0)
    findings = []
    if naive_t > 2 * max(tog, 1) and naive_t - tog >= 3:
        findings.append(finding("PASS", "thresholds-help", f"thresholds cut the toggles from {naive_t} (any reversal) to {tog}"))
    if tog / span > 1.0:
        findings.append(finding("WARN", "chrome-chatter", f"the navigation toggles {tog / span:.1f} times a second; raise the reveal distance or add persistence"))
    if focus_in:
        findings.append(finding("PASS", "focus-protected", "the navigation stays while focus is inside it"))
    findings = [f for f in findings if f["status"] != "PASS"] + [f for f in findings if f["status"] == "PASS"]
    return {"mode": "chrome", "toggles": tog, "toggles_if_any_reversal": naive_t, "toggles_per_second": tog / span, "log": log[:200], "findings": [f for f in findings if f["status"] != "PASS"],
            "info": [f["message"] for f in findings if f["status"] == "PASS"], "note": "Keep an always-reachable way back to the navigation (a persistent control or the top of the page) for people who do not scroll upward."}


def mode_continuation(d):
    vh = num(d["viewport_h"], "viewport_h", exclusive_min=0)
    items = sorted(((num(i["top"], "items.top"), num(i["h"], "items.h", exclusive_min=0)) for i in d["items"]))
    ch = num(d.get("content_h", items[-1][0] + items[-1][1]), "content_h", exclusive_min=0)
    step = num(d.get("step", 8), "step", exclusive_min=0)
    peek = num(d.get("min_peek_px", 16), "min_peek_px", minimum=0)
    fe = num(d.get("false_end_px", 6), "false_end_px", minimum=0)
    smax = max(0.0, ch - vh)
    bad, y = [], 0.0
    while y <= smax + 1e-9:
        edge = y + vh
        more = edge < ch - 1e-9
        cut = [(t, h) for t, h in items if t < edge < t + h]
        shown_peek = 0.0
        if cut:
            t, h = cut[0]
            shown_peek = min(edge - t, t + h - edge)
        gap_edge = not cut and any(abs(edge - (t + h)) <= fe or abs(edge - t) <= fe for t, h in items)
        if more and (gap_edge or (cut and shown_peek < peek and (edge - cut[0][0]) < peek)):
            bad.append(y)
        y += step
    runs = []
    for v in bad:
        if runs and v - runs[-1][1] <= step + 1e-9:
            runs[-1][1] = v
        else:
            runs.append([v, v])
    findings = []
    if runs:
        findings.append(finding("WARN", "false-end", f"at {len(runs)} scroll range(s) a gap or item edge lands on the viewport edge and the content looks finished although more follows; change the spacing or item heights so a visible part of the next item always shows, or add an explicit continuation cue",
                                ranges=[[round(a), round(b)] for a, b in runs[:20]]))
    return {"mode": "continuation", "max_scroll": smax, "false_end_ranges": [[a, b] for a, b in runs], "findings": findings,
            "note": "At the true end the cue must go away; a cue that stays promises content that is not there."}


def mode_sticky(d):
    vh = num(d["viewport_h"], "viewport_h", exclusive_min=0)
    tb, bb = num(d.get("top_bar_h", 0), "top_bar_h", minimum=0), num(d.get("bottom_bar_h", 0), "bottom_bar_h", minimum=0)
    sp_t, sp_b = num(d.get("scroll_padding_top", 0), "scroll_padding_top", minimum=0), num(d.get("scroll_padding_bottom", 0), "scroll_padding_bottom", minimum=0)
    rows, findings = [], []
    for f in d.get("focusables") or []:
        top, h = num(f["top"], "focusables.top"), num(f["h"], "focusables.h", exclusive_min=0)
        # browser "nearest" alignment: move the least needed to bring the element into the scrollport inset by scroll padding
        cases = {}
        for label, y in (("scrolled-down-to-it", top + h + sp_b - vh), ("scrolled-up-to-it", top - sp_t)):
            y = max(0.0, y)
            on_top = top - y        # element top relative to viewport top
            hidden_top = max(0.0, tb - on_top)
            hidden_bottom = max(0.0, (on_top + h) - (vh - bb))
            cases[label] = {"scroll_y": y, "hidden_by_top_bar_px": min(h, hidden_top), "hidden_by_bottom_bar_px": min(h, hidden_bottom)}
        worst_h = max(max(c["hidden_by_top_bar_px"], c["hidden_by_bottom_bar_px"]) for c in cases.values())
        rows.append({"id": str(f.get("id")), "cases": cases, "hidden_px": worst_h})
        if worst_h > 0:
            findings.append(finding("FAIL" if worst_h >= h else "WARN", "focus-obscured", f"{f.get('id')} is {'fully' if worst_h >= h else 'partly'} covered by a sticky bar when focus brings it to the edge; set scroll-padding-top to at least {tb:g} px and scroll-padding-bottom to at least {bb:g} px", id=str(f.get("id")), hidden_px=worst_h))
    cover = (tb + bb) / vh
    if cover > 0.25:
        findings.append(finding("WARN", "bars-cover-viewport", f"sticky bars take {cover:.0%} of the viewport height; on short or zoomed screens they leave little room for content"))
    return {"mode": "sticky", "viewport_covered_by_bars": cover, "focusables": rows, "recommended_scroll_padding": {"top": tb, "bottom": bb}, "findings": findings}


def mode_context(d):
    vh = num(d["viewport_h"], "viewport_h", exclusive_min=0)
    secs = [(str(s["id"]), num(s["top"], "sections.top"), num(s["h"], "sections.h", exclusive_min=0), num(s.get("heading_h", 0), "heading_h", minimum=0)) for s in d["sections"]]
    ch = max(t + h for _, t, h, _ in secs)
    step = num(d.get("step", 8), "step", exclusive_min=0)
    keep = num(d.get("keep_context_px", 0), "keep_context_px", minimum=0)
    smax = max(0.0, ch - vh)
    bad, y = [], 0.0
    while y <= smax + 1e-9:
        # the section filling the middle of the viewport is "current"
        mid = y + vh / 2.0
        cur = next(((i, t, h, hh) for i, t, h, hh in secs if t <= mid < t + h), None)
        if cur:
            i, t, h, hh = cur
            heading_visible = (t >= y - 1e-9 and t + hh <= y + vh) or keep >= hh
            if not heading_visible:
                bad.append((y, i))
        y += step
    runs = []
    for v, i in bad:
        if runs and runs[-1]["section"] == i and v - runs[-1]["to"] <= step + 1e-9:
            runs[-1]["to"] = v
        else:
            runs.append({"section": i, "from": v, "to": v})
    findings = []
    if runs:
        longest = max(runs, key=lambda r: r["to"] - r["from"])
        findings.append(finding("WARN", "context-lost", f"in {len(runs)} scroll range(s) the current section's heading is off screen (longest: {longest['section']}, {longest['to'] - longest['from']:.0f} px of scrolling); add a sticky section label, a running header or a local cue", ranges=runs[:20]))
    return {"mode": "context", "max_scroll": smax, "windows_without_heading": runs, "findings": findings}


MODES = {"range": mode_range, "reveal": mode_reveal, "chrome": mode_chrome, "continuation": mode_continuation, "sticky": mode_sticky, "context": mode_context}


def analyse(spec, mode=None):
    mode = mode or spec.get("mode")
    if mode not in MODES:
        raise ValueError("mode must be one of " + ", ".join(MODES))
    res = MODES[mode](spec)
    return {"tool": TOOL, "status": worst(res["findings"]), **res}


def _self_test():
    checks = []
    r = view_ranges(800, 1000, 400)[0]
    checks.append(("cover runs from top-at-bottom-edge to bottom-leaving-top-edge", r["cover"] == (200.0, 1400.0), r["cover"]))
    checks.append(("entry ends when the subject's bottom meets the viewport bottom; exit starts when its top meets the viewport top", r["entry"] == (200.0, 600.0) and r["exit"] == (1000.0, 1400.0), (r["entry"], r["exit"])))
    checks.append(("contain is the span where the subject is fully inside", r["contain"] == (600.0, 1000.0), r["contain"]))
    tall = view_ranges(800, 1000, 1200)[0]
    checks.append(("for a subject taller than the viewport, entry ends where contain starts and exit starts where contain ends", tall["contain"] == (1000.0, 1400.0) and tall["entry"] == (200.0, 1000.0) and tall["exit"] == (1400.0, 2200.0), (tall["entry"], tall["contain"], tall["exit"])))
    checks.append(("the crossing ranges keep the edge definitions for a tall subject", tall["entry-crossing"] == (200.0, 1400.0) and tall["exit-crossing"] == (1000.0, 2200.0), ""))
    a = analyse({"mode": "range", "viewport_h": 800, "content_h": 1500, "subject_top": 1000, "subject_h": 400})
    codes = {f["code"] for f in a["findings"]}
    checks.append(("a page that scrolls to 700 cannot finish cover (ends at 1400)", "cannot-complete" in codes and abs(a["ranges"]["cover"]["progress_at_page_bottom"] - 500 / 1200) < 1e-9, sorted(codes)))
    top = analyse({"mode": "range", "viewport_h": 800, "content_h": 3000, "subject_top": 100, "subject_h": 300})
    checks.append(("a subject in the first viewport starts before the top of the page", any(f["code"] == "starts-before-top" for f in top["findings"]), ""))
    fast = [{"t": i * 16, "y": i * 60} for i in range(60)]
    rv = analyse({"mode": "reveal", "viewport_h": 800, "subject_top": 600, "subject_h": 200, "threshold": 0.5, "anim_ms": 600, "trace": fast, "once": False})
    checks.append(("a fast scroll past a 600 ms reveal is cancelled and leaves the content hidden while visible", rv["cancelled"] >= 1 and rv["hidden_while_visible_ms"] > 100, (rv["cancelled"], rv["hidden_while_visible_ms"])))
    wiggle = [{"t": i * 16, "y": 500 + (20 if (i // 3) % 2 else 0) + i * 2} for i in range(120)]
    ch = analyse({"mode": "chrome", "trace": wiggle, "reveal_after_px": 48, "hide_after_px": 24})
    checks.append(("thresholds reduce toggling on a wiggling scroll", ch["toggles"] < ch["toggles_if_any_reversal"], (ch["toggles"], ch["toggles_if_any_reversal"])))
    items = [{"top": i * 100, "h": 92} for i in range(20)]
    co = analyse({"mode": "continuation", "viewport_h": 500, "items": items, "content_h": 2000, "step": 4})
    checks.append(("an 8 px gap landing on the viewport edge creates false-end ranges", bool(co["false_end_ranges"]), co["false_end_ranges"][:2]))
    st = analyse({"mode": "sticky", "viewport_h": 700, "top_bar_h": 56, "focusables": [{"id": "x", "top": 900, "h": 40}]})
    checks.append(("focus scrolled to the top edge is covered by a 56 px bar without scroll padding", st["status"] == "FAIL" and st["recommended_scroll_padding"]["top"] == 56, st["focusables"][0]["hidden_px"]))
    fixed = analyse({"mode": "sticky", "viewport_h": 700, "top_bar_h": 56, "scroll_padding_top": 56, "focusables": [{"id": "x", "top": 900, "h": 40}]})
    checks.append(("scroll padding equal to the bar removes the overlap", fixed["status"] == "PASS", fixed["focusables"][0]["hidden_px"]))
    cx = analyse({"mode": "context", "viewport_h": 600, "sections": [{"id": "A", "top": 0, "h": 1500, "heading_h": 60}, {"id": "B", "top": 1500, "h": 1000, "heading_h": 60}], "step": 10})
    checks.append(("a 1500 px section loses its heading while scrolling", bool(cx["windows_without_heading"]), cx["windows_without_heading"][:1]))
    return run_self_test(TOOL, checks)


def main():
    ap = base_parser(TOOL, PURPOSE, EPILOG)
    ap.add_argument("--mode", choices=list(MODES), help="overrides the mode in the input file")
    ns = ap.parse_args()
    if ns.self_test:
        return _self_test()
    path = input_path(ns)
    if not path:
        ap.error("provide an input JSON path or --self-test")
    out = analyse(load_json(path), ns.mode)
    emit(out, ns.output, ns.force, [path])
    return 1 if out["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main_wrapper(TOOL, main))

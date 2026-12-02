#!/usr/bin/env python3
"""Build lower-motion equivalents of a motion spec, compare them with the original, time readable text, mirror
direction-sensitive motion for right-to-left layouts, and write the picture element that serves a still to viewers
who ask for reduced motion.

A motion spec is JSON: {"duration_ms": 2400, "canvas_width": 1280, "tracks": [{"id": "hero-x", "property": "translateX",
"role": "state", "keyframes": [{"t": 0, "value": 0}, {"t": 600, "value": -320, "easing": "ease-out"}]}]}.
role is "state" (carries meaning; its end state must survive), "feedback", or "decorative" (can be stopped).
repeat: "loop" marks a track that repeats; essential: true protects a track from being stopped.

reduce       one reduced variant per --strategy, applied to spatial, scale, rotation and parallax tracks:
               attenuate  scale each change toward the first value by --factor (default 0.2), keeping the end-state relation
               crossfade  replace travel with an opacity change between the same states, so the new state fades in at its place
               cut        jump to the end state at the first keyframe time
               adaptive   (default) choose per track: decorative or looping tracks stop at their rest value; travel over
                          --travel-limit (default 120 units) or scale over --scale-limit (default 0.25) is cross-faded; the
                          rest is attenuated; tracks that carry no travel pass through
compare      sample both specs and report per track path length, peak velocity, peak acceleration and moving time, the share of
             motion removed per class, motion that remains, and whether every state or feedback track still ends where it did
readability  schedule enter, stable and exit times for text items from their length (hold = max(min-hold, base + chars / cps)),
             in seconds and again in ms with the text, so caption_text_timing.py text can check the schedule file as written
directionality  mirror a spec authored left-to-right for a right-to-left layout (or the reverse): anchor positions mirror about
             the canvas, offsets and skews negate, rotations flip only when marked semantic_direction, tracks with
             mirror: false keep their orientation, and staggers run in reading order
snippet      write <picture><source media="(prefers-reduced-motion: reduce)"> markup for an animated image, with alt text checked
Usage:
  inclusive_motion_builder.py reduce --input motion.json --output reduced.json [--strategy adaptive|attenuate|crossfade|cut] [--factor 0.2] [--force]
  inclusive_motion_builder.py compare --input motion.json --reduced reduced.json [--hz 60] [--output r.json [--force]]
  inclusive_motion_builder.py readability --input items.json --output schedule.json [--chars-per-second 15] [--min-hold 0.8] [--base 0.4] [--force]
  inclusive_motion_builder.py directionality --input motion.json --direction rtl|ltr --width 1280 --output mirrored.json [--force]
  inclusive_motion_builder.py snippet --animated a.gif --static a.png --alt "..." [--link URL] [--width 100%] [--output snippet.html [--force]]
  inclusive_motion_builder.py --self-test
Writes only to --output and refuses to overwrite it without --force or to overwrite an input. Exit codes: 0 PASS or WARN,
1 FAIL (compare finds a lost end state, or the snippet has unusable alt text), 2 invalid input or refused overwrite.
"""
from __future__ import annotations

import argparse
import copy
import html
import json
import math
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _access_io import emit_json, finding, finite, load_json, overall, write_text  # noqa: E402
from _schema_check import require_valid  # noqa: E402

def load_spec(path):
    data = load_json(path)
    require_valid(data, "motion-spec.schema.json")
    return data


SPATIAL = {"x", "y", "z", "translatex", "translatey", "translatez", "camerax", "cameray", "cameraz", "parallax", "parallaxx", "parallaxy", "left", "top", "offset"}
SCALE = {"scale", "scalex", "scaley", "zoom"}
ROTATION = {"rotation", "rotate", "rotatex", "rotatey", "rotatez", "tilt", "roll"}
ABSOLUTE_X = {"x", "left", "anchorx", "camerax"}
OFFSET_X = {"translatex", "parallaxx", "offsetx", "skewx", "rotatey"}


def kind(prop):
    p = str(prop).lower()
    if p in SPATIAL or p.startswith("parallax"):
        return "spatial"
    if p in SCALE:
        return "scale"
    if p in ROTATION:
        return "rotation"
    return "other"


# ---------------------------------------------------------------- easing and sampling

def _bezier(x1, y1, x2, y2):
    def sample(t, a, b):
        return 3 * (1 - t) ** 2 * t * a + 3 * (1 - t) * t ** 2 * b + t ** 3

    def ease(x):
        if x <= 0:
            return 0.0
        if x >= 1:
            return 1.0
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mid = (lo + hi) / 2
            if sample(mid, x1, x2) < x:
                lo = mid
            else:
                hi = mid
        return sample((lo + hi) / 2, y1, y2)
    return ease


NAMED = {"linear": (0, 0, 1, 1), "ease": (0.25, 0.1, 0.25, 1), "ease-in": (0.42, 0, 1, 1), "ease-out": (0, 0, 0.58, 1), "ease-in-out": (0.42, 0, 0.58, 1)}


def easing_function(name):
    name = (name or "linear").strip().lower()
    if name in NAMED:
        return _bezier(*NAMED[name])
    if name in ("step-end", "hold"):
        return lambda x: 1.0 if x >= 1 else 0.0
    if name == "step-start":
        return lambda x: 1.0 if x > 0 else 0.0
    m = re.fullmatch(r"cubic-bezier\(\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*,\s*([-\d.]+)\s*\)", name)
    if m:
        a, b, c, d = (float(v) for v in m.groups())
        if not (0 <= a <= 1 and 0 <= c <= 1):
            raise ValueError("cubic-bezier x values must be between 0 and 1")
        return _bezier(a, b, c, d)
    raise ValueError(f"unknown easing {name!r}")


def value_at(track, t):
    frames = sorted(track["keyframes"], key=lambda k: k["t"])
    if t <= frames[0]["t"]:
        return float(frames[0]["value"])
    if t >= frames[-1]["t"]:
        return float(frames[-1]["value"])
    for a, b in zip(frames, frames[1:]):
        if a["t"] <= t <= b["t"]:
            span = b["t"] - a["t"]
            f = easing_function(b.get("easing", a.get("easing")))((t - a["t"]) / span) if span > 0 else 1.0
            return float(a["value"]) + (float(b["value"]) - float(a["value"])) * f
    return float(frames[-1]["value"])


def _validate(spec):
    if not isinstance(spec, dict) or not isinstance(spec.get("tracks"), list):
        raise ValueError("the spec needs a 'tracks' array")
    seen = set()
    for i, tr in enumerate(spec["tracks"]):
        for key in ("id", "property", "keyframes"):
            if key not in tr:
                raise ValueError(f"tracks[{i}] needs '{key}'")
        if tr["id"] in seen:
            raise ValueError(f"duplicate track id {tr['id']!r}")
        seen.add(tr["id"])
        if not tr["keyframes"]:
            raise ValueError(f"track {tr['id']} has no keyframes")
        for j, k in enumerate(tr["keyframes"]):
            finite(k.get("t"), f"tracks[{i}].keyframes[{j}].t", 0)
            finite(k.get("value"), f"tracks[{i}].keyframes[{j}].value")


# ---------------------------------------------------------------- reduce

def reduce_spec(spec, strategy="adaptive", factor=0.2, travel_limit=120.0, scale_limit=0.25):
    _validate(spec)
    out = copy.deepcopy(spec)
    tracks, notes = [], []
    for tr in out["tracks"]:
        k = kind(tr["property"])
        frames = sorted(tr["keyframes"], key=lambda f: f["t"])
        values = [float(f["value"]) for f in frames]
        base, end = values[0], values[-1]
        swing = max(values) - min(values)
        role = tr.get("role", "state")
        loops = tr.get("repeat") == "loop"
        how = None
        if k == "other" and not (loops and role == "decorative"):
            tracks.append(tr)
            continue
        if (role == "decorative" or loops) and not tr.get("essential") and strategy in ("adaptive", "cut"):
            how = "stop"
        elif strategy == "adaptive":
            if k == "spatial":
                how = "crossfade" if swing >= travel_limit else "attenuate"
            elif k == "scale":
                how = "crossfade" if swing >= scale_limit else "attenuate"
            elif k == "rotation":
                how = "cut" if swing >= 90 else "attenuate"
            else:
                how = "attenuate"
        else:
            how = strategy
        if how == "stop":
            tr["keyframes"] = [{"t": frames[0]["t"], "value": base}]
            tr.pop("repeat", None)
            notes.append({"track": tr["id"], "action": "stopped at its rest value", "reason": "decorative or looping"})
        elif how == "crossfade":
            opacity = {"id": tr["id"] + "-reduced-fade", "property": "opacity", "role": role, "derived_from": tr["property"],
                       "keyframes": [{"t": frames[0]["t"], "value": 0.0}, {"t": frames[0]["t"] + min(200, max(100, (frames[-1]["t"] - frames[0]["t"]) / 3.0)), "value": 1.0, "easing": "linear"}],
                       "note": f"the element appears at its end state ({end}) and fades in"}
            tr["keyframes"] = [{"t": frames[0]["t"], "value": end}]
            tr["reduced_from"] = {"strategy": "crossfade", "original_swing": swing}
            tracks.append(tr)
            tracks.append(opacity)
            notes.append({"track": tr["id"], "action": "cross-fade at the destination", "original_swing": swing})
            continue
        elif how == "cut":
            tr["keyframes"] = [{"t": frames[0]["t"], "value": end}]
            tr["reduced_from"] = {"strategy": "cut", "original_swing": swing}
            notes.append({"track": tr["id"], "action": "cut to the end state", "original_swing": swing})
        elif how == "attenuate":
            tr["keyframes"] = [{**f, "value": base + (float(f["value"]) - base) * factor} for f in frames]
            tr["reduced_from"] = {"strategy": "attenuate", "factor": factor, "original_end": end}
            notes.append({"track": tr["id"], "action": f"changes scaled to {factor:g} of their size", "original_swing": swing,
                          "note": "the end state moves by the same factor: an essential position or size needs crossfade or cut instead" if end != base else ""})
        else:
            raise ValueError(f"unknown strategy {how!r}")
        tracks.append(tr)
    out["tracks"] = tracks
    out["motion_variant"] = "reduced"
    out["reduction_notes"] = notes
    return out


# ---------------------------------------------------------------- compare

def _metrics(spec, hz):
    duration = float(spec.get("duration_ms") or max((max(k["t"] for k in tr["keyframes"]) for tr in spec["tracks"]), default=0))
    step = 1000.0 / hz
    times = [i * step for i in range(int(duration / step) + 1)]
    result = {}
    for tr in spec["tracks"]:
        v = [value_at(tr, t) for t in times]
        d = [abs(b - a) for a, b in zip(v, v[1:])]
        speed = [x / (step / 1000.0) for x in d]
        accel = [abs(b - a) / (step / 1000.0) for a, b in zip(speed, speed[1:])]
        result[tr["id"]] = {"property": tr["property"], "kind": kind(tr["property"]), "role": tr.get("role", "state"), "path_length": sum(d),
                            "peak_velocity_per_s": max(speed, default=0.0), "peak_acceleration_per_s2": max(accel, default=0.0),
                            "moving_ms": sum(step for x in d if x > 1e-9), "end": v[-1], "loops": tr.get("repeat") == "loop"}
    return result


def compare_specs(full, reduced, hz=60.0, tolerance=1e-6):
    _validate(full)
    _validate(reduced)
    a, b = _metrics(full, hz), _metrics(reduced, hz)
    findings, rows = [], []
    for tid, m in a.items():
        mr = b.get(tid)
        derived = [k for k, v in b.items() if k.startswith(tid + "-reduced")]
        row = {"track": tid, "kind": m["kind"], "role": m["role"], "full": {k: round(m[k], 4) for k in ("path_length", "peak_velocity_per_s", "peak_acceleration_per_s2", "moving_ms")}}
        if mr is None:
            row["reduced"] = None
            if m["role"] != "decorative":
                findings.append(finding("FAIL", "track-removed", f"{tid} ({m['role']}) is missing from the reduced spec; state and feedback tracks must remain, even as a cut", track=tid))
        else:
            row["reduced"] = {k: round(mr[k], 4) for k in ("path_length", "peak_velocity_per_s", "peak_acceleration_per_s2", "moving_ms")}
            if m["path_length"] > 0:
                row["path_length_removed_pct"] = round(100 * (1 - mr["path_length"] / m["path_length"]), 1)
            if m["peak_velocity_per_s"] > 0:
                row["peak_velocity_removed_pct"] = round(100 * (1 - mr["peak_velocity_per_s"] / m["peak_velocity_per_s"]), 1)
            if m["role"] != "decorative" and not m["loops"] and abs(mr["end"] - m["end"]) > max(tolerance, abs(m["end"]) * 1e-6):
                findings.append(finding("FAIL", "end-state-changed", f"{tid} ends at {mr['end']:g} instead of {m['end']:g}; the reduced version loses the state it should show",
                                        track=tid, full_end=m["end"], reduced_end=mr["end"]))
            if mr["loops"] and m["role"] == "decorative":
                findings.append(finding("WARN", "loop-remains", f"{tid} still loops in the reduced spec", track=tid))
            if mr["kind"] in ("spatial", "scale", "rotation") and m["kind"] == mr["kind"] and mr["peak_velocity_per_s"] >= 0.8 * m["peak_velocity_per_s"] > 0:
                findings.append(finding("WARN", "motion-barely-reduced", f"{tid}: peak velocity is still {100 * mr['peak_velocity_per_s'] / m['peak_velocity_per_s']:.0f}% of the original",
                                        track=tid))
        rows.append(row)
    by_kind = {}
    for kd in ("spatial", "scale", "rotation", "other"):
        pf = sum(m["path_length"] for m in a.values() if m["kind"] == kd)
        pr = sum(m["path_length"] for m in b.values() if m["kind"] == kd and not m["property"].startswith("opacity"))
        by_kind[kd] = {"full_path_length": round(pf, 3), "reduced_path_length": round(pr, 3),
                       "removed_pct": round(100 * (1 - pr / pf), 1) if pf > 0 else None}
    extra = [k for k in b if k not in a]
    return {"tool": "inclusive_motion_builder", "mode": "compare", "sample_hz": hz, "tracks": rows, "by_kind": by_kind, "added_in_reduced": extra,
            "findings": findings, "status": overall(findings),
            "notes": ["motion is compared as property change over time; it does not show how the result looks or reads",
                      "path length is in the property's own units: compare like with like"]}


# ---------------------------------------------------------------- readability

def readability(items, start=0.0, cps=15.0, min_hold=0.8, base=0.4, enter=0.2, exit_=0.15, gap=0.1):
    out, t = [], start
    for i, it in enumerate(items):
        text = str(it.get("text", ""))
        chars = max(1, len(re.sub(r"\s+", " ", text).strip()))
        hold = max(min_hold, base + chars / cps)
        e, x = float(it.get("enter", enter)), float(it.get("exit", exit_))
        row = {"id": it.get("id", f"item-{i}"), "text": text, "chars": chars, "enter": round(t, 4), "stable_start": round(t + e, 4),
               "stable_end": round(t + e + hold, 4), "exit_end": round(t + e + hold + x, 4), "hold_s": round(hold, 4)}
        # the same times in ms, under the names caption_text_timing.py text reads, so the schedule can be checked as written
        row.update({"enter_ms": round(row["enter"] * 1000, 1), "stable_start_ms": round(row["stable_start"] * 1000, 1),
                    "stable_end_ms": round(row["stable_end"] * 1000, 1), "exit_ms": round(row["exit_end"] * 1000, 1)})
        out.append(row)
        t += e + hold + x + gap
    return {"items": out, "duration": round(t - start - gap, 4) if out else 0.0, "model": {"cps": cps, "min_hold": min_hold, "base": base}}


# ---------------------------------------------------------------- directionality

def mirror_spec(spec, direction, width):
    _validate(spec)
    authored = spec.get("authored_direction", "ltr")
    out = copy.deepcopy(spec)
    out["direction"] = direction
    if direction == authored:
        out["mirror_notes"] = ["target direction equals the authored direction; nothing mirrored"]
        return out
    notes = []
    stagger_groups = {}
    for tr in out["tracks"]:
        p = str(tr["property"]).lower()
        if tr.get("mirror", True) is False:
            notes.append({"track": tr["id"], "action": "kept (mirror: false)"})
            continue
        if p in ABSOLUTE_X:
            size = float(tr.get("element_width", 0.0))
            for k in tr["keyframes"]:
                k["value"] = width - float(k["value"]) - size
            notes.append({"track": tr["id"], "action": "anchor mirrored about the canvas" + (f" with element_width {size:g}" if size else "")})
        elif p in OFFSET_X or p.startswith("skew"):
            for k in tr["keyframes"]:
                k["value"] = -float(k["value"])
            notes.append({"track": tr["id"], "action": "offset negated"})
        elif p in ROTATION and tr.get("semantic_direction"):
            for k in tr["keyframes"]:
                k["value"] = -float(k["value"])
            notes.append({"track": tr["id"], "action": "rotation flipped (semantic direction)"})
        if tr.get("stagger"):
            stagger_groups.setdefault(tr["stagger"].get("group", "_"), []).append(tr)
    for group, members in stagger_groups.items():
        count = max(int(m["stagger"].get("count", len(members))) for m in members)
        for m in members:
            s = m["stagger"]
            old = int(s["index"])
            new = count - 1 - old
            shift = (new - old) * float(s.get("step_ms", 0.0))
            for k in m["keyframes"]:
                k["t"] = max(0.0, float(k["t"]) + shift)
            s["index"] = new
            notes.append({"track": m["id"], "action": f"stagger index {old} -> {new} (reading order), times shifted {shift:+g} ms"})
    out["mirror_notes"] = notes
    out["authored_direction"] = direction
    return out


# ---------------------------------------------------------------- snippet

BAD_ALT_START = re.compile(r"^\s*(image|picture|photo|graphic|animation|gif|icon)\s+(of|showing)\b", re.I)


def build_snippet(animated, static, alt, link=None, width="100%", decorative=False, check_files=True, link_label=None):
    findings = []
    if not decorative:
        text = (alt or "").strip()
        if not text:
            findings.append(finding("FAIL", "alt-missing", "the image needs alt text that carries its subject, action and result (or the link's destination); use --decorative only for decoration"))
        else:
            if re.search(r"\.(gif|png|webp|jpe?g|svg|apng)$", text, re.I) or "/" in text or "\\" in text:
                findings.append(finding("FAIL", "alt-is-a-filename", "the alt text looks like a file name or path"))
            if BAD_ALT_START.match(text):
                findings.append(finding("WARN", "alt-starts-with-image-of", "screen readers already say it is an image; start with the subject"))
            if len(text) > 150:
                findings.append(finding("WARN", "alt-long", f"{len(text)} characters; put the detail in adjacent text and keep the alt text to the essential subject, action and result"))
            if link and not re.search(r"\b(open|view|read|see|go|visit|download|install|learn|get|start|check|run|try|browse|launch)\b", text, re.I):
                findings.append(finding("WARN", "alt-for-link-names-no-action", "the image is a link: the alt text should say where it goes or what it does, not only what it shows"))
    elif alt:
        findings.append(finding("WARN", "decorative-with-alt", "a decorative image takes empty alt text; the supplied alt text is ignored"))
    if check_files:
        for label, path in (("animated", animated), ("static", static)):
            if not Path(path).exists():
                findings.append(finding("WARN", f"{label}-file-missing", f"{path} does not exist relative to where this runs; check the paths in the snippet match the delivered files"))
        try:
            from PIL import Image
            if Path(animated).exists() and Path(static).exists():
                with Image.open(animated) as a, Image.open(static) as s:
                    if abs(a.width / a.height - s.width / s.height) > 0.02:
                        findings.append(finding("WARN", "aspect-differs", f"animated {a.size} and static {s.size} have different shapes; the page will jump when preferences change"))
                    if getattr(a, "n_frames", 1) > 1 and getattr(s, "n_frames", 1) > 1:
                        findings.append(finding("FAIL", "static-is-animated", "the static alternative is itself animated"))
        except ImportError:
            pass
    alt_attr = "" if decorative else html.escape((alt or "").strip(), quote=True)
    w = html.escape(str(width), quote=True)
    markup = ("<picture>\n"
              f'  <source media="(prefers-reduced-motion: reduce)" srcset="{html.escape(static, quote=True)}">\n'
              f'  <img src="{html.escape(animated, quote=True)}" alt="{alt_attr}" width="{w}">\n'
              "</picture>")
    if link:
        label = f' aria-label="{html.escape(link_label, quote=True)}"' if link_label else ""
        markup = f'<a href="{html.escape(link, quote=True)}"{label}>\n' + "\n".join("  " + ln for ln in markup.split("\n")) + "\n</a>"
    return markup + "\n", findings


# ---------------------------------------------------------------- self test

def _sample_spec():
    return {"duration_ms": 1200, "canvas_width": 1000, "tracks": [
        {"id": "panel-x", "property": "translateX", "role": "state", "keyframes": [{"t": 0, "value": -400}, {"t": 600, "value": 0, "easing": "ease-out"}]},
        {"id": "hero-zoom", "property": "scale", "role": "state", "keyframes": [{"t": 0, "value": 1.0}, {"t": 800, "value": 1.6, "easing": "ease-in-out"}]},
        {"id": "bg-drift", "property": "x", "role": "decorative", "repeat": "loop", "keyframes": [{"t": 0, "value": 0}, {"t": 1200, "value": 60}]},
        {"id": "label-fade", "property": "opacity", "role": "state", "keyframes": [{"t": 0, "value": 0}, {"t": 300, "value": 1}]},
        {"id": "twist", "property": "rotation", "role": "feedback", "keyframes": [{"t": 0, "value": 0}, {"t": 400, "value": 360}]}]}


def _self_test():
    import tempfile
    spec = _sample_spec()
    red = reduce_spec(spec)
    ids = {t["id"] for t in red["tracks"]}
    assert "panel-x-reduced-fade" in ids and "hero-zoom-reduced-fade" in ids, ids
    drift = next(t for t in red["tracks"] if t["id"] == "bg-drift")
    assert len(drift["keyframes"]) == 1 and "repeat" not in drift
    twist = next(t for t in red["tracks"] if t["id"] == "twist")
    assert twist["keyframes"][0]["value"] == 360, twist
    cmp_ = compare_specs(spec, red)
    assert cmp_["status"] == "PASS", cmp_["findings"]
    assert cmp_["by_kind"]["spatial"]["removed_pct"] == 100.0, cmp_["by_kind"]
    att = reduce_spec(spec, "attenuate", 0.2)
    c2 = compare_specs(spec, att)
    assert any(f["code"] == "end-state-changed" for f in c2["findings"]) and c2["status"] == "FAIL"
    broken = copy.deepcopy(red)
    broken["tracks"] = [t for t in broken["tracks"] if t["id"] != "label-fade"]
    assert any(f["code"] == "track-removed" for f in compare_specs(spec, broken)["findings"])
    assert abs(value_at({"keyframes": [{"t": 0, "value": 0}, {"t": 1000, "value": 100, "easing": "cubic-bezier(0.42,0,0.58,1)"}]}, 500) - 50) < 0.01
    sched = readability([{"id": "a", "text": "x" * 30}, {"id": "b", "text": "ok"}])
    assert sched["items"][0]["hold_s"] == 2.4 and sched["items"][1]["hold_s"] == 0.8
    assert sched["items"][0]["stable_end_ms"] - sched["items"][0]["stable_start_ms"] == 2400.0 and sched["items"][1]["text"] == "ok"
    rtl = mirror_spec({"duration_ms": 1000, "tracks": [
        {"id": "a", "property": "x", "keyframes": [{"t": 0, "value": 100}, {"t": 500, "value": 300}]},
        {"id": "b", "property": "translateX", "keyframes": [{"t": 0, "value": -50}, {"t": 500, "value": 0}]},
        {"id": "c", "property": "x", "mirror": False, "keyframes": [{"t": 0, "value": 100}]},
        {"id": "d", "property": "rotation", "semantic_direction": True, "keyframes": [{"t": 0, "value": 0}, {"t": 500, "value": 90}]},
        {"id": "s0", "property": "opacity", "stagger": {"group": "g", "index": 0, "count": 3, "step_ms": 100}, "keyframes": [{"t": 100, "value": 0}, {"t": 300, "value": 1}]},
        {"id": "s2", "property": "opacity", "stagger": {"group": "g", "index": 2, "count": 3, "step_ms": 100}, "keyframes": [{"t": 300, "value": 0}, {"t": 500, "value": 1}]}]}, "rtl", 1000)
    t = {x["id"]: x for x in rtl["tracks"]}
    assert t["a"]["keyframes"][0]["value"] == 900 and t["b"]["keyframes"][0]["value"] == 50 and t["c"]["keyframes"][0]["value"] == 100
    assert t["d"]["keyframes"][1]["value"] == -90 and t["s0"]["keyframes"][0]["t"] == 300 and t["s2"]["keyframes"][0]["t"] == 100
    d = Path(tempfile.mkdtemp(prefix="imb_"))
    try:
        from PIL import Image
        Image.new("RGB", (40, 20), (200, 30, 30)).save(d / "s.png")
        frames = [Image.new("RGB", (40, 20), (200, 30 + 40 * i, 30)) for i in range(3)]
        frames[0].save(d / "a.gif", save_all=True, append_images=frames[1:], duration=100, loop=0)
        markup, f = build_snippet(str(d / "a.gif"), str(d / "s.png"), 'Open the build report: "passing"', link="https://example.com/report")
        assert 'media="(prefers-reduced-motion: reduce)"' in markup and "&quot;passing&quot;" in markup and not f, (markup, f)
        _, bad = build_snippet(str(d / "a.gif"), str(d / "a.gif"), "photo of logo.png")
        codes = {x["code"] for x in bad}
        assert {"alt-is-a-filename", "static-is-animated"} <= codes, codes
    finally:
        for p in d.glob("*"):
            p.unlink()
        d.rmdir()
    return {"status": "PASS", "checks": ["adaptive reduction crossfades travel and zoom, stops the decorative loop, cuts a 360 degree twist",
                                          "compare: end states kept, 100% of spatial path removed", "attenuate loses an end state: FAIL",
                                          "removed state track: FAIL", "bezier easing", "readability hold 2.4 s", "RTL mirror, keep, flip, stagger order",
                                          "snippet escapes, alt checks, static-is-animated"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true")
    sub = parser.add_subparsers(dest="cmd")
    p = sub.add_parser("reduce")
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--strategy", choices=["adaptive", "attenuate", "crossfade", "cut"], default="adaptive")
    p.add_argument("--factor", type=float, default=0.2)
    p.add_argument("--travel-limit", type=float, default=120.0)
    p.add_argument("--scale-limit", type=float, default=0.25)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("compare")
    p.add_argument("--input", required=True)
    p.add_argument("--reduced", required=True)
    p.add_argument("--hz", type=float, default=60.0)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("readability")
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--start", type=float, default=0.0)
    p.add_argument("--chars-per-second", type=float, default=15.0)
    p.add_argument("--min-hold", type=float, default=0.8)
    p.add_argument("--base", type=float, default=0.4)
    p.add_argument("--enter", type=float, default=0.2)
    p.add_argument("--exit", type=float, default=0.15)
    p.add_argument("--gap", type=float, default=0.1)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("directionality")
    p.add_argument("--input", required=True)
    p.add_argument("--direction", choices=["ltr", "rtl"], required=True)
    p.add_argument("--width", type=float, required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("snippet")
    p.add_argument("--animated", required=True)
    p.add_argument("--static", required=True)
    p.add_argument("--alt", default="")
    p.add_argument("--decorative", action="store_true")
    p.add_argument("--link")
    p.add_argument("--link-label")
    p.add_argument("--width", default="100%")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            emit_json(_self_test())
            return 0
        if not args.cmd:
            parser.error("choose reduce, compare, readability, directionality or snippet, or --self-test")
        if args.cmd == "reduce":
            result = reduce_spec(load_spec(args.input), args.strategy, args.factor, args.travel_limit, args.scale_limit)
            path = write_text(args.output, json.dumps(result, indent=2) + "\n", args.force, sources=[args.input])
            emit_json({"tool": "inclusive_motion_builder", "mode": "reduce", "output": path, "strategy": args.strategy, "notes": result["reduction_notes"], "status": "PASS"})
            return 0
        if args.cmd == "compare":
            report = compare_specs(load_spec(args.input), load_spec(args.reduced), args.hz)
            emit_json(report, args.output, args.force, sources=[args.input, args.reduced])
            return 1 if report["status"] == "FAIL" else 0
        if args.cmd == "readability":
            data = load_json(args.input)
            items = data.get("items", data) if isinstance(data, dict) else data
            result = readability(items, args.start, args.chars_per_second, args.min_hold, args.base, args.enter, args.exit, args.gap)
            path = write_text(args.output, json.dumps(result, indent=2) + "\n", args.force, sources=[args.input])
            emit_json({"tool": "inclusive_motion_builder", "mode": "readability", "output": path, "duration": result["duration"], "status": "PASS"})
            return 0
        if args.cmd == "directionality":
            result = mirror_spec(load_spec(args.input), args.direction, finite(args.width, "--width", 1))
            path = write_text(args.output, json.dumps(result, indent=2) + "\n", args.force, sources=[args.input])
            emit_json({"tool": "inclusive_motion_builder", "mode": "directionality", "output": path, "notes": result["mirror_notes"], "status": "PASS"})
            return 0
        markup, findings = build_snippet(args.animated, args.static, args.alt, args.link, args.width, args.decorative, True, args.link_label)
        status = overall(findings)
        path = None
        if args.output and status != "FAIL":
            path = write_text(args.output, markup, args.force, sources=[args.animated, args.static])
        emit_json({"tool": "inclusive_motion_builder", "mode": "snippet", "snippet": markup, "output": path, "findings": findings, "status": status})
        return 1 if status == "FAIL" else 0
    except (ValueError, FileExistsError, FileNotFoundError, KeyError, json.JSONDecodeError) as exc:
        sys.stderr.write(f"inclusive_motion_builder: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

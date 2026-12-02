#!/usr/bin/env python3
"""Check the timing of captions, on-screen text and audio description against how long people need to read and hear them.

captions  reads an SRT or WebVTT file (or JSON cues) and reports reading speed in characters and words per
          minute, duration, line count and length, overlaps and gaps. With --audio it also compares each cue's start with the
          nearest speech onset found by a simple energy detector (WAV, or anything ffmpeg can decode), giving the
          median lead or lag and the cues that drift. The limits are common production guidelines, not WCAG numbers
          (WCAG asks that captions are synchronised and equivalent), so they are options you set for the audience.
text      checks on-screen text (titles, kinetic type, labels): the stable window in which the text is fully formed and
          still against the time its length needs, and what duration would be enough.
description  fits audio description into the gaps between dialogue and essential sound, using a speaking rate, and says
          which descriptions fit, how many words would fit, where the nearest usable gap is and which need an extended
          description (playback paused) instead.
Reading time is an estimate from length. It does not measure comprehension; difficult copy, second-language readers
and divided attention need longer.

Usage:
  caption_text_timing.py captions FILE.srt|FILE.vtt|FILE.json [--max-cps 20] [--min-duration 1.0] [--max-lines 2]
        [--max-line-chars 42] [--min-gap-ms 80] [--audio speech.wav|video.mp4] [--sync-tolerance-ms 300] [--output r.json [--force]]
  caption_text_timing.py text FILE.json [--cps 15] [--base-ms 400] [--output r.json [--force]]
  caption_text_timing.py description FILE.json [--wpm 160] [--pad-ms 150] [--output r.json [--force]]
  caption_text_timing.py --self-test
JSON for text: {"items": [{"id": "title", "text": "...", "enter_ms": 0, "stable_start_ms": 400, "stable_end_ms": 1900, "exit_ms": 2200}]}
JSON for description: {"duration_ms": 60000, "dialogue": [[start_ms, end_ms], ...], "sounds": [[start_ms, end_ms], ...],
  "descriptions": [{"id": "d1", "at_ms": 12000, "text": "..."}]}
Exit codes: 0 PASS or WARN, 1 FAIL (invalid or overlapping cues, text that cannot be read in time), 2 invalid input or refused overwrite.
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _access_io import emit_json, find_ffmpeg, finding, finite, load_json, overall  # noqa: E402

TAG = re.compile(r"<[^>]+>|\{\\[^}]*\}")
TIME = re.compile(r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})")


def _ms(text):
    m = TIME.fullmatch(text.strip())
    if not m:
        raise ValueError(f"bad timestamp {text!r}")
    h, mi, s, frac = int(m.group(1) or 0), int(m.group(2)), int(m.group(3)), m.group(4).ljust(3, "0")
    return ((h * 60 + mi) * 60 + s) * 1000 + int(frac)


def parse_cues(path):
    path = Path(path)
    if path.suffix.lower() == ".json":
        data = load_json(path)
        cues = data["cues"] if isinstance(data, dict) else data
        return [{"id": str(c.get("id", i + 1)), "start_ms": finite(c["start_ms"], "start_ms", 0), "end_ms": finite(c["end_ms"], "end_ms", 0),
                 "text": str(c["text"])} for i, c in enumerate(cues)]
    text = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    cues = []
    for block in re.split(r"\n\s*\n", text):
        lines = [ln for ln in block.split("\n") if ln.strip()]
        for i, ln in enumerate(lines):
            if "-->" in ln:
                left, right = ln.split("-->", 1)
                cues.append({"id": lines[i - 1].strip() if i > 0 else str(len(cues) + 1), "start_ms": float(_ms(left)),
                             "end_ms": float(_ms(right.strip().split()[0])), "text": "\n".join(lines[i + 1:])})
                break
    if not cues:
        raise ValueError("no cues found: expected SRT, WebVTT or JSON with start_ms, end_ms and text")
    return cues


def speech_onsets(path, hop_ms=10):
    """Rough speech onset times (ms) from short-time energy: frames above a threshold set between the noise floor and the loud level."""
    import numpy as np
    import subprocess
    import tempfile
    import wave
    src = Path(path)
    wav = src
    temp = None
    if src.suffix.lower() != ".wav":
        ffmpeg = find_ffmpeg()
        if not ffmpeg:
            raise RuntimeError("ffmpeg not found; give a WAV file (audio sync NOT RUN)")
        temp = Path(tempfile.mkdtemp(prefix="cap_audio_")) / "audio.wav"
        subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-i", str(src), "-vn", "-ac", "1", "-ar", "16000", "-y", str(temp)],
                       check=True, timeout=600)
        wav = temp
    try:
        with wave.open(str(wav), "rb") as w:
            rate, channels, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
            raw = w.readframes(w.getnframes())
    finally:
        if temp:
            temp.unlink(missing_ok=True)
            temp.parent.rmdir()
    if width != 2:
        raise ValueError("only 16-bit PCM WAV is read directly; pass a video or other file so ffmpeg can convert it")
    data = np.frombuffer(raw, dtype="<i2").astype(np.float64)
    if channels > 1:
        data = data.reshape(-1, channels).mean(axis=1)
    hop = max(1, int(rate * hop_ms / 1000))
    n = len(data) // hop
    if n < 10:
        raise ValueError("the audio is too short to analyse")
    energy = np.sqrt((data[:n * hop].reshape(n, hop) ** 2).mean(axis=1)) + 1e-9
    db = 20 * np.log10(energy)
    floor, loud = np.percentile(db, 10), np.percentile(db, 95)
    active = db > floor + 0.35 * (loud - floor)
    smooth = np.convolve(active.astype(float), np.ones(5) / 5, mode="same") > 0.5
    starts = np.nonzero(smooth & ~np.concatenate([[False], smooth[:-1]]))[0] * hop_ms
    return [float(s) for s in starts]


def check_captions(cues, max_cps=20.0, min_duration=1.0, max_lines=2, max_line_chars=42, min_gap_ms=80.0, onsets=None, tolerance=300.0):
    findings, rows = [], []
    ordered = sorted(cues, key=lambda c: c["start_ms"])
    for c in ordered:
        plain = TAG.sub("", c["text"])
        lines = [ln for ln in plain.split("\n") if ln.strip()]
        chars = len(re.sub(r"\s+", " ", plain.replace("\n", " ")).strip())
        words = len(plain.split())
        dur = (c["end_ms"] - c["start_ms"]) / 1000.0
        row = {"id": c["id"], "start_ms": c["start_ms"], "end_ms": c["end_ms"], "duration_s": round(dur, 3), "chars": chars, "words": words,
               "chars_per_second": round(chars / dur, 1) if dur > 0 else None, "words_per_minute": round(words / dur * 60, 0) if dur > 0 else None,
               "lines": len(lines), "longest_line": max((len(ln) for ln in lines), default=0)}
        rows.append(row)
        if dur <= 0:
            findings.append(finding("FAIL", "cue-not-positive", f"cue {c['id']} ends before it starts", cue=c["id"]))
            continue
        needed = chars / max_cps
        if chars / dur > max_cps:
            findings.append(finding("WARN", "reading-speed", f"cue {c['id']}: {chars / dur:.1f} characters a second is over {max_cps:g}; it needs about "
                                    f"{needed:.2f} s or fewer words", cue=c["id"], needed_s=round(needed, 2), duration_s=round(dur, 2)))
        if dur < min_duration and chars > 12:
            findings.append(finding("WARN", "cue-too-short", f"cue {c['id']} is on screen {dur:.2f} s, under {min_duration:g} s", cue=c["id"]))
        if len(lines) > max_lines or row["longest_line"] > max_line_chars:
            findings.append(finding("WARN", "cue-layout", f"cue {c['id']}: {len(lines)} lines, longest {row['longest_line']} characters (limits {max_lines} and "
                                    f"{max_line_chars})", cue=c["id"]))
    for a, b in zip(ordered, ordered[1:]):
        if b["start_ms"] < a["end_ms"]:
            findings.append(finding("FAIL", "cues-overlap", f"cues {a['id']} and {b['id']} overlap by {a['end_ms'] - b['start_ms']:.0f} ms; "
                                    "two cues on screen split attention and reading order", cues=[a["id"], b["id"]]))
        elif b["start_ms"] - a["end_ms"] < min_gap_ms and b["start_ms"] > a["end_ms"]:
            findings.append(finding("WARN", "cue-gap-too-small", f"cues {a['id']} and {b['id']} are {b['start_ms'] - a['end_ms']:.0f} ms apart; "
                                    "viewers may not see the change", cues=[a["id"], b["id"]]))
    sync = None
    if onsets:
        offsets = []
        for row in rows:
            nearest = min(onsets, key=lambda o: abs(o - row["start_ms"]))
            offsets.append((row["id"], row["start_ms"] - nearest))
        values = sorted(v for _, v in offsets)
        median = values[len(values) // 2]
        drift = [{"cue": i, "offset_ms": round(v, 0)} for i, v in offsets if abs(v - median) > tolerance]
        sync = {"cues_compared": len(offsets), "median_offset_ms": round(median, 0), "positive_means": "caption starts after the nearest speech onset",
                "outliers_beyond_tolerance": drift[:20], "outlier_count": len(drift)}
        if abs(median) > tolerance:
            findings.append(finding("WARN", "captions-offset", f"captions start {median:.0f} ms {'after' if median > 0 else 'before'} the nearest speech onset on average; "
                                    "shift the whole track", median_offset_ms=round(median, 0)))
        if drift:
            findings.append(finding("WARN", "captions-drift", f"{len(drift)} cue(s) sit more than {tolerance:.0f} ms from the typical offset", cues=drift[:10]))
    return {"tool": "caption_text_timing", "mode": "captions", "cues": len(rows), "limits": {"max_cps": max_cps, "min_duration_s": min_duration,
            "max_lines": max_lines, "max_line_chars": max_line_chars, "min_gap_ms": min_gap_ms}, "rows": rows, "sync": sync,
            "findings": findings, "status": overall(findings),
            "notes": ["limits are production guidelines you choose for the audience, not WCAG numbers",
                      "speech onsets come from an energy detector and are approximate"]}


def check_text(spec, cps=15.0, base_ms=400.0):
    findings, rows = [], []
    for i, item in enumerate(spec.get("items", [])):
        text = str(item.get("text", ""))
        chars = len(re.sub(r"\s+", " ", text).strip())
        start = finite(item["stable_start_ms"], f"items[{i}].stable_start_ms", 0)
        end = finite(item["stable_end_ms"], f"items[{i}].stable_end_ms", 0)
        enter = item.get("enter_ms")
        window = end - start
        required = base_ms + 1000.0 * chars / cps
        row = {"id": str(item.get("id", i)), "chars": chars, "stable_window_ms": window, "required_ms": round(required), "shortfall_ms": round(max(0.0, required - window)),
               "on_screen_ms": (finite(item["exit_ms"], "exit_ms", 0) - finite(enter, "enter_ms", 0)) if enter is not None and "exit_ms" in item else None}
        rows.append(row)
        if window <= 0:
            findings.append(finding("FAIL", "no-stable-window", f"{row['id']}: the text is never fully formed and still", id=row["id"]))
        elif window < required:
            code = "FAIL" if window < 0.5 * required else "WARN"
            findings.append(finding(code, "stable-window-short", f"{row['id']}: {window:.0f} ms still and readable, about {required:.0f} ms needed "
                                    f"for {chars} characters; lengthen the hold by {required - window:.0f} ms, cut words or stop moving it earlier", id=row["id"],
                                    needed_ms=round(required)))
    return {"tool": "caption_text_timing", "mode": "text", "cps": cps, "base_ms": base_ms, "items": rows, "findings": findings, "status": overall(findings),
            "notes": ["a length-based estimate; dense copy, other languages and divided attention need longer, and reading time does not show comprehension"]}


def _gaps(blocks, duration):
    merged = []
    for a, b in sorted(blocks):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    gaps, cursor = [], 0.0
    for a, b in merged:
        if a > cursor:
            gaps.append((cursor, a))
        cursor = max(cursor, b)
    if cursor < duration:
        gaps.append((cursor, duration))
    return gaps


def check_description(spec, wpm=160.0, pad_ms=150.0):
    duration = finite(spec["duration_ms"], "duration_ms", 1)
    blocks = [tuple(map(float, x)) for x in spec.get("dialogue", [])] + [tuple(map(float, x)) for x in spec.get("sounds", [])]
    gaps = _gaps(blocks, duration)
    findings, rows = [], []
    for i, d in enumerate(spec.get("descriptions", [])):
        words = len(str(d["text"]).split())
        need = words / wpm * 60000.0 + 2 * pad_ms
        at = finite(d["at_ms"], f"descriptions[{i}].at_ms", 0)
        inside = next((g for g in gaps if g[0] <= at <= g[1]), None)
        available = (inside[1] - max(at, inside[0])) if inside else 0.0
        order = sorted(gaps, key=lambda g: min(abs(g[0] - at), abs(g[1] - at)))
        alternatives = [{"start_ms": g[0], "end_ms": g[1], "length_ms": g[1] - g[0], "distance_ms": round(min(abs(g[0] - at), abs(g[1] - at)))}
                        for g in order[:3] if (g[1] - g[0]) >= need and g is not inside]
        fits = available >= need
        fitting_words = max(0, int((available - 2 * pad_ms) / 60000.0 * wpm)) if inside else 0
        rows.append({"id": str(d.get("id", i)), "at_ms": at, "words": words, "needed_ms": round(need), "gap": list(inside) if inside else None,
                     "available_ms": round(available), "fits": fits, "words_that_fit": fitting_words, "nearest_gaps_that_fit": alternatives})
        if not fits:
            findings.append(finding("WARN", "description-does-not-fit", f"{rows[-1]['id']}: needs {need:.0f} ms, {available:.0f} ms available at {at:.0f} ms. "
                                    + (f"Cut to about {fitting_words} words, move it to a gap that fits, or use an extended description (pause the picture)"
                                       if inside else "It starts under dialogue or essential sound; move it to a gap or use an extended description"),
                                    id=rows[-1]["id"], words_that_fit=fitting_words, alternatives=alternatives))
    return {"tool": "caption_text_timing", "mode": "description", "wpm": wpm, "gaps_ms": [[round(a), round(b)] for a, b in gaps], "descriptions": rows,
            "findings": findings, "status": overall(findings),
            "notes": ["a descriptive track must not cover dialogue or sound that carries meaning; if the gaps cannot hold the meaning, extend the programme"]}


def _srt():
    return ("1\n00:00:01,000 --> 00:00:03,000\nHello there.\n\n2\n00:00:03,100 --> 00:00:04,000\nThis caption is far too long to read in under a second at all.\n\n"
            "3\n00:00:03,900 --> 00:00:06,000\nOverlap!\n")


def _self_test():
    import tempfile
    d = Path(tempfile.mkdtemp(prefix="captiming_"))
    try:
        srt = d / "t.srt"
        srt.write_text(_srt(), encoding="utf-8")
        vtt = d / "t.vtt"
        vtt.write_text("WEBVTT\n\nintro\n00:01.000 --> 00:03.000\nHello there.\n", encoding="utf-8")
        assert parse_cues(vtt)[0]["end_ms"] == 3000
        out = check_captions(parse_cues(srt))
        codes = [f["code"] for f in out["findings"]]
        assert "reading-speed" in codes and "cues-overlap" in codes and out["status"] == "FAIL", codes
        assert out["rows"][0]["chars_per_second"] == 6.0
        text = check_text({"items": [{"id": "a", "text": "A short title", "stable_start_ms": 0, "stable_end_ms": 1500},
                                     {"id": "b", "text": "x" * 60, "stable_start_ms": 0, "stable_end_ms": 3000},{"id": "c", "text": "x" * 60, "stable_start_ms": 0, "stable_end_ms": 1000}]})
        assert [(f["details"]["id"], f["status"]) for f in text["findings"]] == [("b", "WARN"), ("c", "FAIL")], text["findings"]
        desc = check_description({"duration_ms": 30000, "dialogue": [[0, 8000], [10000, 20000]], "sounds": [[19500, 21000]],
                                  "descriptions": [{"id": "ok", "at_ms": 8100, "text": "She smiles."},
                                                   {"id": "long", "at_ms": 8100, "text": "She turns slowly toward the window and watches the rain begin"},
                                                   {"id": "under", "at_ms": 12000, "text": "A door opens."}]})
        by = {r["id"]: r for r in desc["descriptions"]}
        assert by["ok"]["fits"] and not by["long"]["fits"] and not by["under"]["fits"], by
        assert by["long"]["words_that_fit"] < 10 and by["under"]["nearest_gaps_that_fit"], by
        import wave
        import numpy as np
        rate = 16000
        t = np.arange(rate * 6) / rate
        sig = np.zeros_like(t)
        for start in (1.0, 3.0):
            mask = (t >= start) & (t < start + 1.0)
            sig[mask] = 0.4 * np.sin(2 * np.pi * 220 * t[mask])
        sig += 0.001 * np.random.default_rng(1).standard_normal(sig.size)
        wav = d / "speech.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(rate)
            w.writeframes((sig * 32767).astype("<i2").tobytes())
        onsets = speech_onsets(wav)
        assert abs(onsets[0] - 1000) <= 60 and abs(onsets[1] - 3000) <= 60, onsets
        cues = [{"id": "1", "start_ms": 1500.0, "end_ms": 2500.0, "text": "one"}, {"id": "2", "start_ms": 3500.0, "end_ms": 4500.0, "text": "two"}]
        sync = check_captions(cues, onsets=onsets)
        assert abs(sync["sync"]["median_offset_ms"] - 500) <= 80 and any(f["code"] == "captions-offset" for f in sync["findings"]), sync["sync"]
    finally:
        for p in d.glob("*"):
            p.unlink()
        d.rmdir()
    return {"status": "PASS", "checks": ["SRT and WebVTT parse", "reading speed, overlap", "stable window shortfall", "description gaps and fit",
                                          "speech onset 1000/3000 ms found, 500 ms caption offset reported"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", nargs="?", choices=["captions", "text", "description"])
    parser.add_argument("input", nargs="?")
    parser.add_argument("--max-cps", type=float, default=20.0)
    parser.add_argument("--min-duration", type=float, default=1.0)
    parser.add_argument("--max-lines", type=int, default=2)
    parser.add_argument("--max-line-chars", type=int, default=42)
    parser.add_argument("--min-gap-ms", type=float, default=80.0)
    parser.add_argument("--audio")
    parser.add_argument("--sync-tolerance-ms", type=float, default=300.0)
    parser.add_argument("--cps", type=float, default=15.0)
    parser.add_argument("--base-ms", type=float, default=400.0)
    parser.add_argument("--wpm", type=float, default=160.0)
    parser.add_argument("--pad-ms", type=float, default=150.0)
    parser.add_argument("--output")
    parser.add_argument("--pretty", action="store_true", help="accepted for compatibility; reports are always indented")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            emit_json(_self_test())
            return 0
        if not (args.command and args.input):
            parser.error("give a command (captions, text or description) and an input file, or --self-test")
        if args.command == "captions":
            onsets = speech_onsets(args.audio) if args.audio else None
            report = check_captions(parse_cues(args.input), args.max_cps, args.min_duration, args.max_lines, args.max_line_chars, args.min_gap_ms, onsets,
                                    args.sync_tolerance_ms)
        else:
            spec = load_json(args.input)
            if not isinstance(spec, dict):
                raise ValueError("the JSON root must be an object")
            report = check_text(spec, args.cps, args.base_ms) if args.command == "text" else check_description(spec, args.wpm, args.pad_ms)
        emit_json(report, args.output, args.force, sources=[args.input])
        return 1 if report["status"] == "FAIL" else 0
    except (ValueError, FileExistsError, FileNotFoundError, RuntimeError, KeyError) as exc:
        sys.stderr.write(f"caption_text_timing: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

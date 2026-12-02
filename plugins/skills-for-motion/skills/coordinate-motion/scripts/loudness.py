#!/usr/bin/env python3
"""Measure the sound of a render, a mix or supplied footage the way a delivery check does, and compare
it with a loudness target when one is given.

Reports, per audio stream:
  - integrated loudness (LUFS), loudness range (LU), maximum true peak (dBTP), maximum momentary and
    maximum short-term loudness, measured to ITU-R BS.1770 / EBU Tech 3341 by ffmpeg's ebur128 filter
    (full-programme measurement, relative gate on: what EBU R 128 and ATSC A/85 ask for short-form
    work such as commercials, idents and music videos);
  - leading and trailing silence and silent gaps inside (silencedetect);
  - per channel: RMS, sample peak, DC offset and clipped samples; for stereo, the level difference
    between channels, a silent channel, and the L/R correlation (below 0 means the mix partly cancels
    when folded to mono, which phones and many speakers do);
  - whether the sound runs longer or shorter than the picture, in frames.

Targets: --preset ebu-r128 (-23 LUFS +/-0.5, true peak <= -1 dBTP), ebu-r128-short (the same plus
maximum short-term loudness <= -18 LUFS, from R 128 s1 for short-form content) or atsc-a85 (-24 LKFS
+/-2, true peak <= -2 dBTP); or give --integrated, --tolerance, --true-peak and --max-short-term
yourself, as a platform or client spec states them. Dialogue-gated measurement (ATSC A/85 long-form,
Netflix) is not available here: ffmpeg has no speech gate.

Usage:
  loudness.py MEDIA [--stream N] [--preset NAME | --integrated L --tolerance T --true-peak P
              --max-short-term S] [--silence-db -50] [--silence-min 0.25] [--output report.json] [--force]
  loudness.py --self-test
Exit 0 for PASS or WARN, 1 for FAIL, 2 for unusable input (including no audio stream). Needs ffmpeg,
ffprobe and numpy. Integrated loudness under about 3 seconds and loudness range under about 10 seconds
are weakly defined: treat them as indications.
"""
from __future__ import annotations

import argparse
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import _cm_core as core  # noqa: E402

TOOL = "loudness"
PRESETS = {
    "ebu-r128": {"integrated": -23.0, "tolerance": 0.5, "true_peak": -1.0},
    "ebu-r128-short": {"integrated": -23.0, "tolerance": 0.5, "true_peak": -1.0, "max_short_term": -18.0},
    "atsc-a85": {"integrated": -24.0, "tolerance": 2.0, "true_peak": -2.0},
}
NUM = r"(-?inf|-?nan|-?\d+(?:\.\d+)?)"


def _num(s):
    s = s.lower()
    return -math.inf if "inf" in s or "nan" in s else float(s)


def db(x):
    return 20 * math.log10(x) if x > 0 else -math.inf


def ebur128_and_silence(path, stream, silence_db, silence_min):
    exe = core.need("ffmpeg")
    af = f"ebur128=peak=true:framelog=info,silencedetect=n={silence_db}dB:d={silence_min}"  # info: per-frame lines at the default log level
    r = subprocess.run([exe, "-hide_banner", "-nostats", "-i", str(path), "-map", f"0:a:{stream}", "-af", af,
                        "-f", "null", "-"], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {r.stderr.strip()[-400:]}")
    err = r.stderr
    m_vals, s_vals = [], []
    for line in err.splitlines():
        if "TARGET:" in line:
            m = re.search(r"\bM:\s*" + NUM, line)
            s = re.search(r"\bS:\s*" + NUM, line)
            if m:
                m_vals.append(_num(m.group(1)))
            if s:
                s_vals.append(_num(s.group(1)))
    summary = err[err.rfind("Summary:"):] if "Summary:" in err else ""

    def grab(label):
        m = re.search(label + r":\s*" + NUM, summary)
        return _num(m.group(1)) if m else None

    starts = [float(x) for x in re.findall(r"silence_start:\s*(-?[\d.]+)", err)]
    ends = [(float(a), float(b)) for a, b in re.findall(r"silence_end:\s*(-?[\d.]+)\s*\|\s*silence_duration:\s*([\d.]+)", err)]
    return {"integrated_lufs": grab(r"\bI"), "lra_lu": grab("LRA"), "true_peak_dbtp": grab("Peak"),
            "max_momentary_lufs": max(m_vals) if m_vals else None, "max_short_term_lufs": max(s_vals) if s_vals else None,
            "_silence_starts": starts, "_silence_ends": ends}


def sample_stats(path, stream, rate, channels):
    """One streamed pass over float samples: RMS, peak, DC, clipping per channel; stereo correlation."""
    import numpy as np
    exe = core.need("ffmpeg")
    proc = subprocess.Popen([exe, "-v", "error", "-i", str(path), "-map", f"0:a:{stream}", "-f", "f32le",
                             "-acodec", "pcm_f32le", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    ch = channels
    n = 0
    s1 = np.zeros(ch)
    s2 = np.zeros(ch)
    peak = np.zeros(ch)
    clipped = np.zeros(ch, dtype=np.int64)
    sxy = 0.0
    carry = [0] * ch
    chunk = rate * ch * 4
    while True:
        buf = proc.stdout.read(chunk)
        if not buf:
            break
        usable = len(buf) // (4 * ch) * (4 * ch)
        x = np.frombuffer(buf[:usable], np.float32).reshape(-1, ch).astype(np.float64)
        n += len(x)
        s1 += x.sum(axis=0)
        s2 += (x * x).sum(axis=0)
        peak = np.maximum(peak, np.abs(x).max(axis=0))
        hot = np.abs(x) >= 0.999
        for c in range(ch):  # runs of 3+ consecutive full-scale samples (a clipped waveform), carried across chunks
            col = hot[:, c]
            if not col.any():
                if carry[c] >= 3:
                    clipped[c] += carry[c]
                carry[c] = 0
                continue
            d = np.diff(np.concatenate([[0], col.astype(np.int8), [0]]))
            st, en = np.where(d == 1)[0], np.where(d == -1)[0]
            lens = (en - st).tolist()
            if carry[c] and st[0] == 0:
                lens[0] += carry[c]
            elif carry[c] >= 3:
                clipped[c] += carry[c]
            carry[c] = 0
            if en[-1] == len(col):  # the last run reaches the chunk's end: finish it in the next chunk
                carry[c] = lens.pop()
            clipped[c] += sum(n_ for n_ in lens if n_ >= 3)
        if ch == 2:
            sxy += float((x[:, 0] * x[:, 1]).sum())
    proc.wait()
    for c in range(ch):
        if carry[c] >= 3:
            clipped[c] += carry[c]
    if n == 0:
        raise ValueError("no audio samples decoded")
    mean = s1 / n
    var = s2 / n - mean ** 2
    out = {"samples": n, "duration_s": round(n / rate, 4), "channels": []}
    for c in range(ch):
        out["channels"].append({"channel": c + 1, "rms_dbfs": round(db(math.sqrt(s2[c] / n)), 2),
                                "peak_dbfs": round(db(peak[c]), 2), "dc_offset": round(float(mean[c]), 5),
                                "clipped_samples": int(clipped[c])})
    if ch == 2:
        cov = sxy / n - mean[0] * mean[1]
        den = math.sqrt(max(var[0], 0) * max(var[1], 0))
        out["correlation"] = round(cov / den, 3) if den > 1e-12 else None
    return out


def measure(path, stream=0, silence_db=-50, silence_min=0.25, target=None):
    info = core.ffprobe(path)
    streams = info.get("streams", [])
    audio = [s for s in streams if s.get("codec_type") == "audio"]
    if not audio:
        raise ValueError(f"{path} has no audio stream")
    if stream >= len(audio):
        raise ValueError(f"audio stream {stream} asked for; the file has {len(audio)}")
    a = audio[stream]
    rate, ch = int(a.get("sample_rate", 48000)), int(a.get("channels", 2))
    lm = ebur128_and_silence(path, stream, silence_db, silence_min)
    st = sample_stats(path, stream, rate, ch)
    dur = st["duration_s"]
    findings = []
    starts, ends = lm.pop("_silence_starts"), lm.pop("_silence_ends")
    lead = next((e for (e, d) in ends if abs((e - d)) < 0.02), 0.0) if starts and starts[0] <= 0.02 else 0.0
    trail = 0.0
    if starts and (len(starts) > len(ends) or (ends and ends[-1][0] >= dur - 0.02)):
        trail = round(dur - starts[-1], 3)
    gaps = [{"start_s": round(s, 3), "duration_s": round(d, 3)} for (e, d), s in zip(ends, starts)
            if s > 0.02 and e < dur - 0.02]
    silence = {"leading_s": round(lead, 3), "trailing_s": trail, "gaps": gaps, "threshold_db": silence_db}
    if lm["integrated_lufs"] is None or lm["integrated_lufs"] == -math.inf or lead >= dur - 0.05:
        findings.append(core.finding("WARN", "silent", "the stream is silent (or below the gate) throughout"))
    if lead > 0.5:
        findings.append(core.finding("WARN", "leading-silence", f"{lead:.2f} s of silence before the first sound"))
    if trail > 0.5:
        findings.append(core.finding("WARN", "trailing-silence", f"{trail:.2f} s of silence at the end"))
    if gaps:
        findings.append(core.finding("WARN", "silent-gaps", f"{len(gaps)} silent gap(s) of {silence_min}s or more inside",
                                     gaps=gaps[:10]))
    for c in st["channels"]:
        if c["clipped_samples"]:
            findings.append(core.finding("FAIL", "clipping", f"channel {c['channel']}: {c['clipped_samples']} samples in "
                                         "clipped runs at full scale", channel=c["channel"]))
        if abs(c["dc_offset"]) > 0.005:
            findings.append(core.finding("WARN", "dc-offset", f"channel {c['channel']}: DC offset {c['dc_offset']:+.4f}",
                                         channel=c["channel"]))
    if ch == 2:
        l, r = st["channels"][0]["rms_dbfs"], st["channels"][1]["rms_dbfs"]
        quiet = min(l, r)
        if max(l, r) > -60 and quiet < -70:
            findings.append(core.finding("WARN", "silent-channel", "one channel is silent: probably a mono source "
                                         "placed on one side"))
        elif max(l, r) > -60 and abs(l - r) > 3:
            findings.append(core.finding("WARN", "channel-imbalance", f"left and right differ by {abs(l - r):.1f} dB RMS"))
        corr = st.get("correlation")
        if corr is not None and corr < 0:
            findings.append(core.finding("WARN", "out-of-phase", f"L/R correlation {corr:+.2f}: the mix partly cancels "
                                         "when folded to mono"))
    vids = [s for s in streams if s.get("codec_type") == "video" and s.get("disposition", {}).get("attached_pic") != 1]
    av = None
    if vids:
        v = vids[0]
        vr = core.frac(v.get("avg_frame_rate")) or core.frac(v.get("r_frame_rate"))
        vdur = float(v.get("duration") or info.get("format", {}).get("duration") or 0)
        if vdur and vr:
            diff = dur - vdur
            frames = diff * float(vr)
            av = {"picture_s": round(vdur, 4), "sound_s": dur, "difference_frames": round(frames, 2)}
            if abs(frames) >= 1:
                findings.append(core.finding("WARN", "length-mismatch", f"sound runs {diff * 1000:+.0f} ms "
                                             f"({frames:+.1f} frames) against the picture", **av))
    tgt = None
    if target:
        tgt = dict(target)
        i, tp = lm["integrated_lufs"], lm["true_peak_dbtp"]
        if "integrated" in tgt and i is not None and i != -math.inf:
            off = i - tgt["integrated"]
            tol = tgt.get("tolerance", 1.0)
            st_ = "PASS" if abs(off) <= tol else "FAIL"
            findings.append(core.finding(st_, "integrated", f"integrated {i:.1f} LUFS against {tgt['integrated']:.1f} "
                                         f"+/-{tol} ({off:+.1f} LU)", offset_lu=round(off, 2)))
            if dur < 3:
                findings.append(core.finding("WARN", "short-programme", f"{dur:.2f} s is too short for a firm integrated "
                                             "reading; check maximum short-term loudness as well"))
        if "true_peak" in tgt and tp is not None:
            st_ = "PASS" if tp <= tgt["true_peak"] else "FAIL"
            findings.append(core.finding(st_, "true-peak", f"true peak {tp:.1f} dBTP against a maximum of "
                                         f"{tgt['true_peak']:.1f}"))
        if "max_short_term" in tgt and lm["max_short_term_lufs"] is not None:
            ms = lm["max_short_term_lufs"]
            st_ = "PASS" if ms <= tgt["max_short_term"] else "FAIL"
            findings.append(core.finding(st_, "max-short-term", f"maximum short-term {ms:.1f} LUFS against "
                                         f"{tgt['max_short_term']:.1f}"))
    if not findings:
        findings.append(core.finding("PASS", "measured", "measured; no faults found and no target given"))
    clean = {k: (None if isinstance(v, float) and v == -math.inf else v) for k, v in lm.items()}
    return {"tool": TOOL, "media": str(path), "stream": stream, "codec": a.get("codec_name"), "sample_rate": rate,
            "channels": ch, "channel_layout": a.get("channel_layout"), **clean, "samples": st, "silence": silence,
            "picture_sync": av, "target": tgt, "findings": findings, "status": core.overall(findings)}


# ---------------------------------------------------------------- self-test
def self_test():
    checks = []
    ff = core.tool_path("ffmpeg")
    if not ff or not core.tool_path("ffprobe"):
        return {"tool": TOOL, "self_test": "NOT RUN", "checks": ["ffmpeg/ffprobe missing"]}
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)

        def gen(name, expr, dur=4, extra=()):
            core.run([ff, "-v", "error", "-f", "lavfi", "-i", f"aevalsrc=exprs='{expr}':s=48000:d={dur}", *extra,
                      "-c:a", "pcm_f32le", str(t / name)])
            return t / name

        s = "sin(2*PI*1000*t)"
        loud = measure(gen("loud.wav", f"0.5*{s}|0.5*{s}"))
        assert abs(loud["integrated_lufs"] + 6.0) <= 0.2, loud["integrated_lufs"]
        assert abs(loud["true_peak_dbtp"] + 6.0) <= 0.2, loud["true_peak_dbtp"]
        assert abs(loud["samples"]["correlation"] - 1) < 1e-3
        assert abs(loud["max_momentary_lufs"] + 6.0) <= 0.3 and abs(loud["max_short_term_lufs"] + 6.0) <= 0.3, loud
        checks.append("1 kHz sine at -6 dBFS on both channels reads -6 LUFS integrated, momentary and short-term, and -6 dBTP (BS.1770 calibration)")
        a = 0.5 * 10 ** (-16.98 / 20)
        ok = measure(gen("r128.wav", f"{a}*{s}|{a}*{s}", dur=12), target=PRESETS["ebu-r128"])
        assert ok["status"] == "PASS", ok["findings"]
        bad = measure(t / "loud.wav", target=PRESETS["ebu-r128"])
        assert {f["code"] for f in bad["findings"] if f["status"] == "FAIL"} == {"integrated"}, bad["findings"]
        hot = measure(gen("hot.wav", f"0.95*{s}|0.95*{s}"), target=PRESETS["ebu-r128"])
        assert any(f["code"] == "true-peak" and f["status"] == "FAIL" for f in hot["findings"]), hot["findings"]
        checks.append("EBU R 128 preset: PASS at -23 LUFS; integrated FAIL at -6 LUFS; true-peak FAIL at -0.4 dBTP")
        clip = measure(gen("clip.wav", f"clip(1.6*{s},-1,1)|clip(1.6*{s},-1,1)"))
        assert any(f["code"] == "clipping" for f in clip["findings"]), clip["findings"]
        checks.append("clipped waveform found")
        phase = measure(gen("phase.wav", f"0.3*{s}|-0.3*{s}"))
        assert phase["samples"]["correlation"] < -0.99 and any(f["code"] == "out-of-phase" for f in phase["findings"])
        imb = measure(gen("imb.wav", f"0.4*{s}|0.05*{s}"))
        assert any(f["code"] == "channel-imbalance" for f in imb["findings"]), imb["findings"]
        mono = measure(gen("mono.wav", f"0.4*{s}|0"))
        assert any(f["code"] == "silent-channel" for f in mono["findings"]), mono["findings"]
        checks.append("phase inversion, channel imbalance and a silent channel found")
        gap = measure(gen("gap.wav", f"if(between(t,0,1)+between(t,2,2.6),0,0.3*{s})|if(between(t,0,1)+between(t,2,2.6),0,0.3*{s})",
                          dur=5))
        assert abs(gap["silence"]["leading_s"] - 1.0) < 0.05, gap["silence"]
        assert len(gap["silence"]["gaps"]) == 1 and abs(gap["silence"]["gaps"][0]["start_s"] - 2.0) < 0.05, gap["silence"]
        checks.append("leading silence and an inside gap located")
        core.run([ff, "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=2", "-f", "lavfi",
                  "-i", f"aevalsrc=0.2*{s}|0.2*{s}:s=48000:d=2.5", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                  str(t / "av.mp4")])
        av = measure(t / "av.mp4")
        assert av["picture_sync"] and av["picture_sync"]["difference_frames"] >= 10, av["picture_sync"]
        checks.append("sound longer than picture reported in frames")
        core.run([ff, "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:duration=1", "-c:v", "libx264",
                  "-pix_fmt", "yuv420p", str(t / "silent.mp4")])
        try:
            measure(t / "silent.mp4")
            raise AssertionError("a file with no audio must be refused")
        except ValueError:
            pass
        checks.append("no audio stream refused")
    return {"tool": TOOL, "self_test": "PASS", "checks": checks}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("media", nargs="?")
    ap.add_argument("--stream", type=int, default=0, help="audio stream index (default 0)")
    ap.add_argument("--preset", choices=sorted(PRESETS))
    ap.add_argument("--integrated", type=float)
    ap.add_argument("--tolerance", type=float)
    ap.add_argument("--true-peak", type=float)
    ap.add_argument("--max-short-term", type=float)
    ap.add_argument("--silence-db", type=float, default=-50)
    ap.add_argument("--silence-min", type=float, default=0.25)
    ap.add_argument("--output")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        rep = self_test()
        core.emit(rep)
        return 0 if rep["self_test"] in ("PASS", "NOT RUN") else 1
    if not a.media:
        ap.error("give a media file, or --self-test")
    target = dict(PRESETS[a.preset]) if a.preset else {}
    for k in ("integrated", "tolerance", "true_peak", "max_short_term"):
        if getattr(a, k) is not None:
            target[k] = getattr(a, k)
    try:
        rep = measure(a.media, a.stream, a.silence_db, a.silence_min, target or None)
        core.emit(rep, a.output, a.force, [a.media])
    except Exception as exc:
        core.emit(core.fail_report(TOOL, exc))
        return 2
    return 1 if rep["status"] == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())

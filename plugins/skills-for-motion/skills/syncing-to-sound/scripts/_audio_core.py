#!/usr/bin/env python3
"""Shared deterministic audio-analysis mechanics for this Skill's public scripts."""
from __future__ import annotations

import math
import statistics
import wave
from pathlib import Path
from typing import Any, Iterable


def _finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{label} must be numeric")
    out = float(value)
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def normalise_samples(values: Iterable[Any]) -> list[float]:
    out = [_finite_number(v, f"samples[{i}]") for i, v in enumerate(values)]
    if not out:
        raise ValueError("samples must not be empty")
    return out


def read_pcm_wav(path: str | Path) -> dict[str, Any]:
    p = Path(path)
    with wave.open(str(p), "rb") as src:
        channels = src.getnchannels()
        rate = src.getframerate()
        width = src.getsampwidth()
        frames = src.getnframes()
        compression = src.getcomptype()
        raw = src.readframes(frames)
    if channels < 1 or rate <= 0 or frames < 1:
        raise ValueError("WAV must contain at least one PCM frame and channel")
    if compression != "NONE":
        raise ValueError("compressed WAV is not supported")
    if width not in (1, 2, 3, 4):
        raise ValueError(f"unsupported PCM sample width: {width}")

    mono: list[float] = []
    frame_bytes = width * channels
    for off in range(0, len(raw), frame_bytes):
        frame = raw[off: off + frame_bytes]
        if len(frame) != frame_bytes:
            break
        acc = 0.0
        for channel in range(channels):
            b = frame[channel * width: (channel + 1) * width]
            if width == 1:
                value = b[0] - 128
                scale = 128.0
            elif width == 2:
                value = int.from_bytes(b, "little", signed=True)
                scale = 32768.0
            elif width == 3:
                pad = b"\xff" if b[-1] & 0x80 else b"\x00"
                value = int.from_bytes(b + pad, "little", signed=True)
                scale = 8388608.0
            else:
                value = int.from_bytes(b, "little", signed=True)
                scale = 2147483648.0
            acc += value / scale
        mono.append(acc / channels)
    return {"path": str(p), "sample_rate": rate, "channels": channels,
            "sample_width_bytes": width, "frames": frames, "samples": mono}


def rms_rows(samples: Iterable[Any], sample_rate: float, window_ms: float,
             hop_ms: float, origin_s: float = 0.0) -> list[dict[str, float]]:
    values = normalise_samples(samples)
    rate = _finite_number(sample_rate, "sample_rate")
    win_ms = _finite_number(window_ms, "window_ms")
    hop_value = _finite_number(hop_ms, "hop_ms")
    origin = _finite_number(origin_s, "origin_s")
    if rate <= 0 or win_ms <= 0 or hop_value <= 0:
        raise ValueError("sample_rate, window_ms and hop_ms must be > 0")
    win = max(1, round(rate * win_ms / 1000.0))
    hop = max(1, round(rate * hop_value / 1000.0))
    rows: list[dict[str, float]] = []
    previous: float | None = None
    for start in range(0, len(values), hop):
        segment = values[start: start + win]
        if not segment:
            break
        rms = math.sqrt(math.fsum(x * x for x in segment) / len(segment))
        signed = 0.0 if previous is None else rms - previous
        rows.append({
            "index": len(rows),
            "start_s": origin + start / rate,
            "centre_s": origin + (start + (len(segment) - 1) / 2.0) / rate,
            "rms": rms,
            "signed_delta": signed,
            "onset_strength": max(0.0, signed),
        })
        previous = rms
        if start + hop >= len(values):
            break
    return rows


def pick_transients(rows: list[dict[str, float]], threshold: float,
                    min_separation_ms: float) -> list[dict[str, float]]:
    cut = _finite_number(threshold, "threshold")
    separation = _finite_number(min_separation_ms, "min_separation_ms") / 1000.0
    if cut < 0 or separation < 0:
        raise ValueError("threshold and min_separation_ms must be >= 0")
    candidates: list[dict[str, float]] = []
    for i, row in enumerate(rows):
        value = float(row["onset_strength"])
        if value < cut:
            continue
        left = float(rows[i - 1]["onset_strength"]) if i else -1.0
        right = float(rows[i + 1]["onset_strength"]) if i + 1 < len(rows) else -1.0
        if value >= left and value >= right and (value > left or value > right):
            candidates.append({"time_s": float(row["centre_s"]), "strength": value,
                               "row_index": i})
    accepted: list[dict[str, float]] = []
    for candidate in sorted(candidates, key=lambda x: (-x["strength"], x["time_s"])):
        if all(abs(candidate["time_s"] - prior["time_s"]) >= separation for prior in accepted):
            accepted.append(candidate)
    accepted.sort(key=lambda x: x["time_s"])
    return accepted


def follow_values(values: Iterable[Any], dt_s: float, attack_ms: float, release_ms: float,
                  gate_on: float | None = None, gate_off: float | None = None) -> dict[str, Any]:
    source = normalise_samples(values)
    dt = _finite_number(dt_s, "dt_s")
    attack = _finite_number(attack_ms, "attack_ms")
    release = _finite_number(release_ms, "release_ms")
    if dt <= 0 or attack < 0 or release < 0:
        raise ValueError("dt_s must be > 0; attack_ms and release_ms must be >= 0")
    if (gate_on is None) != (gate_off is None):
        raise ValueError("gate_on and gate_off must be supplied together")
    on = off = None
    if gate_on is not None and gate_off is not None:
        on = _finite_number(gate_on, "gate_on")
        off = _finite_number(gate_off, "gate_off")
        if on <= off:
            raise ValueError("gate_on must be greater than gate_off")

    def alpha(tau_ms: float) -> float:
        if tau_ms == 0:
            return 1.0
        return 1.0 - math.exp(-dt / (tau_ms / 1000.0))

    y = 0.0
    gate = False
    rows: list[dict[str, Any]] = []
    for i, x in enumerate(source):
        coefficient = alpha(attack if x > y else release)
        y += coefficient * (x - y)
        if on is not None and off is not None:
            if not gate and y >= on:
                gate = True
            elif gate and y <= off:
                gate = False
        rows.append({"index": i, "input": x, "follower": y,
                     "gate": gate if on is not None else None})
    return {"rows": rows, "attack_ms": attack, "release_ms": release,
            "dt_s": dt, "gate_on": on, "gate_off": off}


def tempo_candidates(rows: list[dict[str, float]], min_bpm: int = 50,
                     max_bpm: int = 200, top: int = 5) -> list[dict[str, float]]:
    if min_bpm <= 0 or max_bpm < min_bpm or top < 1:
        raise ValueError("tempo bounds must satisfy 0 < min_bpm <= max_bpm and top >= 1")
    if len(rows) < 3:
        return []
    dt = float(rows[1]["centre_s"]) - float(rows[0]["centre_s"])
    if dt <= 0:
        raise ValueError("analysis rows must have increasing timestamps")
    values = [float(row["onset_strength"]) for row in rows]
    scored: list[tuple[float, int]] = []
    for bpm in range(int(min_bpm), int(max_bpm) + 1):
        lag = max(1, round((60.0 / bpm) / dt))
        if lag >= len(values):
            continue
        score = math.fsum(a * b for a, b in zip(values[:-lag], values[lag:]))
        scored.append((score, bpm))
    scored.sort(key=lambda item: (-item[0], item[1]))
    return [{"bpm": bpm, "score": score} for score, bpm in scored[:top]]


def best_correlation_lag(left: Iterable[Any], right: Iterable[Any],
                         max_lag_samples: int) -> dict[str, float] | None:
    a = normalise_samples(left)
    b = normalise_samples(right)
    if max_lag_samples < 0:
        raise ValueError("max_lag_samples must be >= 0")
    best: dict[str, float] | None = None
    for lag in range(-int(max_lag_samples), int(max_lag_samples) + 1):
        pairs = [(a[i], b[i + lag]) for i in range(len(a)) if 0 <= i + lag < len(b)]
        if len(pairs) < 2:
            continue
        mean_a = statistics.fmean(x for x, _ in pairs)
        mean_b = statistics.fmean(y for _, y in pairs)
        numerator = math.fsum((x - mean_a) * (y - mean_b) for x, y in pairs)
        left_energy = math.fsum((x - mean_a) ** 2 for x, _ in pairs)
        right_energy = math.fsum((y - mean_b) ** 2 for _, y in pairs)
        denominator = math.sqrt(left_energy * right_energy)
        correlation = numerator / denominator if denominator else 0.0
        if best is None or correlation > best["correlation"]:
            best = {"lag_samples": float(lag), "correlation": correlation,
                    "paired_samples": float(len(pairs))}
    return best


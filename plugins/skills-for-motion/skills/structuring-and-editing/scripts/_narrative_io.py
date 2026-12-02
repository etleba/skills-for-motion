"""Shared plumbing for the narrative and editorial scripts (import only; never run directly).

Holds report findings, JSON loading, protected output writing, rational frame rates, SMPTE timecode
(including drop-frame) and cumulative frame quantisation. Every public script imports it so that
output rules and time arithmetic are identical everywhere.
"""
from __future__ import annotations

import json
import math
import os
import re
import sys
import tempfile
import time
from fractions import Fraction
from pathlib import Path
from typing import Any, Iterable

LEVELS = {"PASS": 0, "WARN": 1, "FAIL": 2}


class InputError(ValueError):
    """The input is unusable (exit code 2), as distinct from a design finding."""


def finding(level: str, code: str, message: str, fix: str | None = None, **context: Any) -> dict[str, Any]:
    item: dict[str, Any] = {"level": level, "code": code, "message": message}
    if fix:
        item["fix"] = fix
    if context:
        item["context"] = context
    return item


def status_of(findings: Iterable[dict[str, Any]]) -> str:
    worst = "PASS"
    for f in findings:
        if LEVELS.get(f.get("level", "PASS"), 0) > LEVELS[worst]:
            worst = f["level"]
    return worst


def load_json(path: str | os.PathLike) -> Any:
    p = Path(path)
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except FileNotFoundError as exc:
        raise InputError(f"input does not exist: {p}") from exc
    except json.JSONDecodeError as exc:
        raise InputError(f"invalid JSON in {p.name} at line {exc.lineno}, column {exc.colno}: {exc.msg}") from exc


def number(value: Any, label: str, minimum: float | None = None, maximum: float | None = None) -> float:
    if isinstance(value, bool):
        raise InputError(f"{label} must be a number, not a boolean")
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise InputError(f"{label} must be numeric") from exc
    if not math.isfinite(out):
        raise InputError(f"{label} must be finite")
    if minimum is not None and out < minimum:
        raise InputError(f"{label} must be at least {minimum}")
    if maximum is not None and out > maximum:
        raise InputError(f"{label} must be at most {maximum}")
    return out


def integer(value: Any, label: str, minimum: int | None = None) -> int:
    f = number(value, label)
    if f != int(f):
        raise InputError(f"{label} must be a whole number of frames, got {value!r}")
    out = int(f)
    if minimum is not None and out < minimum:
        raise InputError(f"{label} must be at least {minimum}")
    return out


# ---------------------------------------------------------------------------------------------
# Protected output
# ---------------------------------------------------------------------------------------------

def guard_output(output: str | os.PathLike | None, force: bool, inputs: Iterable[str | os.PathLike] = ()) -> Path | None:
    """Return the resolved output path, refusing to replace a file without force or to overwrite an input."""
    if not output:
        return None
    out = Path(output)
    resolved = out.resolve()
    for src in inputs:
        if src and Path(src).exists() and Path(src).resolve() == resolved:
            raise InputError(f"--output would overwrite the input {src}; choose another path")
    if out.exists() and not force:
        raise InputError(f"{out} exists; pass --force to replace it")
    if out.exists() and out.is_dir():
        raise InputError(f"{out} is a directory")
    return out


def _replace(temp, target, attempts=6, delay=0.05):
    """os.replace, retried briefly on Windows, where a virus scanner or indexer can hold a file just written."""
    for attempt in range(attempts):
        try:
            os.replace(temp, target)
            return
        except PermissionError:
            if os.name != "nt" or attempt == attempts - 1:
                raise
            time.sleep(delay * (attempt + 1))


def write_bytes_atomic(output: Path, data: bytes) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=output.name + ".", suffix=".tmp", dir=str(output.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        _replace(tmp, output)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def write_text_atomic(output: Path, text: str) -> None:
    write_bytes_atomic(output, text.encode("utf-8"))


def emit(report: dict[str, Any], output: str | None = None, force: bool = False,
         inputs: Iterable[str | os.PathLike] = ()) -> None:
    """Print the JSON report and, when --output is given, also persist it (refusing to overwrite)."""
    out = guard_output(output, force, inputs)
    text = json.dumps(report, indent=2, ensure_ascii=False, sort_keys=False) + "\n"
    if out is not None:
        write_text_atomic(out, text)
    sys.stdout.write(text)


def exit_code(report: dict[str, Any]) -> int:
    return 1 if report.get("status") == "FAIL" else 0


# ---------------------------------------------------------------------------------------------
# Rational frame rates and SMPTE timecode
# ---------------------------------------------------------------------------------------------

NTSC_RATES = {
    Fraction(24000, 1001): 24, Fraction(30000, 1001): 30, Fraction(48000, 1001): 48,
    Fraction(60000, 1001): 60, Fraction(120000, 1001): 120,
}
_COMMON_DECIMALS = {"23.976": Fraction(24000, 1001), "23.98": Fraction(24000, 1001),
                    "29.97": Fraction(30000, 1001), "47.952": Fraction(48000, 1001),
                    "59.94": Fraction(60000, 1001), "119.88": Fraction(120000, 1001)}


def parse_rate(value: Any) -> Fraction:
    """Parse '24', 24, 23.976, '24000/1001' or '29.97' into an exact positive Fraction (frames per second)."""
    if isinstance(value, bool):
        raise InputError("frame rate must be a number or a fraction string")
    if isinstance(value, Fraction):
        rate = value
    elif isinstance(value, int):
        rate = Fraction(value)
    elif isinstance(value, float):
        rate = _COMMON_DECIMALS.get(f"{value:g}") or _COMMON_DECIMALS.get(f"{value:.3f}".rstrip("0").rstrip(".")) or Fraction(value).limit_denominator(1001)
    elif isinstance(value, str):
        text = value.strip().lower().replace("fps", "").replace("df", "").replace("ndf", "").strip()
        try:
            if "/" in text:
                num, den = text.split("/", 1)
                rate = Fraction(int(num), int(den))
            elif text in _COMMON_DECIMALS:
                rate = _COMMON_DECIMALS[text]
            else:
                rate = Fraction(text).limit_denominator(1001)
        except (ValueError, ZeroDivisionError) as exc:
            raise InputError(f"cannot read frame rate {value!r}") from exc
    else:
        raise InputError(f"cannot read frame rate {value!r}")
    if rate <= 0:
        raise InputError("frame rate must be positive")
    return rate


def nominal_base(rate: Fraction) -> int:
    """Frames per timecode second: 24 for 23.976, 30 for 29.97, 60 for 59.94."""
    return NTSC_RATES.get(rate) or int(round(float(rate)))


def drop_count(rate: Fraction) -> int:
    """Frame numbers dropped per minute by drop-frame timecode; only 29.97-family rates qualify."""
    if rate in (Fraction(30000, 1001), Fraction(60000, 1001), Fraction(120000, 1001)):
        return 2 * nominal_base(rate) // 30
    return 0


def rate_text(rate: Fraction) -> str:
    return str(rate.numerator) if rate.denominator == 1 else f"{rate.numerator}/{rate.denominator}"


_TC = re.compile(r"^\s*(\d{1,2}):(\d{2}):(\d{2})([:;.])(\d{2,3})\s*$")


def tc_to_frames(tc: str, rate: Fraction, drop: bool = False) -> int:
    """Timecode string to a frame count from 00:00:00:00. Raises InputError for impossible timecode."""
    m = _TC.match(tc or "")
    if not m:
        raise InputError(f"unreadable timecode {tc!r}")
    hh, mm, ss, sep, ff = int(m[1]), int(m[2]), int(m[3]), m[4], int(m[5])
    base = nominal_base(rate)
    if sep == ";":
        drop = True
    if mm > 59 or ss > 59:
        raise InputError(f"timecode {tc!r} has minutes or seconds out of range")
    if ff >= base:
        raise InputError(f"timecode {tc!r} has frame {ff} but a {rate_text(rate)} fps count has only {base} frames per second")
    dropped = drop_count(rate) if drop else 0
    if drop and not dropped:
        raise InputError(f"drop-frame timecode is only defined for 29.97-family rates, not {rate_text(rate)} fps")
    if dropped and ss == 0 and mm % 10 != 0 and ff < dropped:
        raise InputError(f"drop-frame timecode {tc!r} does not exist: frames 0..{dropped - 1} are skipped at the start of this minute")
    total_minutes = 60 * hh + mm
    frames = ((hh * 3600 + mm * 60 + ss) * base) + ff
    return frames - dropped * (total_minutes - total_minutes // 10)


def frames_to_tc(frames: int, rate: Fraction, drop: bool = False) -> str:
    """Frame count to timecode; drop-frame uses ';' before the frame field, non-drop ':'."""
    if frames < 0:
        raise InputError("negative frame counts have no timecode")
    base = nominal_base(rate)
    dropped = drop_count(rate) if drop else 0
    if drop and not dropped:
        raise InputError(f"drop-frame timecode is only defined for 29.97-family rates, not {rate_text(rate)} fps")
    if dropped:
        per_minute = base * 60 - dropped
        per_ten = base * 600 - 9 * dropped
        d, rem = divmod(frames, per_ten)
        frames += 9 * dropped * d
        if rem > dropped:
            frames += dropped * ((rem - dropped) // per_minute)
    ff = frames % base
    secs = frames // base
    return f"{secs // 3600:02d}:{secs // 60 % 60:02d}:{secs % 60:02d}{';' if dropped else ':'}{ff:02d}"


def frames_to_seconds(frames: int | Fraction, rate: Fraction) -> Fraction:
    return Fraction(frames) / rate


def seconds_to_frames_exact(seconds: Fraction, rate: Fraction) -> Fraction:
    return Fraction(seconds) * rate


def quantise_cumulative(durations_s: list[float], fps: Fraction | float) -> list[int]:
    """Convert durations in seconds to whole frames without drift: each boundary is rounded once from the
    exact cumulative time, so the total matches the rounded sum and no per-item rounding error accumulates."""
    rate = Fraction(fps) if not isinstance(fps, Fraction) else fps
    edges = [Fraction(0)]
    for d in durations_s:
        edges.append(edges[-1] + Fraction(d).limit_denominator(1_000_000))
    frames = [int(math.floor(e * rate + Fraction(1, 2))) for e in edges]
    return [frames[i + 1] - frames[i] for i in range(len(durations_s))]


def snap(seconds: float, rate: Fraction) -> int:
    return int(math.floor(Fraction(seconds).limit_denominator(1_000_000) * rate + Fraction(1, 2)))


def ensure_object(data: Any, label: str = "input") -> dict[str, Any]:
    if not isinstance(data, dict):
        raise InputError(f"{label} root must be a JSON object")
    return data


def main_guard(fn) -> int:
    """Run fn() and map InputError / OSError to exit code 2 with a one-line message."""
    try:
        return fn()
    except ValueError as exc:  # InputError and schema failures from require_valid
        sys.stderr.write(f"error: {exc}\n")
        return 2
    except (OSError, KeyError, TypeError) as exc:
        sys.stderr.write(f"error: {type(exc).__name__}: {exc}\n")
        return 2

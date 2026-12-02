#!/usr/bin/env python3
"""Measure camera and parallax motion in decoded frames: global translation, zoom, rotation and residual flow.

For each pair of successive frames the picture is cut into tiles. Phase correlation gives each textured tile
a sub-pixel displacement. A similarity model (translation, scale, rotation about the picture centre) is fitted
to those displacements by least squares with one round of outlier rejection. The model's parameters are the
global camera movement; what it cannot explain (residual flow) is the sign of parallax, independent object
motion or deformation. Per frame pair the script reports translation in viewport widths per second, zoom as
percent scale change per second, rotation in degrees per second (positive clockwise on screen), residual
flow, the fraction of the picture that moves and the fraction of the periphery that moves, and across the run
the peaks, the 95th percentiles, the longest sustained stretch over each review trigger and the largest change
of speed between pairs.
Content motion is reported: a camera pan to the right moves the content left (negative x).
Review triggers are screening defaults for deciding what to inspect and offer an alternative for: translation
0.5 viewport widths a second, zoom 25% a second, rotation 30 degrees a second, 50% of the picture moving,
sustained for at least 1 s. They are not published limits and no figure certifies comfort. Override them with
--limits translation=0.3,zoom=15,rotation=20,coverage=0.4,sustain=0.5. With --screen-width-cm and
--distance-cm the translation is also given as visual angle per second (small-angle, centre of the field).
Limits of the method: motion over about a quarter of a tile per frame aliases (rate saturation is reported),
cuts and flashes break the model (cuts are detected and excluded), and tiles without texture carry no flow.

Usage:
  camera_motion_profile.py shot.mp4|shot.gif|FOLDER [--fps N | --durations ms,...] [--analysis-width 192]
        [--tile 32] [--limits translation=0.5,zoom=25,rotation=30,coverage=0.5,sustain=1.0]
        [--screen-width-cm W --distance-cm D] [--profile] [--output r.json [--force]]
  camera_motion_profile.py --self-test
Exit codes: 0 PASS or WARN, 2 invalid input or refused overwrite. Needs numpy and Pillow; ffmpeg for video.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _access_io import Timeline, composite_over, emit_json, finding, open_timeline, overall  # noqa: E402

DEFAULT_LIMITS = {"translation": 0.5, "zoom": 25.0, "rotation": 30.0, "coverage": 0.5, "sustain": 1.0}
MOVING_PX = 0.3  # a tile counts as moving above this displacement (analysis px per frame pair)


def _gray(rgba, background=(128, 128, 128)):
    import numpy as np
    rgb = composite_over(rgba, background).astype(np.float64)
    return rgb @ np.array([0.2126, 0.7152, 0.0722])


def tile_flow(prev, cur, tile=32):
    """Phase correlation per non-overlapping tile. Returns centres (x, y), displacement (u, v), peak, texture."""
    import numpy as np
    h, w = prev.shape
    ny, nx = h // tile, w // tile
    if ny < 2 or nx < 2:
        raise ValueError(f"picture {w}x{h} is too small for {tile}-px tiles; raise --analysis-width or lower --tile")
    window = np.outer(np.hanning(tile), np.hanning(tile))
    a = prev[:ny * tile, :nx * tile].reshape(ny, tile, nx, tile).transpose(0, 2, 1, 3)
    b = cur[:ny * tile, :nx * tile].reshape(ny, tile, nx, tile).transpose(0, 2, 1, 3)
    texture = a.std(axis=(2, 3))
    a = (a - a.mean(axis=(2, 3), keepdims=True)) * window
    b = (b - b.mean(axis=(2, 3), keepdims=True)) * window
    fa, fb = np.fft.fft2(a), np.fft.fft2(b)
    cross = fb * np.conj(fa)
    cross /= np.abs(cross) + 1e-9
    corr = np.fft.ifft2(cross).real
    flat = corr.reshape(ny, nx, -1)
    index = flat.argmax(axis=2)
    peak = flat.max(axis=2)
    py, px = np.divmod(index, tile)
    ii, jj = np.meshgrid(np.arange(ny), np.arange(nx), indexing="ij")

    def refine(axis_offset_fn):
        left = axis_offset_fn(-1)
        centre = peak
        right = axis_offset_fn(1)
        denom = left - 2 * centre + right
        return np.where(np.abs(denom) > 1e-12, 0.5 * (left - right) / np.where(np.abs(denom) > 1e-12, denom, 1.0), 0.0)

    def sample(dy, dx):
        return corr[ii, jj, (py + dy) % tile, (px + dx) % tile]
    sub_y = refine(lambda s: sample(s, 0))
    sub_x = refine(lambda s: sample(0, s))
    dy = py + sub_y
    dx = px + sub_x
    dy = np.where(dy >= tile / 2, dy - tile, dy)
    dx = np.where(dx >= tile / 2, dx - tile, dx)
    cx = (jj * tile + tile / 2.0)
    cy = (ii * tile + tile / 2.0)
    return cx, cy, dx, dy, peak, texture


def fit_similarity(cx, cy, u, v, centre):
    """Least squares for u = tx + a x' - b y', v = ty + b x' + a y'. Returns (tx, ty, a, b), residual vectors."""
    import numpy as np
    x, y = cx - centre[0], cy - centre[1]
    rows = np.zeros((2 * x.size, 4))
    rows[0::2, 0], rows[0::2, 2], rows[0::2, 3] = 1, x, -y
    rows[1::2, 1], rows[1::2, 2], rows[1::2, 3] = 1, y, x
    target = np.empty(2 * x.size)
    target[0::2], target[1::2] = u, v
    keep = np.ones(x.size, bool)
    params = np.zeros(4)
    for _ in range(2):
        mask = np.repeat(keep, 2)
        params, *_ = np.linalg.lstsq(rows[mask], target[mask], rcond=None)
        residual = target - rows @ params
        mag = np.hypot(residual[0::2], residual[1::2])
        mad = np.median(mag[keep]) + 1e-9
        keep = mag < max(0.5, 3.0 * mad)
        if keep.sum() < 4:
            break
    residual = target - rows @ params
    return params, np.hypot(residual[0::2], residual[1::2]), keep


def analyse(timeline, tile=32, limits=None, geometry=None, profile=False, background=(128, 128, 128)):
    import numpy as np
    limits = dict(DEFAULT_LIMITS, **(limits or {}))
    info = timeline.info
    frames = list(timeline)
    if len(frames) < 3:
        raise ValueError("at least three frames are needed")
    grays = [_gray(f[2], background) for f in frames]
    h, w = grays[0].shape
    centre = (w / 2.0, h / 2.0)
    rows, cuts = [], []
    for i in range(1, len(frames)):
        t0, t1 = frames[i - 1][0], frames[i][0]
        dt = max(t1 - t0, 1e-6) / 1000.0
        diff = float(np.abs(grays[i] - grays[i - 1]).mean()) / 255.0
        cx, cy, u, v, peak, texture = tile_flow(grays[i - 1], grays[i], tile)
        valid = (texture > 2.0) & (peak > 0.08)
        if diff > 0.25 or valid.sum() < 6:
            cuts.append({"t_ms": round(t1, 1), "mean_difference": round(diff, 3), "textured_tiles": int(valid.sum())})
            continue
        params, resid, keep = fit_similarity(cx[valid], cy[valid], u[valid], v[valid], centre)
        tx, ty, a, b = params
        mags = np.hypot(u[valid], v[valid])
        moving = mags > MOVING_PX
        peri = ((np.abs(cx[valid] - centre[0]) > w * 0.25) | (np.abs(cy[valid] - centre[1]) > h * 0.25))
        saturated = float((mags > tile * 0.4).mean())
        row = {"t_ms": t0, "dt_s": dt,
               "tx_vp_per_s": tx / w / dt, "ty_vp_per_s": ty / w / dt,
               "speed_vp_per_s": math.hypot(tx, ty) / w / dt,
               "zoom_pct_per_s": 100.0 * a / dt, "rotation_deg_per_s": math.degrees(b) / dt,
               "residual_px": float(np.sqrt(np.mean(resid[keep] ** 2))) if keep.any() else float("nan"),
               "residual_vp_per_s": float(np.median(resid)) / w / dt,
               "coverage": float(moving.mean()), "peripheral_coverage": float(moving[peri].mean()) if peri.any() else 0.0,
               "parallax_index": float(np.sqrt(np.mean(resid[keep] ** 2)) / (mags[moving].mean() + 1e-9)) if moving.any() and keep.any() else 0.0,
               "saturation": saturated, "tiles": int(valid.sum())}
        rows.append(row)
    if not rows:
        raise ValueError("no usable frame pairs: the picture has no texture or every pair is a cut")
    arr = lambda key: np.array([r[key] for r in rows])  # noqa: E731
    fps = info.get("fps") or 1000.0 * len(frames) / max(frames[-1][0] + frames[-1][1], 1.0)
    summary = {}
    for key in ("speed_vp_per_s", "zoom_pct_per_s", "rotation_deg_per_s", "coverage", "peripheral_coverage", "parallax_index", "residual_px"):
        data = np.abs(arr(key)) if key in ("zoom_pct_per_s", "rotation_deg_per_s") else arr(key)
        summary[key] = {"max": float(np.nanmax(data)), "p95": float(np.nanpercentile(data, 95)), "mean": float(np.nanmean(data))}
    speeds = arr("speed_vp_per_s")
    times = arr("t_ms")
    change = np.abs(np.diff(speeds)) / np.maximum(np.diff(times) / 1000.0, 1e-6) if len(speeds) > 1 else np.zeros(1)
    summary["peak_speed_change_vp_per_s2"] = float(change.max()) if change.size else 0.0

    def sustained(mask):
        best, run, start, best_at = 0.0, 0.0, None, None
        for r, flag in zip(rows, mask):
            if flag:
                start = r["t_ms"] if start is None else start
                run += r["dt_s"]
                if run > best:
                    best, best_at = run, start
            else:
                run, start = 0.0, None
        return best, best_at

    big = arr("coverage") >= limits["coverage"]
    triggers = {"translation": np.abs(speeds) >= limits["translation"],
                "zoom": np.abs(arr("zoom_pct_per_s")) >= limits["zoom"],
                "rotation": np.abs(arr("rotation_deg_per_s")) >= limits["rotation"]}
    findings = []
    sustained_report = {}
    for name, mask in triggers.items():
        seconds, at = sustained(mask & big)
        sustained_report[name] = {"sustained_s": round(seconds, 3), "starts_ms": at, "limit": limits[name]}
        if seconds >= limits["sustain"]:
            findings.append(finding("WARN", f"{name}-review-trigger",
                                    f"{name} stays at or above {limits[name]} over {limits['coverage']:.0%} of the picture for {seconds:.2f} s "
                                    f"from {at:.0f} ms: inspect it at full size and offer a still, cut or fade alternative",
                                    sustained_s=round(seconds, 3), starts_ms=at))
    sat = float(np.mean(arr("saturation")))
    if sat > 0.15:
        findings.append(finding("WARN", "rate-saturation", "many tiles move faster than the method can follow; the figures under-read the motion. "
                                "Use a higher --analysis-width or a higher frame rate", saturated_tile_fraction=round(sat, 3)))
    if cuts:
        findings.append(finding("WARN", "cuts-excluded", f"{len(cuts)} frame pairs look like cuts or have too little texture and were left out of the model",
                                first=cuts[:5]))
    if summary["parallax_index"]["p95"] > 0.5 and summary["coverage"]["p95"] > 0.3:
        findings.append(finding("WARN", "parallax-or-independent-motion",
                                "much of the movement is not explained by one camera model: parallax layers, moving objects or deformation. "
                                "Check the layers separately and offer a flattened reduced form", parallax_index_p95=round(summary["parallax_index"]["p95"], 3)))
    angular = None
    if geometry:
        width_cm, dist_cm = geometry
        field_deg = 2 * math.degrees(math.atan(width_cm / (2 * dist_cm)))
        angular = {"screen_width_deg": round(field_deg, 2), "peak_translation_deg_per_s": round(summary["speed_vp_per_s"]["max"] * field_deg, 2),
                   "p95_translation_deg_per_s": round(summary["speed_vp_per_s"]["p95"] * field_deg, 2),
                   "note": "small-angle estimate at the centre of the field; angular speed is lower toward the edges"}
    report = {"tool": "camera_motion_profile", "source": info["source"], "frames": len(frames), "pairs_used": len(rows),
              "analysis_px": [w, h], "tile_px": tile, "fps": round(fps, 3), "limits": limits, "summary": summary,
              "sustained_over_trigger": sustained_report, "angular": angular, "findings": findings, "status": overall(findings),
              "convention": "content motion; positive rotation is clockwise on screen; zoom is percent scale change per second",
              "notes": ["review triggers are screening defaults, not published limits; no figure certifies comfort"] + list(info.get("notes", []))}
    if profile:
        step = max(1, len(rows) // 300)
        report["profile"] = [{k: (round(v, 5) if isinstance(v, float) else v) for k, v in r.items()} for r in rows[::step]]
    return report


def parse_limits(text):
    limits = {}
    for part in text.split(","):
        key, _, value = part.partition("=")
        key = key.strip()
        if key not in DEFAULT_LIMITS:
            raise ValueError(f"unknown limit {key!r}; use translation, zoom, rotation, coverage or sustain")
        limits[key] = float(value)
    return limits


# ---------------------------------------------------------------- self test

def _texture(w, h, seed=3):
    import numpy as np
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal((h, w))
    f = np.fft.fft2(noise)
    fy, fx = np.meshgrid(np.fft.fftfreq(h), np.fft.fftfreq(w), indexing="ij")
    f *= np.exp(-(fx ** 2 + fy ** 2) / (2 * 0.06 ** 2))
    img = np.fft.ifft2(f).real
    img = (img - img.min()) / (img.max() - img.min())
    return img * 255.0


def synth_frames(w=192, h=144, count=12, pan=(0.0, 0.0), zoom=0.0, rotate_deg=0.0, ms=100.0, fps=None):
    """Frames of a textured plane moved by a known similarity per frame: content translates by pan px, scales by (1+zoom), rotates clockwise."""
    import numpy as np
    from PIL import Image
    base = Image.fromarray(_texture(w * 2, h * 2).astype(np.uint8)).convert("L")
    frames = []
    cx, cy = w * 2 / 2.0, h * 2 / 2.0
    for i in range(count):
        s = (1 + zoom) ** i
        th = math.radians(rotate_deg * i)
        # output pixel (x, y) in the w x h view samples the base at the inverse of: p' = s R (p - c) + c + pan*i
        ox, oy = w / 2.0, h / 2.0
        c, sn = math.cos(th), math.sin(th)
        # inverse map: q = R^-1 (p - c_out - pan*i)/s + c_base
        a, b = c / s, sn / s
        coeffs = (a, b, cx - a * (ox + pan[0] * i) - b * (oy + pan[1] * i),
                  -b, a, cy + b * (ox + pan[0] * i) - a * (oy + pan[1] * i))
        view = base.transform((w, h), Image.AFFINE, coeffs, resample=Image.BICUBIC)
        arr = np.asarray(view.convert("RGBA"), dtype=np.uint8).copy()
        frames.append((i * ms, ms, arr))
    return Timeline({"source": "synthetic", "format": "synthetic", "source_size": [w, h], "analysis_size": [w, h], "plays": 1, "fps": 1000.0 / ms}, iter(frames))


def _self_test():
    pan = analyse(synth_frames(pan=(-2.0, 1.0), count=10))
    ref = pan["summary"]["speed_vp_per_s"]["mean"]
    expected = math.hypot(2.0, 1.0) / 192 / 0.1
    assert abs(ref - expected) / expected < 0.08, (ref, expected)
    zoom = analyse(synth_frames(zoom=0.02, count=10))
    z = zoom["summary"]["zoom_pct_per_s"]["mean"]
    assert abs(z - 20.0) < 3.0, z
    rot = analyse(synth_frames(rotate_deg=1.0, count=10))
    r = rot["summary"]["rotation_deg_per_s"]["mean"]
    assert abs(r - 10.0) < 1.5, r
    still = analyse(synth_frames(count=6))
    assert still["summary"]["coverage"]["max"] == 0.0 and still["status"] == "PASS"
    fast = analyse(synth_frames(pan=(-8.0, 0.0), count=14), limits={"translation": 0.3, "sustain": 0.5})
    assert any(f["code"] == "translation-review-trigger" for f in fast["findings"]), fast["findings"]
    return {"status": "PASS", "checks": [f"pan {ref:.3f} vp/s (expected {expected:.3f})", f"zoom {z:.1f} %/s (expected 20)",
                                          f"rotation {r:.2f} deg/s (expected 10)", "still shot zero", "fast pan trigger"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("input", nargs="?")
    parser.add_argument("--input", dest="input_flag")
    parser.add_argument("--fps", type=float)
    parser.add_argument("--durations")
    parser.add_argument("--pattern", default="*.png")
    parser.add_argument("--analysis-width", type=int, default=192)
    parser.add_argument("--tile", type=int, default=32)
    parser.add_argument("--limits", help="review triggers, e.g. translation=0.5,zoom=25,rotation=30,coverage=0.5,sustain=1.0")
    parser.add_argument("--screen-width-cm", type=float)
    parser.add_argument("--distance-cm", type=float)
    parser.add_argument("--profile", action="store_true", help="include per-pair figures (at most 300)")
    parser.add_argument("--output")
    parser.add_argument("--pretty", action="store_true", help="accepted for compatibility; reports are always indented")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            emit_json(_self_test())
            return 0
        source = args.input_flag or args.input
        if not source:
            parser.error("give an input or --self-test")
        if (args.screen_width_cm is None) != (args.distance_cm is None):
            raise ValueError("give both --screen-width-cm and --distance-cm, or neither")
        durations = [float(v) for v in args.durations.split(",")] if args.durations else None
        timeline = open_timeline(source, fps=args.fps, durations=durations, pattern=args.pattern, analysis_width=args.analysis_width)
        geometry = (args.screen_width_cm, args.distance_cm) if args.screen_width_cm else None
        report = analyse(timeline, args.tile, parse_limits(args.limits) if args.limits else None, geometry, args.profile)
        emit_json(report, args.output, args.force, sources=[source])
        return 0
    except (ValueError, FileExistsError, FileNotFoundError, RuntimeError) as exc:
        sys.stderr.write(f"camera_motion_profile: {exc}\n")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

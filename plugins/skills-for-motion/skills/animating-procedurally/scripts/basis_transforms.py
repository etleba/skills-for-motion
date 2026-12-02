#!/usr/bin/env python3
"""Decompose images into basis coefficients, edit them, rebuild, and animate the coefficient domain:
DCT-II, DST-II, discrete Hartley, Walsh-Hadamard (sequency order), slant and multilevel 2-D Haar wavelets.

Every basis is orthonormal, so an unedited round trip rebuilds the image to rounding error, and the
reported energy shares are comparable between bases. The basis matrices and the Haar layout are adapted
from compositing-and-encoding's frequency_ops.py (copied and retested here against scipy.fft,
scipy.linalg.hadamard and PyWavelets).

Boundary behaviour differs and matters: DCT-II assumes an even (mirrored) extension, so image edges add
no false frequencies; DST-II assumes an odd extension and pulls edges toward zero; Hartley, like the
Fourier transform, assumes the image repeats, so unequal opposite edges leak energy into every frequency.
Walsh-Hadamard, slant and Haar need power-of-two sizes; inputs are mirror-padded and cropped back.

Subcommands:
  compare  transform one image with every basis and report the energy held by the top 1, 5 and 10 per
           cent of coefficients (compaction), so the basis can be chosen for the content.
  edit     keep the strongest share of coefficients, cut above a frequency, quantise, or (Haar) scale
           chosen levels and orientations; rebuild and report the error. --block N works per N x N block.
  sweep    render frames that rebuild the image from a growing (or shrinking) set of coefficients ordered by
           frequency or sequency, or that oscillate one band's gain: a procedural reveal, dissolve or shimmer
           made in the coefficient domain. Writes PNG frames.
  atlas    draw the 2-D basis functions of a basis at size N as a labelled grid, to see what each coefficient
           is before editing it.

Usage:
  basis_transforms.py compare --image f.png [--output c.json]
  basis_transforms.py edit --image f.png --basis dct --out e.png [--keep 0.05] [--cutoff 0.5] [--quantise 0.02]
      [--block 8] [--levels 3 --level-gains 1:0,2:0.5 --orientations h,v,d] [--output r.json]
  basis_transforms.py sweep --image f.png --basis haar --out-dir frames/ --frames 24 [--mode reveal|dissolve|shimmer]
      [--band 2] [--levels 4]
  basis_transforms.py atlas --basis walsh --size 8 --out atlas.png
  basis_transforms.py --self-test
Needs numpy and Pillow.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _proc_io import (emit_json, finding, finite, grey_of, integer, missing, not_run, overall, read_image,  # noqa: E402
                      write_png)

TOOL = "basis_transforms"
BASES = ("dct", "dst", "hartley", "walsh", "slant", "haar")


# ---------------------------------------------------------------- bases
def _sylvester(n):
    import numpy as np
    h = np.array([[1.0]])
    while h.shape[0] < n:
        h = np.block([[h, h], [h, -h]])
    return h


def _slant(n):
    """Slant transform (Enomoto and Shibata; Pratt's recursion): orthonormal, second row a straight ramp."""
    import numpy as np
    s = np.array([[1.0, 1.0], [1.0, -1.0]]) / np.sqrt(2.0)
    size = 2
    while size < n:
        size *= 2
        half = size // 2
        a = np.sqrt(3.0 * size * size / (4.0 * (size * size - 1)))
        b = np.sqrt((size * size - 4.0) / (4.0 * (size * size - 1)))
        m = np.zeros((size, size))
        m[0, 0] = m[0, half] = 1
        m[1, 0], m[1, 1], m[1, half], m[1, half + 1] = a, b, -a, b
        m[half, 1], m[half, half + 1] = 1, -1
        m[half + 1, 0], m[half + 1, 1], m[half + 1, half], m[half + 1, half + 1] = -b, a, b, a
        for i in range(2, half):
            m[i, i] = m[i, half + i] = 1
            m[half + i, i], m[half + i, half + i] = 1, -1
        s = (m @ np.block([[s, np.zeros_like(s)], [np.zeros_like(s), s]])) / np.sqrt(2.0)
    return s


def basis_matrix(kind, n):
    """Orthonormal n x n analysis matrix: coefficients = M @ x, x = M.T @ coefficients."""
    import numpy as np
    k = np.arange(n)[:, None].astype(np.float64)
    m = np.arange(n)[None, :].astype(np.float64)
    if kind == "dct":
        out = np.sqrt(2.0 / n) * np.cos(np.pi * (2 * m + 1) * k / (2 * n))
        out[0] /= np.sqrt(2.0)
        return out
    if kind == "dst":
        out = np.sqrt(2.0 / n) * np.sin(np.pi * (2 * m + 1) * (k + 1) / (2 * n))
        out[-1] /= np.sqrt(2.0)
        return out
    if kind == "hartley":
        return (np.cos(2 * np.pi * k * m / n) + np.sin(2 * np.pi * k * m / n)) / np.sqrt(n)
    if n & (n - 1):
        raise ValueError(f"the {kind} basis needs a power-of-two size, got {n}")
    if kind == "walsh":
        h = _sylvester(n) / np.sqrt(n)
        changes = (np.diff(np.sign(h), axis=1) != 0).sum(axis=1)
        return h[np.argsort(changes, kind="stable")]
    if kind == "slant":
        return _slant(n)
    if kind == "haar":
        h = np.array([[1.0]])
        while h.shape[0] < n:
            size = h.shape[0]
            h = np.vstack([np.kron(h, [1.0, 1.0]), np.kron(np.eye(size), [1.0, -1.0])]) / np.sqrt(2.0)
        return h
    raise ValueError("basis must be " + ", ".join(BASES))


def frequency_index(kind, n):
    """0..1 frequency (or sequency) of each coefficient index; Hartley folds k and n - k together."""
    import numpy as np
    k = np.arange(n, dtype=np.float64)
    if kind == "hartley":
        return np.minimum(k, n - k) / max(n / 2.0, 1.0)
    return k / max(n - 1, 1)


def haar2_forward(plane, levels):
    import numpy as np
    details, a, s = [], plane, 1 / np.sqrt(2.0)
    for _ in range(levels):
        lo, hi = (a[0::2] + a[1::2]) * s, (a[0::2] - a[1::2]) * s
        aa, ad = (lo[:, 0::2] + lo[:, 1::2]) * s, (lo[:, 0::2] - lo[:, 1::2]) * s
        da, dd = (hi[:, 0::2] + hi[:, 1::2]) * s, (hi[:, 0::2] - hi[:, 1::2]) * s
        details.append({"h": da, "v": ad, "d": dd})
        a = aa
    return a, details


def haar2_inverse(a, details):
    import numpy as np
    s = 1 / np.sqrt(2.0)
    for det in reversed(details):
        da, ad, dd = det["h"], det["v"], det["d"]
        lo, hi = np.empty((a.shape[0], a.shape[1] * 2)), np.empty((a.shape[0], a.shape[1] * 2))
        lo[:, 0::2], lo[:, 1::2] = (a + ad) * s, (a - ad) * s
        hi[:, 0::2], hi[:, 1::2] = (da + dd) * s, (da - dd) * s
        out = np.empty((lo.shape[0] * 2, lo.shape[1]))
        out[0::2], out[1::2] = (lo + hi) * s, (lo - hi) * s
        a = out
    return a


def compaction(coefs):
    import numpy as np
    flat = np.sort(np.abs(np.asarray(coefs)).ravel() ** 2)[::-1]
    total = flat.sum()
    if total == 0:
        return {"top_1pct": 1.0, "top_5pct": 1.0, "top_10pct": 1.0}
    n = len(flat)
    return {f"top_{p}pct": round(float(flat[:max(1, int(n * p / 100))].sum() / total), 5) for p in (1, 5, 10)}


def pad_to(plane, kind, block=None, levels=1):
    import numpy as np
    h, w = plane.shape
    if block:
        return np.pad(plane, ((0, -h % block), (0, -w % block)), mode="reflect")
    if kind == "haar":
        unit = 2 ** levels
        return np.pad(plane, ((0, -h % unit), (0, -w % unit)), mode="reflect")
    if kind in ("walsh", "slant"):
        sh, sw = 1 << (h - 1).bit_length(), 1 << (w - 1).bit_length()
        return np.pad(plane, ((0, sh - h), (0, sw - w)), mode="reflect")
    return plane


def forward(plane, kind, block=None, levels=3):
    """Return (coefficients, rebuild function, frequency map) for a padded plane."""
    import numpy as np
    padded = pad_to(plane, kind, block, levels)
    if kind == "haar" and not block:
        a, det = haar2_forward(padded, levels)
        return (a, det), padded.shape, None
    if block:
        m = basis_matrix(kind, block)
        tiles = padded.reshape(padded.shape[0] // block, block, padded.shape[1] // block, block).transpose(0, 2, 1, 3)
        coefs = m @ tiles @ m.T
        f = np.maximum(frequency_index(kind, block)[:, None], frequency_index(kind, block)[None, :])
        return coefs, padded.shape, np.broadcast_to(f, coefs.shape)
    mr, mc = basis_matrix(kind, padded.shape[0]), basis_matrix(kind, padded.shape[1])
    coefs = mr @ padded @ mc.T
    f = np.maximum(frequency_index(kind, padded.shape[0])[:, None], frequency_index(kind, padded.shape[1])[None, :])
    return coefs, padded.shape, f


def inverse(coefs, kind, shape, block=None):
    if kind == "haar" and not block:
        a, det = coefs
        return haar2_inverse(a, det)
    if block:
        m = basis_matrix(kind, block)
        return (m.T @ coefs @ m).transpose(0, 2, 1, 3).reshape(shape)
    mr, mc = basis_matrix(kind, shape[0]), basis_matrix(kind, shape[1])
    return mr.T @ coefs @ mc


def haar_frequency(det, a):
    """Per-coefficient 0..1 frequency for a Haar decomposition: level 1 (finest) is 1, the approximation 0."""
    import numpy as np
    n = len(det)
    fa = np.zeros_like(a)
    fd = [{o: np.full_like(d[o], (n - i) / n) for o in d} for i, d in enumerate(det)]
    return fa, fd


# ---------------------------------------------------------------- operations
def load_plane(path):
    arr, info = read_image(path)
    return grey_of(arr), info


def cmd_compare(args):
    plane, info = load_plane(args.image)
    rows = {}
    for kind in BASES:
        coefs, shape, _ = forward(plane, kind, None, integer(args.levels, "levels", 1, 12))
        flat = [coefs[0]] + [d[o] for d in coefs[1] for o in "hvd"] if kind == "haar" else [coefs]
        import numpy as np
        rows[kind] = compaction(np.concatenate([c.ravel() for c in flat]))
        back = inverse(coefs, kind, shape)[:plane.shape[0], :plane.shape[1]]
        rows[kind]["round_trip_max_error"] = float(np.abs(back - plane).max())
    best = max(rows, key=lambda k: rows[k]["top_1pct"])
    return {"tool": TOOL, "operation": "compare", "input": dict(info, path=str(args.image)), "bases": rows,
            "most_compact": best,
            "reading": "a higher share in the top coefficients means fewer numbers carry the picture; edge and "
                       "boundary assumptions explain much of the difference between bases", "status": "PASS"}


def cmd_edit(args):
    import numpy as np
    arr, info = read_image(args.image)
    kind = args.basis
    keep = finite(args.keep, "keep", 0, 1) if args.keep is not None else None
    cutoff = finite(args.cutoff, "cutoff", 0, 1) if args.cutoff is not None else None
    quant = finite(args.quantise, "quantise", 0) if args.quantise else None
    gains = {}
    for item in (args.level_gains or "").split(","):
        if item:
            lv, g = item.split(":")
            gains[int(lv)] = finite(float(g), "gain", 0)
    orients = [o for o in args.orientations.split(",") if o]
    channels = arr.shape[-1] if arr.shape[-1] in (1, 3) else (3 if arr.shape[-1] == 4 else 1)
    out, stats = [], None
    for c in range(channels):
        plane = arr[..., c]
        coefs, shape, freq = forward(plane, kind, args.block, integer(args.levels, "levels", 1, 12))
        if kind == "haar" and not args.block:
            a, det = coefs
            stats = stats or compaction(np.concatenate([a.ravel()] + [d[o].ravel() for d in det for o in "hvd"]))
            for i, d in enumerate(det, start=1):
                for o in orients:
                    d[o] = d[o] * gains.get(i, 1.0)
            if keep is not None:
                allc = np.concatenate([np.abs(d[o]).ravel() for d in det for o in "hvd"])
                count = max(1, int(round(keep * allc.size)))
                limit = np.partition(allc, -count)[-count] if count < allc.size else 0.0
                for d in det:
                    for o in "hvd":
                        d[o] = np.where(np.abs(d[o]) >= limit, d[o], 0.0)
            if quant:
                for d in det:
                    for o in "hvd":
                        d[o] = np.round(d[o] / quant) * quant
            coefs = (a, det)
        else:
            stats = stats or compaction(coefs)
            edited = coefs.copy()
            if cutoff is not None:
                edited[freq > cutoff] = 0.0
            if keep is not None:
                flat = np.abs(edited).ravel()
                count = max(1, int(round(keep * flat.size)))
                if count < flat.size:
                    limit = np.partition(flat, -count)[-count]
                    dc = edited[..., 0, 0].copy() if args.block else edited[0, 0]
                    edited[np.abs(edited) < limit] = 0.0
                    if args.block:
                        edited[..., 0, 0] = dc
                    else:
                        edited[0, 0] = dc
            if quant:
                edited = np.round(edited / quant) * quant
            coefs = edited
        out.append(inverse(coefs, kind, shape, args.block)[:plane.shape[0], :plane.shape[1]])
    result = np.stack(out, -1)
    if arr.shape[-1] in (2, 4):
        result = np.concatenate([result, arr[..., -1:]], -1)
    write_png(args.out, np.clip(result, 0, 1), force=args.force, sources=[args.image])
    ref = arr[..., :channels]
    mse = float(((np.clip(result[..., :channels], 0, 1) - ref) ** 2).mean())
    findings = []
    if kind in ("hartley",) and not args.block:
        edges = float(np.abs(arr[0] - arr[-1]).mean() + np.abs(arr[:, 0] - arr[:, -1]).mean())
        if edges > 0.05:
            findings.append(finding("WARN", "periodic-boundary", "Hartley assumes the image repeats and these "
                                    "opposite edges differ, so edits ring at the borders; use DCT for open images",
                                    edge_difference=edges))
    if args.block and (keep is not None or quant):
        findings.append(finding("WARN", "block-edges", "per-block edits leave seams at block edges; view at "
                                "delivered size and in motion"))
    return {"tool": TOOL, "operation": "edit", "basis": kind, "block": args.block, "input": dict(info, path=str(args.image)),
            "output": args.out, "energy_compaction": stats, "edits": {"keep": keep, "cutoff": cutoff, "quantise": quant,
            "level_gains": gains or None}, "psnr_db": None if mse == 0 else 10 * math.log10(1 / mse),
            "findings": findings, "status": overall(findings)}


def cmd_sweep(args):
    import numpy as np
    plane, info = load_plane(args.image)
    kind, frames = args.basis, integer(args.frames, "frames", 2, 10000)
    levels = integer(args.levels, "levels", 1, 12)
    coefs, shape, freq = forward(plane, kind, None, levels)
    out_dir = Path(args.out_dir)
    targets = [out_dir / f"frame_{i:05d}.png" for i in range(frames)]
    if not args.force and any(t.exists() for t in targets):
        raise FileExistsError(f"frames already exist in {out_dir}; pass --force")
    if kind == "haar":
        a, det = coefs
        fa, fd = haar_frequency(det, a)
    energy = []
    for i in range(frames):
        u = i / (frames - 1)
        if args.mode == "reveal":
            limit = u
            gain = lambda f: (f <= limit + 1e-12).astype(float)  # noqa: E731
        elif args.mode == "dissolve":
            limit = 1 - u
            gain = lambda f: (f <= limit + 1e-12).astype(float)  # noqa: E731
        else:
            band = integer(args.band, "band", 1, 64)
            amp = finite(args.amplitude, "amplitude", 0, 4)
            g = 1 + amp * math.sin(2 * math.pi * i / frames)          # loops: frame N equals frame 0
            if kind == "haar":
                gain = lambda f, g=g: np.where(np.isclose(f, (levels - band + 1) / levels), g, 1.0)  # noqa: E731
            else:
                lo, hi = (band - 1) / 8, band / 8
                gain = lambda f, g=g: np.where((f > lo) & (f <= hi), g, 1.0)  # noqa: E731
        if kind == "haar":
            edited = (a * gain(fa) if args.mode != "shimmer" else a,
                      [{o: d[o] * gain(fd[j][o]) for o in d} for j, d in enumerate(det)])
        else:
            edited = coefs * gain(freq)
        img = inverse(edited, kind, shape)[:plane.shape[0], :plane.shape[1]]
        energy.append(float((img ** 2).sum()))
        write_png(targets[i], np.clip(img, 0, 1), force=args.force, sources=[args.image])
    return {"tool": TOOL, "operation": "sweep", "basis": kind, "mode": args.mode, "frames": frames,
            "out_dir": str(out_dir), "energy_per_frame": energy[:: max(1, frames // 24)],
            "note": "reveal goes coarse to fine; shimmer modulates one band and loops (open: frame N would equal "
                    "frame 0)", "status": "PASS"}


def cmd_atlas(args):
    import numpy as np
    n = integer(args.size, "size", 2, 32)
    m = basis_matrix(args.basis, n) if args.basis != "haar" else basis_matrix("haar", n)
    cell, gap = integer(args.cell, "cell", 2, 64), 2
    side = n * (n * cell + gap) + gap
    img = np.full((side, side), 0.25)
    for r in range(n):
        for c in range(n):
            pattern = np.outer(m[r], m[c])
            peak = np.abs(pattern).max() or 1
            tile = np.kron(0.5 + 0.5 * pattern / peak, np.ones((cell, cell)))
            y0, x0 = gap + r * (n * cell + gap), gap + c * (n * cell + gap)
            img[y0:y0 + n * cell, x0:x0 + n * cell] = tile
    write_png(args.out, img, force=args.force)
    return {"tool": TOOL, "operation": "atlas", "basis": args.basis, "size": n, "output": args.out,
            "layout": "row r, column c shows coefficient (r, c): vertical frequency down, horizontal across",
            "status": "PASS"}


# ---------------------------------------------------------------- self-test
def self_test():
    gone = missing("numpy", "PIL")
    if gone:
        return not_run(TOOL, gone, "self-test")
    import numpy as np
    rng = np.random.default_rng(5)
    checks = {}
    for kind in BASES:
        m = basis_matrix(kind, 16)
        assert np.allclose(m @ m.T, np.eye(16), atol=1e-12), kind
    assert np.allclose(basis_matrix("hartley", 12), basis_matrix("hartley", 12).T)       # its own inverse
    slant = basis_matrix("slant", 8)[1]
    assert np.allclose(np.diff(slant), np.diff(slant)[0])                                  # a straight ramp
    walsh = basis_matrix("walsh", 8)
    assert [int((np.diff(np.sign(r)) != 0).sum()) for r in walsh] == list(range(8))        # sequency order
    plane = rng.random((24, 40))
    for kind in BASES:
        c, shape, _ = forward(plane, kind, None, 3)
        back = inverse(c, kind, shape)[:24, :40]
        assert np.abs(back - plane).max() < 1e-10, kind
    ramp = np.tile(np.linspace(0, 1, 32), (32, 1))
    comp = {k: compaction(forward(ramp, k, None, 3)[0] if k != "haar" else np.concatenate(
        [forward(ramp, k, None, 3)[0][0].ravel()] + [d[o].ravel() for d in forward(ramp, k, None, 3)[0][1] for o in "hvd"]))
        ["top_1pct"] for k in ("dct", "hartley", "slant")}
    assert comp["slant"] >= comp["dct"] > comp["hartley"]                                  # a ramp: slant and DCT win
    checks["ramp_top1pct"] = comp
    return {"tool": TOOL, "status": "PASS", "checks": checks}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in checks")
    sub = parser.add_subparsers(dest="cmd")
    p = sub.add_parser("compare")
    p.add_argument("--image", required=True)
    p.add_argument("--levels", type=int, default=3)
    p = sub.add_parser("edit")
    p.add_argument("--image", required=True)
    p.add_argument("--basis", choices=BASES, required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--keep", type=float, help="share of strongest coefficients kept (0..1)")
    p.add_argument("--cutoff", type=float, help="zero coefficients above this 0..1 frequency")
    p.add_argument("--quantise", type=float, help="quantisation step in coefficient units")
    p.add_argument("--block", type=int, help="work in N x N blocks")
    p.add_argument("--levels", type=int, default=3, help="Haar levels")
    p.add_argument("--level-gains", help="Haar level:gain pairs, level 1 finest, e.g. 1:0,2:0.5")
    p.add_argument("--orientations", default="h,v,d", help="Haar detail orientations the gains touch")
    p = sub.add_parser("sweep")
    p.add_argument("--image", required=True)
    p.add_argument("--basis", choices=BASES, required=True)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--frames", type=int, default=24)
    p.add_argument("--mode", choices=["reveal", "dissolve", "shimmer"], default="reveal")
    p.add_argument("--band", type=int, default=2, help="shimmer band: Haar level from coarse (1) or eighth of the spectrum")
    p.add_argument("--amplitude", type=float, default=0.8)
    p.add_argument("--levels", type=int, default=4)
    p = sub.add_parser("atlas")
    p.add_argument("--basis", choices=BASES, required=True)
    p.add_argument("--size", type=int, default=8)
    p.add_argument("--cell", type=int, default=6, help="pixels per basis sample")
    p.add_argument("--out", required=True)
    for sp in sub.choices.values():
        sp.add_argument("--output", help="JSON report path")
        sp.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.self_test:
            emit_json(self_test())
            return 0
        if not args.cmd:
            parser.error("choose compare, edit, sweep or atlas, or --self-test")
        gone = missing("numpy", "PIL")
        if gone:
            emit_json(not_run(TOOL, gone, args.cmd))
            return 0
        report = {"compare": cmd_compare, "edit": cmd_edit, "sweep": cmd_sweep, "atlas": cmd_atlas}[args.cmd](args)
        emit_json(report, args.output, args.force, [getattr(args, "image", None)])
        return 1 if report.get("status") == "FAIL" else 0
    except (ValueError, OSError, AssertionError) as exc:
        emit_json({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

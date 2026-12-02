#!/usr/bin/env python3
"""Make, check and compare the frame sequences a procedural renderer delivers, and run a renderer inside
explicit limits.

A manifest lists every frame's path, SHA-256, size and duration in whole ticks of a rational timebase
(for example 1/24000 s), so durations add up exactly and never drift as floats do. It is the boundary
between any renderer and whatever reads its frames.

Subcommands:
  build    scan a folder of frames into a manifest (assets/frame-manifest.schema.json): natural sort order,
           hashes, decoded size and mode, a constant duration from --fps (a rational such as 24000/1001) or
           per-frame ticks from --durations, and the exact total.
  check    follow a manifest into its files: existence, hash, PNG chunk CRCs and zlib stream, a full decode,
           size against the declared canvas and the other frames, positive whole-tick durations and the
           declared total, duplicate paths, identical neighbours (holds that could be merged) and blank frames.
           Also reads the earlier list form {"frames": [{"id", "path", "duration_us", "sha256"}]}.
  run      run a renderer command with {out_dir}, {seed}, {width}, {height} and {frames} filled in, a timeout,
           a minimal environment (PATH and the system root, plus PYTHONHASHSEED=0, TZ=UTC, LC_ALL=C, plus
           variables you name with --env), and limits on file count and bytes; captures the exit code and
           the end of stdout and stderr; then builds and checks the manifest. A non-zero exit, a timeout, an
           output over the limits or a failed check is a FAIL.
  compare  two manifests (or two folders): per-frame hashes, and for frames that differ the largest pixel
           difference, PSNR and SSIM (Gaussian window, sigma 1.5), to tell bit-identical, numerically
           equivalent and visibly different renders apart, for example the same seed on two machines.

Usage:
  frame_manifest.py build --frames-dir out/ --fps 24 --output manifest.json [--pattern "*.png"] [--force]
  frame_manifest.py check --input manifest.json [--output report.json]
  frame_manifest.py run --command "python render.py --out {out_dir} --seed {seed}" --out-dir out/
      --fps 24 [--seed 7] [--timeout 600] [--max-files 10000] [--max-bytes 2e9] [--env NAME] [--force]
  frame_manifest.py compare --a m1.json --b m2.json [--tolerance 0.5] [--output c.json]
  frame_manifest.py --self-test
Needs Pillow for decoding and numpy for compare; the hash and container checks run without them.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import struct
import subprocess
import sys
import zlib
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

from _proc_io import (emit_json, finding, finite, integer, load_json, missing, overall, read_image,  # noqa: E402
                      sha256_file, write_text)
from _schema_check import require_valid  # noqa: E402

TOOL = "frame_manifest"


def natural(path):
    return [int(t) if t.isdigit() else t.lower() for t in re.split(r"(\d+)", Path(path).name)]


def png_integrity(data):
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return False, "bad-signature"
    pos, idat, ihdr, iend = 8, [], False, False
    while pos + 12 <= len(data):
        length = int.from_bytes(data[pos:pos + 4], "big")
        ctype = data[pos + 4:pos + 8]
        end = pos + 12 + length
        if end > len(data):
            return False, "truncated-chunk"
        payload = data[pos + 8:pos + 8 + length]
        if (zlib.crc32(ctype + payload) & 0xFFFFFFFF) != int.from_bytes(data[pos + 8 + length:end], "big"):
            return False, "crc-mismatch"
        if ctype == b"IHDR":
            ihdr = length == 13
        elif ctype == b"IDAT":
            idat.append(payload)
        elif ctype == b"IEND":
            iend = True
            break
        pos = end
    if not (ihdr and iend and idat):
        return False, "missing-required-chunk"
    try:
        zlib.decompress(b"".join(idat))
    except zlib.error:
        return False, "idat-decompress"
    return True, "png-crc-zlib"


def header_size(data):
    if data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) >= 24:
        return struct.unpack(">II", data[16:24])
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return struct.unpack("<HH", data[6:10])
    return None


def parse_rate(text):
    try:
        rate = Fraction(str(text))
    except (ValueError, ZeroDivisionError) as exc:
        raise ValueError("fps must be a positive number or ratio such as 24000/1001") from exc
    if rate <= 0:
        raise ValueError("fps must be positive")
    return rate


# ---------------------------------------------------------------- build
def frames_base(manifest, manifest_dir):
    """Frame paths are relative to frames_dir, which is relative to the manifest file."""
    return Path(manifest_dir) / manifest.get("frames_dir", ".")


def build(folder, pattern, fps, durations=None, manifest_path=None):
    folder = Path(folder)
    paths = sorted((p for p in folder.glob(pattern) if p.is_file()), key=natural)
    if not paths:
        raise ValueError(f"no frames match {pattern} in {folder}")
    rate = parse_rate(fps)
    timebase = 1 / rate
    ticks = [1] * len(paths)
    if durations is not None:
        if len(durations) != len(paths):
            raise ValueError(f"{len(durations)} durations for {len(paths)} frames")
        ticks = [integer(d, "duration ticks", 1) for d in durations]
    frames, sizes = [], set()
    for p, t in zip(paths, ticks):
        data = p.read_bytes()
        row = {"path": p.relative_to(folder).as_posix(), "duration_ticks": t, "sha256": sha256_file(p),
               "bytes": len(data)}
        hs = header_size(data)
        if hs:
            row["width"], row["height"] = int(hs[0]), int(hs[1])
            sizes.add(hs)
        frames.append(row)
    total = sum(ticks) * timebase
    canvas = list(next(iter(sizes))) if len(sizes) == 1 else None
    manifest = {"timebase": f"{timebase.numerator}/{timebase.denominator}", "fps": f"{rate.numerator}/{rate.denominator}",
                "frames": frames, "total_ticks": sum(ticks),
                "total_seconds": f"{total.numerator}/{total.denominator}"}
    if canvas:
        manifest["canvas"] = canvas
    if manifest_path is not None:
        manifest["frames_dir"] = Path(os.path.relpath(folder.resolve(), Path(manifest_path).resolve().parent)).as_posix()
    return manifest


# ---------------------------------------------------------------- check
def from_legacy(spec):
    """The earlier list form: durations in microseconds become ticks of 1/1,000,000 s."""
    frames = []
    for i, f in enumerate(spec.get("frames", spec.get("items", []))):
        if not isinstance(f, dict):
            raise ValueError(f"frame {i} must be an object")
        dur = f.get("duration_us")
        if dur is None and f.get("duration") is not None:
            dur = finite(f["duration"], "duration") * 1_000_000
        row = {"path": f.get("path"), "duration_ticks": int(round(finite(dur, "duration_us"))) if dur is not None else None,
               "id": str(f.get("id", i)),
               "missing_fields": [k for k in spec.get("required_fields", ["id"]) if f.get(k) in (None, "", [])
                                  and not (k == "path" and f.get(k) is None)]}
        if f.get("sha256"):
            row["sha256"] = f["sha256"]
        frames.append(row)
    out = {"timebase": "1/1000000", "frames": frames, "legacy": True, "required_fields": spec.get("required_fields", ["id"])}
    if spec.get("expected_total_duration_us") is not None:
        out["total_ticks"] = int(spec["expected_total_duration_us"])
    return out


def check(manifest, base):
    legacy = "duration_us" in json.dumps(manifest.get("frames", manifest.get("items", []))[:1]) or "items" in manifest
    if legacy:
        manifest = from_legacy(manifest)
        base = Path(manifest.get("base_dir", base))
    else:
        require_valid(manifest, "frame-manifest.schema.json")
    timebase = Fraction(manifest["timebase"])
    findings, rows, seen, sizes, modes = [], [], set(), {}, set()
    decode = not missing("PIL")
    pixels = []
    total = 0
    for i, f in enumerate(manifest["frames"]):
        label = f.get("id", f.get("path", str(i)))
        if legacy:
            gone = f.get("missing_fields")
            if gone:
                findings.append(finding("FAIL", "missing-fields", f"frame {i} misses required fields", fields=gone))
        t = f.get("duration_ticks")
        if t is None:
            findings.append(finding("FAIL", "no-duration", f"{label}: no duration"))
        elif t <= 0:
            findings.append(finding("FAIL", "nonpositive-duration", f"{label}: duration must be positive"))
        else:
            total += t
        row = {"frame": label}
        path = f.get("path")
        if not path:
            rows.append(row)
            continue
        if path in seen:
            findings.append(finding("FAIL", "duplicate-path", f"{path} appears twice"))
        seen.add(path)
        p = Path(path)
        p = p if p.is_absolute() else base / p
        if not p.exists():
            findings.append(finding("FAIL", "missing-frame-file", "frame file does not exist", frame=label, path=str(p)))
            rows.append(row)
            continue
        data = p.read_bytes()
        digest = sha256_file(p)
        row.update(sha256=digest, bytes=len(data))
        if f.get("sha256") and f["sha256"].lower() != digest:
            findings.append(finding("FAIL", "hash-mismatch", "frame hash differs from the manifest; it was "
                                    "re-rendered or altered", frame=label))
        if data.startswith(b"\x89PNG"):
            ok, mode = png_integrity(data)
            row["container"] = mode
            if not ok:
                findings.append(finding("FAIL", "container-integrity", "PNG structure is damaged", frame=label, why=mode))
                rows.append(row)
                continue
        if decode:
            try:
                arr, info = read_image(p)
            except Exception as exc:                      # noqa: BLE001 - any decoder failure is a finding
                findings.append(finding("FAIL", "decode-failure", "the decoder rejected the frame", frame=label,
                                        error=str(exc)))
                rows.append(row)
                continue
            size = (arr.shape[1], arr.shape[0])
            sizes.setdefault(size, []).append(label)
            modes.add((info["mode"], arr.shape[-1]))
            row.update(width=size[0], height=size[1], mode=info["mode"])
            pixels.append((label, arr))
        rows.append(row)
    if len(sizes) > 1:
        findings.append(finding("FAIL" if not legacy else "WARN", "dimension-drift", "frames differ in size",
                                sizes={f"{w}x{h}": len(v) for (w, h), v in sizes.items()}))
    if manifest.get("canvas") and sizes and set(sizes) != {tuple(manifest["canvas"])}:
        findings.append(finding("FAIL", "canvas-mismatch", "decoded size differs from the declared canvas",
                                canvas=manifest["canvas"]))
    if len(modes) > 1:
        findings.append(finding("WARN", "mode-drift", "frames mix pixel modes or channel counts (alpha appearing "
                                "or vanishing mid-sequence)", modes=[list(m) for m in modes]))
    if manifest.get("total_ticks") is not None and total != manifest["total_ticks"]:
        findings.append(finding("FAIL", "duration-sum", "frame durations do not add up to the declared total",
                                actual=total, expected=manifest["total_ticks"]))
    holds, blanks = [], []
    if pixels:
        import numpy as np
        for (la, a), (lb, b) in zip(pixels, pixels[1:]):
            if a.shape == b.shape and np.array_equal(a, b):
                holds.append([la, lb])
        for label, a in pixels:
            if float(a.max() - a.min()) == 0.0:
                blanks.append(label)
    if holds:
        findings.append(finding("PASS", "identical-neighbours", "consecutive frames are identical; they can be one "
                                "longer exposure if the format allows", pairs=holds[:20]))
    if blanks:
        findings.append(finding("WARN", "blank-frames", "frames of a single flat value; a render may have failed "
                                "silently", frames=blanks[:20]))
    seconds = total * timebase
    return {"tool": TOOL, "operation": "check", "frames": len(manifest["frames"]), "total_ticks": total,
            "total_seconds": float(seconds), "decoded": decode, "per_frame": rows, "findings": findings,
            "status": overall(findings)}


# ---------------------------------------------------------------- run
def run_renderer(args):
    out_dir = Path(args.out_dir)
    if out_dir.exists() and any(out_dir.iterdir()) and not args.force:
        raise FileExistsError(f"{out_dir} is not empty; pass --force to render into it")
    out_dir.mkdir(parents=True, exist_ok=True)
    env = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "SystemRoot", "TEMP", "TMP", "HOME", "USERPROFILE")
           if k in os.environ}
    env.update(PYTHONHASHSEED="0", TZ="UTC", LC_ALL="C")
    for name in args.env or []:
        if name in os.environ:
            env[name] = os.environ[name]
    command = args.command.format(out_dir=str(out_dir), seed=args.seed, width=args.width, height=args.height,
                                  frames=args.frames)
    import shlex
    argv = command if sys.platform == "win32" else shlex.split(command)
    findings = []
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=args.timeout, env=env)
        code, out, err = done.returncode, done.stdout, done.stderr
    except subprocess.TimeoutExpired as exc:
        code, out, err = None, exc.stdout or "", exc.stderr or ""
        findings.append(finding("FAIL", "timeout", "the renderer did not finish in time", timeout=args.timeout))
    if isinstance(out, bytes):
        out, err = out.decode(errors="replace"), err.decode(errors="replace")
    if code not in (0, None):
        findings.append(finding("FAIL", "renderer-exit", "the renderer exited with an error", exit_code=code))
    files = [p for p in out_dir.rglob("*") if p.is_file()]
    volume = sum(p.stat().st_size for p in files)
    if len(files) > args.max_files or volume > args.max_bytes:
        findings.append(finding("FAIL", "output-limit", "the renderer wrote more than the limits allow",
                                files=len(files), bytes=volume))
    report = {"tool": TOOL, "operation": "run", "command": command, "exit_code": code, "stdout_tail": out[-2000:],
              "stderr_tail": err[-2000:], "files": len(files), "bytes": volume,
              "environment_keys": sorted(env)}
    if code == 0 and not findings:
        manifest_path = out_dir.parent / (out_dir.name + ".manifest.json")
        manifest = build(out_dir, args.pattern, args.fps, manifest_path=manifest_path)
        write_text(manifest_path, json.dumps(manifest, indent=2, sort_keys=True) + "\n", args.force)
        checked = check(manifest, frames_base(manifest, manifest_path.parent))
        report.update(manifest=str(manifest_path), check_status=checked["status"])
        findings.extend(f for f in checked["findings"] if f["status"] != "PASS")
        if args.frames and len(manifest["frames"]) != args.frames:
            findings.append(finding("FAIL", "frame-count", "the renderer wrote a different number of frames",
                                    expected=args.frames, written=len(manifest["frames"])))
    report.update(findings=findings, status=overall(findings))
    return report


# ---------------------------------------------------------------- compare
def ssim(a, b, sigma=1.5):
    """Mean SSIM on luma in 0..1 with a Gaussian window (Wang et al. 2004; K1 0.01, K2 0.03)."""
    import numpy as np
    radius = int(3.5 * sigma + 0.5)
    x = np.arange(-radius, radius + 1)
    g = np.exp(-x * x / (2 * sigma * sigma))
    g /= g.sum()

    def blur(img):
        pad = np.pad(img, radius, mode="reflect")
        tmp = sum(g[i] * pad[:, i:i + img.shape[1]] for i in range(len(g)))
        return sum(g[i] * tmp[i:i + img.shape[0], :] for i in range(len(g)))
    c1, c2 = 0.01 ** 2, 0.03 ** 2
    mu_a, mu_b = blur(a), blur(b)
    va = blur(a * a) - mu_a ** 2
    vb = blur(b * b) - mu_b ** 2
    cov = blur(a * b) - mu_a * mu_b
    s = ((2 * mu_a * mu_b + c1) * (2 * cov + c2)) / ((mu_a ** 2 + mu_b ** 2 + c1) * (va + vb + c2))
    return float(s[radius:-radius, radius:-radius].mean()) if min(a.shape) > 2 * radius else float(s.mean())


def compare(ma, base_a, mb, base_b, tolerance_levels):
    import numpy as np
    from _proc_io import grey_of
    fa, fb = ma["frames"], mb["frames"]
    findings, rows = [], []
    if len(fa) != len(fb):
        findings.append(finding("FAIL", "frame-count", "the renders have different frame counts", a=len(fa), b=len(fb)))
    if Fraction(ma["timebase"]) * sum(f["duration_ticks"] for f in fa) != Fraction(mb["timebase"]) * sum(f["duration_ticks"] for f in fb):
        findings.append(finding("FAIL", "duration", "the renders have different total durations"))
    identical = 0
    for a, b in zip(fa, fb):
        pa, pb = base_a / a["path"], base_b / b["path"]
        ha, hb = sha256_file(pa), sha256_file(pb)
        if ha == hb:
            identical += 1
            continue
        ia, _ = read_image(pa)
        ib, _ = read_image(pb)
        if ia.shape != ib.shape:
            rows.append({"a": a["path"], "b": b["path"], "verdict": "different size"})
            continue
        diff = np.abs(ia - ib)
        mse = float((diff ** 2).mean())
        row = {"a": a["path"], "b": b["path"], "max_difference_levels": float(diff.max() * 255),
               "psnr_db": math.inf if mse == 0 else 10 * math.log10(1.0 / mse),
               "ssim": ssim(grey_of(ia), grey_of(ib))}
        row["verdict"] = "pixel-identical (container differs)" if mse == 0 else \
            ("within tolerance" if row["max_difference_levels"] <= tolerance_levels else "visibly different")
        rows.append(row)
    worst = [r for r in rows if r["verdict"] in ("visibly different", "different size")]
    if worst:
        findings.append(finding("FAIL", "renders-differ", "frames differ beyond the tolerance: the render is not "
                                "reproducible under these conditions; compare seeds, versions, thread counts and "
                                "float settings", frames=len(worst)))
    elif rows:
        findings.append(finding("WARN", "not-bit-identical", "frames differ in bytes but stay within the tolerance; "
                                "acceptable for review, not for cache reuse by hash", frames=len(rows)))
    return {"tool": TOOL, "operation": "compare", "frames_compared": min(len(fa), len(fb)), "bit_identical": identical,
            "differing": rows[:200], "findings": findings, "status": overall(findings),
            "psnr_ssim_meaning": "PSNR and SSIM locate numerical drift; they do not say whether a reader notices it"}


# ---------------------------------------------------------------- self-test
def self_test():
    import tempfile
    gone = missing("numpy", "PIL")
    if gone:
        return {"tool": TOOL, "status": "NOT RUN", "missing": gone}
    import numpy as np
    from _proc_io import write_png
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        (tmp / "a").mkdir()
        for i in range(6):
            img = np.zeros((16, 24, 3))
            img[:, : 4 * i] = 1.0
            write_png(tmp / "a" / f"f{i}.png", img if i != 3 else np.zeros((16, 24, 3)) + (0.5 if i == 3 else 0))
        write_png(tmp / "a" / "f10.png", np.ones((16, 24, 3)))
        m = build(tmp / "a", "*.png", "24000/1001")
        assert [f["path"] for f in m["frames"]][-1] == "f10.png" and m["total_seconds"] == "7007/24000"
        c = check(m, tmp / "a")
        assert c["status"] == "WARN" and c["total_ticks"] == 7          # blank frames: f0, f3, f10
        beside = build(tmp / "a", "*.png", "24", manifest_path=tmp / "a.manifest.json")
        assert beside["frames_dir"] == "a" and check(beside, frames_base(beside, tmp))["total_ticks"] == 7
        broken = dict(m, frames=[dict(f) for f in m["frames"]])
        broken["frames"][1]["sha256"] = "0" * 64
        broken["total_ticks"] = 9
        codes = {f["code"] for f in check(broken, tmp / "a")["findings"]}
        assert {"hash-mismatch", "duration-sum"} <= codes
        data = (tmp / "a" / "f2.png").read_bytes()
        (tmp / "a" / "f2.png").write_bytes(data[:-20])
        assert any(f["code"] == "container-integrity" for f in check(m, tmp / "a")["findings"])
        (tmp / "a" / "f2.png").write_bytes(data)
        legacy = check({"frames": [{"id": "f000", "path": None, "duration_us": 41667},
                                   {"id": "f001", "path": None, "duration_us": 41667}],
                        "required_fields": ["id", "duration_us"], "expected_total_duration_us": 83334}, tmp)
        assert legacy["status"] == "PASS" and legacy["total_ticks"] == 83334
        (tmp / "b").mkdir()
        for f in m["frames"]:
            (tmp / "b" / f["path"]).write_bytes((tmp / "a" / f["path"]).read_bytes())
        img = np.zeros((16, 24, 3))
        img[:, :8] = 1.0
        img[5, 5] = 0.99
        write_png(tmp / "b" / "f2.png", img, force=True)
        cmp = compare(m, tmp / "a", build(tmp / "b", "*.png", "24000/1001"), tmp / "b", 3.0)
        assert cmp["bit_identical"] == 6 and cmp["status"] == "WARN"          # one pixel 2.55 levels off
        strict = compare(m, tmp / "a", build(tmp / "b", "*.png", "24000/1001"), tmp / "b", 1.0)
        assert strict["status"] == "FAIL"
        flat = np.random.default_rng(1).random((40, 40))
        assert abs(ssim(flat, flat) - 1) < 1e-12 and ssim(flat, 1 - flat) < 0
        script = tmp / "render.py"
        script.write_text("import sys, os, zlib, struct\nout=sys.argv[1]\n"
                          "def png(w,h,v):\n"
                          " raw=b''.join(b'\\x00'+bytes([(v+9*x)%256 for x in range(w)]) for _ in range(h))\n"
                          " def ch(t,d): return struct.pack('>I',len(d))+t+d+struct.pack('>I',zlib.crc32(t+d))\n"
                          " return b'\\x89PNG\\r\\n\\x1a\\n'+ch(b'IHDR',struct.pack('>IIBBBBB',w,h,8,0,0,0,0))+ch(b'IDAT',zlib.compress(raw))+ch(b'IEND',b'')\n"
                          "for i in range(4): open(os.path.join(out,f'r{i}.png'),'wb').write(png(8,8,40*i+10))\n")
        ns = argparse.Namespace(command=f'"{sys.executable}" "{script}" {{out_dir}}', out_dir=str(tmp / "r"), seed=1,
                                width=8, height=8, frames=4, timeout=60, max_files=100, max_bytes=1e6, env=[],
                                pattern="*.png", fps="24", force=False)
        rr = run_renderer(ns)
        assert rr["status"] == "PASS" and rr["exit_code"] == 0, rr
    return {"tool": TOOL, "status": "PASS", "checks": {"ntsc_total_seconds": m["total_seconds"]}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in checks")
    sub = parser.add_subparsers(dest="cmd")
    p = sub.add_parser("build")
    p.add_argument("--frames-dir", required=True)
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--fps", required=True, help="frames per second, a number or ratio such as 24000/1001")
    p.add_argument("--durations", help="JSON file with a list of per-frame durations in ticks")
    p.add_argument("--output", required=True)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("check")
    p.add_argument("--input", required=True)
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("run")
    p.add_argument("--command", required=True, help="renderer command with {out_dir} {seed} {width} {height} {frames}")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--fps", required=True)
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--width", type=int, default=0)
    p.add_argument("--height", type=int, default=0)
    p.add_argument("--frames", type=int, default=0, help="expected frame count (0 = do not check)")
    p.add_argument("--timeout", type=float, default=600)
    p.add_argument("--max-files", type=int, default=100000)
    p.add_argument("--max-bytes", type=float, default=20e9)
    p.add_argument("--env", action="append", help="also pass this environment variable through (repeatable)")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("compare")
    p.add_argument("--a", required=True, help="manifest JSON or frame folder")
    p.add_argument("--b", required=True)
    p.add_argument("--fps", default="24", help="frame rate when a folder is given")
    p.add_argument("--tolerance", type=float, default=0.5, help="largest difference, in 8-bit levels, still equivalent")
    p.add_argument("--output")
    p.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.self_test:
            emit_json(self_test())
            return 0
        if not args.cmd:
            parser.error("choose build, check, run or compare, or --self-test")
        if args.cmd == "build":
            durations = json.loads(Path(args.durations).read_text(encoding="utf-8-sig")) if args.durations else None
            manifest = build(args.frames_dir, args.pattern, args.fps, durations, manifest_path=args.output)
            path = write_text(args.output, json.dumps(manifest, indent=2, sort_keys=True) + "\n", args.force)
            emit_json({"tool": TOOL, "operation": "build", "output": path, "frames": len(manifest["frames"]),
                       "total_seconds": manifest["total_seconds"], "status": "PASS"})
            return 0
        if args.cmd == "check":
            manifest = load_json(args.input)
            report = check(manifest, frames_base(manifest, Path(args.input).resolve().parent))
        elif args.cmd == "run":
            report = run_renderer(args)
        else:
            sides = []
            for side in (args.a, args.b):
                p = Path(side)
                if p.is_dir():
                    sides.append((build(p, "*.png", args.fps), p))
                else:
                    m = load_json(p)
                    sides.append((m, frames_base(m, p.resolve().parent)))
            report = compare(sides[0][0], sides[0][1], sides[1][0], sides[1][1], finite(args.tolerance, "tolerance", 0))
        emit_json(report, args.output, args.force, [getattr(args, "input", None)])
        return 1 if report.get("status") == "FAIL" else 0
    except (ValueError, OSError, KeyError, AssertionError) as exc:
        emit_json({"tool": TOOL, "status": "FAIL", "error": str(exc), "error_type": type(exc).__name__})
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

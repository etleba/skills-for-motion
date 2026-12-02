#!/usr/bin/env python3
"""Proof a look through its delivery paths: what resizing, bit depth, chroma subsampling, sharpening and
real codecs do to the approved frame, measured against the master at the same size.

Subcommands
  proof     apply one or more delivery chains to a master frame (or a short sequence) and compare each
            result with the master resized to the same size, unquantised: CIEDE2000 (mean, 95th percentile,
            maximum), survival of fine and mid detail, banding with and without dither, ringing, edge width,
            noise, and per protected region (text, faces, logos) the colour error and the edge contrast
            kept. Writes each delivered frame and a comparison sheet. Chain steps, in the order given:
              scale:WxH            linear-light, premultiplied resize (filter from --filter)
              sharpen:AMOUNT:SIGMA unsharp mask on luma, to see what output sharpening adds
              bits:N | bits:Nd     quantise to N bits, without or with triangular dither
              chroma:420 | 422     BT.709 Y'CbCr round trip with subsampled chroma (12-bit planes)
              encode:CODEC:Q       a real encode and decode through ffmpeg (h264, hevc, vp9, av1 with CRF Q;
                                   mjpeg with q:v Q), 8-bit 4:2:0 BT.709 limited range converted in numpy
  coverage  check that every required delivery or display condition has a proof whose evidence file exists
            and decodes, recording each file's SHA-256; a status with no evidence is a warning.

Usage
  output_proof.py proof (--master m.png | --frames dir [--pattern *.png]) [--encoding srgb]
                        [--primaries srgb|display-p3|rec2020|acescg] --chain "scale:960x540,bits:8"
                        [--chain ...] [--filter lanczos3] [--protect title=x,y,w,h ...] [--outdir dir/]
                        [--sheet s.png] [--zoom x,y,w,h] [--fps 24] [--ffmpeg PATH] [--output r.json] [--force]
  output_proof.py coverage --spec proofs.json [--output r.json] [--force]
  output_proof.py --self-test
Coverage spec: {"required_conditions": [...], "proofs": [{"condition", "status", "evidence_path"}],
"base_dir": "."}. Encodes that cannot run (no ffmpeg, encoder missing) are reported NOT RUN, never passed.
Regions are in master pixels and are scaled with the frame. Needs numpy and Pillow; encodes need ffmpeg.
"""
from __future__ import annotations

import argparse
import io
import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import _look_image as li  # noqa: E402
import quality_diagnosis as qd  # noqa: E402
from _look_io import (emit_json, finding, list_frames, load_json, overall, parse_named, parse_region,  # noqa: E402
                      parse_size, read_image, sha256_file, write_bytes, write_image)
from _schema_check import require_valid  # noqa: E402

CODECS = {"h264": ("libx264", ["-preset", "medium", "-crf"]), "hevc": ("libx265", ["-preset", "medium", "-crf"]),
          "vp9": ("libvpx-vp9", ["-b:v", "0", "-crf"]), "av1": ("libaom-av1", ["-b:v", "0", "-cpu-used", "6", "-crf"]),
          "mjpeg": ("mjpeg", ["-q:v"])}


def parse_chain(text):
    steps = []
    for raw in text.split(","):
        parts = raw.strip().split(":")
        kind = parts[0]
        if kind == "scale" and len(parts) == 2:
            steps.append(("scale", parse_size(parts[1])))
        elif kind == "sharpen" and len(parts) == 3:
            steps.append(("sharpen", (float(parts[1]), float(parts[2]))))
        elif kind == "bits" and len(parts) == 2 and parts[1].rstrip("d").isdigit():
            n = int(parts[1].rstrip("d"))
            if not 4 <= n <= 16:
                raise ValueError("bits must be 4..16")
            steps.append(("bits", (n, parts[1].endswith("d"))))
        elif kind == "chroma" and len(parts) == 2 and parts[1] in ("420", "422"):
            steps.append(("chroma", parts[1]))
        elif kind == "encode" and len(parts) == 3 and parts[1] in CODECS:
            steps.append(("encode", (parts[1], parts[2])))
        else:
            raise ValueError(f"cannot read chain step {raw!r}")
    if not steps:
        raise ValueError("empty chain")
    return steps


def _even(codes):
    h, w = codes.shape[:2]
    return np.pad(codes, ((0, h % 2), (0, w % 2), (0, 0)), mode="edge")


def encode_roundtrip(frames, codec, quality, ffmpeg, fps):
    """Encode frames (encoded R'G'B' 0..1) as 8-bit 4:2:0 BT.709 limited range and decode them back."""
    encoder, args = CODECS[codec]
    h, w = frames[0].shape[:2]
    padded = [_even(np.clip(f, 0, 1)) for f in frames]
    ph, pw = padded[0].shape[:2]
    raw = b"".join(b"".join(p.tobytes() for p in li.rgb_to_planes(f)) for f in padded)
    with tempfile.TemporaryDirectory() as tmp:
        clip = Path(tmp) / ("clip.mkv" if codec != "mjpeg" else "clip.avi")
        command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "yuv420p",
                   "-s", f"{pw}x{ph}", "-r", str(fps), "-i", "-", "-c:v", encoder, *args, str(quality),
                   "-pix_fmt", "yuv420p", "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709",
                   "-color_trc", "bt709", str(clip)]
        run = subprocess.run(command, input=raw, capture_output=True)
        if run.returncode != 0 or not clip.exists():
            raise RuntimeError(run.stderr.decode(errors="replace")[-400:] or "encoder failed")
        size = clip.stat().st_size
        decode = subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(clip), "-f", "rawvideo",
                                 "-pix_fmt", "yuv420p", "-"], capture_output=True)
        data = np.frombuffer(decode.stdout, np.uint8)
    frame_size = pw * ph * 3 // 2
    if data.size < frame_size * len(frames):
        raise RuntimeError(f"decoder returned {data.size // frame_size} of {len(frames)} frames")
    out = []
    for i in range(len(frames)):
        flat = data[i * frame_size:(i + 1) * frame_size]
        y = flat[:pw * ph].reshape(ph, pw)
        cb = flat[pw * ph:pw * ph + (pw // 2) * (ph // 2)].reshape(ph // 2, pw // 2)
        cr = flat[pw * ph + (pw // 2) * (ph // 2):].reshape(ph // 2, pw // 2)
        out.append(li.planes_to_rgb([y, cb, cr])[:h, :w])
    return out, size


def run_chain(frames_lin, alphas, steps, filter_name, ffmpeg, fps, rng):
    """frames_lin: linear sRGB frames. Returns (delivered code frames, size, notes, bytes or None)."""
    lin, alpha = list(frames_lin), list(alphas)
    codes = [np.clip(li.srgb_encode(np.clip(f, 0, None)), 0, None) for f in lin]
    size, notes, nbytes = lin[0].shape[1::-1], [], None
    for kind, value in steps:
        if kind == "scale":
            out = []
            for i, c in enumerate(codes):
                small, a = li.resize_premultiplied(li.srgb_decode(c), alpha[i], value[0], value[1], filter_name)
                out.append(np.clip(li.srgb_encode(np.clip(small, 0, None)), 0, None))
                alpha[i] = a
            codes, size = out, value
        elif kind == "sharpen":
            amount, sigma = value
            out = []
            for c in codes:
                y = c @ li.LUMA
                out.append(c + (amount * (y - li.gaussian_blur(y, sigma)))[..., None])
            codes = out
        elif kind == "bits":
            n, dither = value
            top = 2 ** n - 1
            codes = [np.round(np.clip(c, 0, 1) * top + ((rng.random(c.shape) - rng.random(c.shape)) if dither else 0))
                     .clip(0, top) / top for c in codes]
        elif kind == "chroma":
            sub = (2, 2) if value == "420" else (2, 1)
            out = []
            for c in codes:
                h, w = c.shape[:2]
                planes = li.rgb_to_planes(_even(np.clip(c, 0, 1)), "bt709", "tv", sub, 12)
                out.append(li.planes_to_rgb(planes, "bt709", "tv", sub, 12)[:h, :w])
            codes = out
        elif kind == "encode":
            if ffmpeg is None:
                return None, size, ["NOT RUN: no ffmpeg found"], None
            codec, quality = value
            try:
                codes, nbytes = encode_roundtrip(codes, codec, quality, ffmpeg, fps)
            except RuntimeError as exc:
                return None, size, [f"NOT RUN: {codec} encode failed: {exc}"], None
    return [np.clip(c, 0, 1) for c in codes], size, notes, nbytes


def band_rms(codes, fine=1.0, mid=4.0):
    y = codes @ li.LUMA
    low, meso, micro = li.band_split(y, fine, mid)
    return float(micro.std()), float(meso.std())


def compare(delivered, reference, regions):
    lab_d = li.lab_from_linear(li.srgb_decode(delivered))
    lab_r = li.lab_from_linear(li.srgb_decode(reference))
    de = li.delta_e2000(lab_r, lab_d)
    micro_d, meso_d = band_rms(delivered)
    micro_r, meso_r = band_rms(reference)
    out = {"de2000_mean": float(de.mean()), "de2000_p95": float(np.percentile(de, 95)), "de2000_max": float(de.max()),
           "micro_survival": micro_d / micro_r if micro_r > 1e-5 else None,
           "meso_survival": meso_d / meso_r if meso_r > 1e-5 else None, "regions": {}}
    for name, (x, y, w, h) in regions.items():
        sel = (slice(y, y + h), slice(x, x + w))
        gd = li.gradient_magnitude(delivered[sel] @ li.LUMA).mean()
        gr = li.gradient_magnitude(reference[sel] @ li.LUMA).mean()
        out["regions"][name] = {"de2000_p95": float(np.percentile(de[sel], 95)),
                                "edge_contrast_kept": float(gd / gr) if gr > 1e-6 else None}
    return out


def _scaled_regions(regions, master_size, size):
    sx, sy = size[0] / master_size[0], size[1] / master_size[1]
    out = {}
    for name, (x, y, w, h) in regions.items():
        nx, ny = int(math.floor(x * sx)), int(math.floor(y * sy))
        out[name] = (nx, ny, max(2, int(math.ceil(w * sx))), max(2, int(math.ceil(h * sy))))
    return out


def proof_command(args):
    if bool(args.master) == bool(args.frames):
        raise ValueError("give --master or --frames")
    paths = [Path(args.master)] if args.master else list_frames(args.frames, args.pattern)
    lin_frames, alphas = [], []
    gamut = None
    for p in paths:
        array, info = read_image(p)
        if array.shape[-1] == 1:
            array = np.repeat(array, 3, axis=-1)
        lin = li.decode(array[..., :3], "linear" if info["bits"] == "float" else args.encoding)
        if args.primaries != "srgb":
            lin = li.linear_convert(lin, args.primaries, "srgb")
            outside = float(np.mean(np.any((lin < -1e-4) | (lin > 1 + 1e-4), axis=-1)))
            gamut = max(gamut or 0.0, outside)
        lin_frames.append(np.clip(lin, 0, None))
        alphas.append(array[..., 3] if array.shape[-1] == 4 else None)
    if len({f.shape for f in lin_frames}) != 1:
        raise ValueError("frames differ in size")
    master_size = lin_frames[0].shape[1::-1]
    regions = {k: parse_region(v, lin_frames[0].shape) for k, v in parse_named(args.protect, "protect").items()}
    ffmpeg = li.find_ffmpeg(args.ffmpeg)
    rng = np.random.default_rng(0)
    findings, chains, cells = [], [], []
    zoom = parse_region(args.zoom, lin_frames[0].shape) if args.zoom else (next(iter(regions.values())) if regions else None)
    for index, text in enumerate(args.chain):
        steps = parse_chain(text)
        delivered, size, notes, nbytes = run_chain(lin_frames, alphas, steps, args.filter, ffmpeg, args.fps, rng)
        row = {"chain": text, "size": list(size), "notes": notes}
        if delivered is None:
            row["status"] = "NOT RUN"
            chains.append(row)
            continue
        reference = [np.clip(li.srgb_encode(np.clip(li.resize_premultiplied(f, a, size[0], size[1], args.filter)[0]
                                                    if tuple(size) != tuple(master_size) else f, 0, None)), 0, 1)
                     for f, a in zip(lin_frames, alphas)]
        scaled = _scaled_regions(regions, master_size, size)
        per = [compare(d, r, scaled) for d, r in zip(delivered, reference)]
        worst = int(np.argmax([p["de2000_p95"] for p in per]))
        mean = lambda key: round(float(np.mean([p[key] for p in per if p[key] is not None])), 4) \
            if any(p[key] is not None for p in per) else None
        sym_d, sym_r = qd.symptoms(li.srgb_decode(delivered[worst])), qd.symptoms(li.srgb_decode(reference[worst]))
        ref_levels = (reference[worst][..., :3] @ li.LUMA) * 255.0
        added = li.added_overshoot(ref_levels, (delivered[worst][..., :3] @ li.LUMA) * 255.0,
                                   li.strong_edges(ref_levels / 255.0, percentile=90.0))
        row.update({"status": "RUN", "frames": len(delivered), "bytes": nbytes,
                    "bits_per_pixel": round(nbytes * 8 / (size[0] * size[1] * len(delivered)), 4) if nbytes else None,
                    "de2000_mean": mean("de2000_mean"), "de2000_p95": mean("de2000_p95"),
                    "de2000_max": round(max(p["de2000_max"] for p in per), 3), "worst_frame": worst,
                    "micro_survival": mean("micro_survival"), "meso_survival": mean("meso_survival"),
                    "banding": sym_d["banding"], "ringing_added_vs_reference": added,
                    "edge_width_px": [sym_r["edge_width_median_px"], sym_d["edge_width_median_px"]],
                    "regions": {k: {kk: (round(vv, 4) if vv is not None else None) for kk, vv in v.items()}
                                for k, v in per[worst]["regions"].items()}})
        label = f"{index + 1}: {text}"
        if row["de2000_p95"] is not None and row["de2000_p95"] > 3.0:
            findings.append(finding("WARN", "visible-change", f"chain {label} changes the frame visibly (p95 CIEDE2000 "
                                    f"{row['de2000_p95']:.1f}); look at the worst frame", chain=text))
        if row["micro_survival"] is not None and row["micro_survival"] < 0.5:
            findings.append(finding("WARN", "fine-detail-lost", f"chain {label} keeps {row['micro_survival']:.0%} of fine "
                                    "detail; texture or grain that carries the look will not survive it", chain=text))
        if added["overshoot_share"] is not None and added["overshoot_share"] > 0.25 and added["overshoot_p95_levels"] >= 4:
            findings.append(finding("WARN", "ringing", f"chain {label} adds overshoot beside edges (p95 "
                                    f"{added['overshoot_p95_levels']:.1f} levels over the reference); sharpen less, "
                                    "sharpen last, or use a softer kernel", chain=text))
        b = sym_d["banding"]
        if b["plateau_median_px"] and b["plateau_median_px"] >= 8 and not b["dither_present"]:
            findings.append(finding("WARN", "banding", f"chain {label} bands smooth gradients; add dither or bits",
                                    chain=text))
        for name, r in row["regions"].items():
            if (r["de2000_p95"] or 0) > 3.0 or (r["edge_contrast_kept"] is not None and r["edge_contrast_kept"] < 0.8):
                findings.append(finding("WARN", "protected-region", f"{name} changes or loses edge contrast in chain "
                                        f"{label}", chain=text, region=name, **r))
        if args.outdir:
            row["outputs"] = [write_image(Path(args.outdir) / f"chain{index + 1}-{i:04d}.png", d, bits=8,
                                          force=args.force) for i, d in enumerate(delivered)]
        if args.sheet:
            if not any(c[1] == "reference" and tuple(c[2]) == tuple(size) for c in cells):
                cells.append((reference[worst], "reference", size))
            cells.append((delivered[worst], f"{label} p95 {row['de2000_p95']:.2f}", size))
        chains.append(row)
    for row in chains:
        if row.get("status") == "NOT RUN":
            findings.append(finding("WARN", "not-run", f"chain {row['chain']} did not run: {row['notes'][0]}"))
    result = {"tool": "output_proof", "operation": "proof", "frames": [str(p) for p in paths],
              "master_size": list(master_size), "filter": args.filter, "ffmpeg": ffmpeg,
              "out_of_srgb_gamut_fraction": None if gamut is None else round(gamut, 6), "chains": chains,
              "findings": findings, "status": overall(findings),
              "note": "These are the delivery's effects on the approved frame. Watch the delivered file on the target "
                      "display too: display brightness, surround and player scaling are not simulated here."}
    if gamut and gamut > 0.001:
        findings.append(finding("WARN", "out-of-gamut", f"{gamut:.2%} of pixels fall outside sRGB and are clipped in "
                                "these proofs; decide a gamut mapping before delivery"))
        result["status"] = overall(findings)
    if args.sheet and cells:
        by_size = {}
        for codes, label, size in cells:
            by_size.setdefault(tuple(size), []).append((codes, label))
        sheets = []
        for size, group in by_size.items():
            z = None
            if zoom is not None:
                z = _scaled_regions({"z": zoom}, master_size, size)["z"]
                z = (min(z[0], size[0] - 2), min(z[1], size[1] - 2), min(z[2], size[0] - z[0]), min(z[3], size[1] - z[1]))
            sheets.append(li.contact_sheet(group, min(len(group), 3), title=f"delivery proofs at {size[0]}x{size[1]}",
                                           zoom_region=z, zoom=4))
        from PIL import Image
        width = max(s.size[0] for s in sheets)
        canvas = Image.new("RGB", (width, sum(s.size[1] for s in sheets)), (28, 28, 28))
        y = 0
        for s in sheets:
            canvas.paste(s, (0, y))
            y += s.size[1]
        buffer = io.BytesIO()
        canvas.save(buffer, format="PNG")
        result["sheet"] = write_bytes(args.sheet, buffer.getvalue(), args.force)
    return result


# ---------------------------------------------------------------- coverage (the original checklist, with evidence opened)
def coverage(spec):
    req = set(map(str, spec.get("required_conditions", [])))
    proofs = spec.get("proofs", spec.get("items", []))
    base = Path(spec.get("base_dir", ".")).resolve()
    findings, rows, covered = [], [], set()
    for i, p in enumerate(proofs):
        if not isinstance(p, dict):
            raise ValueError("each proof record must be an object")
        cond = str(p.get("condition", p.get("id", i)))
        covered.add(cond)
        rec = {"condition": cond, "status": p.get("status")}
        path = p.get("evidence_path")
        if path:
            q = Path(path)
            q = q if q.is_absolute() else base / q
            rec["evidence_path"] = str(q)
            rec["evidence_exists"] = q.is_file()
            if not q.is_file():
                findings.append(finding("FAIL", "missing-proof-artifact", "display proof evidence path is missing",
                                        condition=cond, path=str(q)))
            else:
                rec["sha256"] = sha256_file(q)
                if q.suffix.lower() in (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".gif", ".hdr", ".npy"):
                    try:
                        read_image(q)
                        rec["decodes"] = True
                    except Exception as exc:          # a corrupt proof is not evidence
                        rec["decodes"] = False
                        findings.append(finding("FAIL", "unreadable-proof", f"evidence does not decode: {exc}",
                                                condition=cond))
        elif p.get("status") in {"PASS", "WARN", "FAIL"}:
            findings.append(finding("WARN", "status-without-artifact",
                                    "display proof status has no inspectable evidence artifact", condition=cond))
        rows.append(rec)
    missing = sorted(req - covered)
    if missing:
        findings.append(finding("FAIL", "missing-condition", "required display proof conditions are absent",
                                conditions=missing))
    return {"tool": "output_proof", "operation": "coverage", "status": overall(findings),
            "required_conditions": sorted(req), "proofs": rows, "missing_conditions": missing, "findings": findings}


# ---------------------------------------------------------------- command line
REFERENCE_FIXTURE = {"required_conditions": ["sdr", "dark-room"],
               "proofs": [{"condition": "sdr", "status": "PASS"}, {"condition": "dark-room", "status": "PASS"}]}


def self_test():
    checks = {}
    parser = build_parser()
    import contextlib
    ref = coverage(REFERENCE_FIXTURE)
    checks["coverage_reference_behaviour"] = ref["missing_conditions"] == [] and \
        [f["code"] for f in ref["findings"]] == ["status-without-artifact", "status-without-artifact"]
    gap = coverage({"required_conditions": ["sdr", "hdr"], "proofs": [{"condition": "sdr"}]})
    checks["coverage_missing_condition_blocks"] = gap["missing_conditions"] == ["hdr"] and \
        any(f["code"] == "missing-condition" for f in gap["findings"])
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        h, w = 128, 256
        sky = np.tile(np.linspace(0.30, 0.42, w)[None, :, None], (h, 1, 3)) * np.array([0.7, 0.85, 1.0])
        sky[70:74, 20:236] = [0.8, 0.02, 0.02]                 # a thin saturated red rule (protected)
        sky[90:110, 20:120] = 0.02
        sky[96:104, 30:110] = 0.9                               # light lettering-like bar on dark
        sky[16:56, 170:240] = 0.03                              # a dark block with clean, isolated edges
        master = tmp / "master.png"
        write_image(master, li.srgb_encode(sky), bits=16)
        (tmp / "proof.png").write_bytes(master.read_bytes())
        ok = coverage({"required_conditions": ["sdr"], "base_dir": str(tmp),
                       "proofs": [{"condition": "sdr", "status": "PASS", "evidence_path": "proof.png"}]})
        checks["coverage_reads_evidence"] = ok["proofs"][0].get("decodes") is True and len(ok["proofs"][0]["sha256"]) == 64
        args = ["proof", "--master", str(master), "--chain", "bits:8", "--chain", "bits:8d", "--chain", "chroma:420",
                "--chain", "scale:128x64,sharpen:1.5:1.0", "--chain", "encode:h264:30",
                "--protect", "rule=20,68,216,8", "--outdir", str(tmp / "out"), "--sheet", str(tmp / "sheet.png")]
        with contextlib.redirect_stdout(io.StringIO()):
            r = proof_command(parser.parse_args(args))
        rows = {c["chain"]: c for c in r["chains"]}
        b8, b8d = rows["bits:8"]["banding"], rows["bits:8d"]["banding"]
        checks["eight_bit_bands_dither_breaks_it"] = (b8["plateau_median_px"] or 0) >= 8 and b8d["dither_present"]
        checks["chroma_subsampling_hits_red_rule"] = rows["chroma:420"]["regions"]["rule"]["de2000_p95"] > 3.0
        sharp = rows["scale:128x64,sharpen:1.5:1.0"]["ringing_added_vs_reference"]["overshoot_p95_levels"]
        checks["sharpening_adds_overshoot"] = sharp is not None and sharp > 4.0
        enc = rows["encode:h264:30"]
        checks["encode_ran_or_not_run"] = (enc["status"] == "RUN" and enc["bytes"] > 0 and enc["de2000_p95"] > 0) or \
            (enc["status"] == "NOT RUN" and li.find_ffmpeg() is None)
        checks["encode_ran"] = enc["status"] == "RUN"
        checks["sheet_written"] = Path(r["sheet"]).is_file()
        try:
            proof_command(parser.parse_args(args))
            checks["refuses_overwrite"] = False
        except FileExistsError:
            checks["refuses_overwrite"] = True
    ok = all(v for k, v in checks.items() if k != "encode_ran") and checks["encode_ran_or_not_run"]
    return {"tool": "output_proof", "self_test": "PASS" if ok else "FAILED", "checks": checks,
            "note": None if checks["encode_ran"] else "the h264 encode was NOT RUN: no ffmpeg"}


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true", help="run the built-in fixtures")
    sub = parser.add_subparsers(dest="command")
    p = sub.add_parser("proof", help="apply delivery chains and compare with the master")
    p.add_argument("--master")
    p.add_argument("--frames")
    p.add_argument("--pattern", default="*.png")
    p.add_argument("--encoding", default="srgb", choices=li.ENCODINGS)
    p.add_argument("--primaries", default="srgb", choices=li.LINEAR_SPACES, help="primaries of the master's linear light")
    p.add_argument("--chain", action="append", required=True, help="comma-separated steps (repeatable)")
    p.add_argument("--filter", default="lanczos3", choices=sorted(li.FILTERS))
    p.add_argument("--protect", action="append", default=[], help="NAME=x,y,w,h in master pixels (repeatable)")
    p.add_argument("--outdir")
    p.add_argument("--sheet")
    p.add_argument("--zoom", help="x,y,w,h in master pixels shown enlarged on the sheet")
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--ffmpeg")
    p = sub.add_parser("coverage", help="required proof conditions and their evidence")
    p.add_argument("--spec", required=True)
    for p in sub.choices.values():
        p.add_argument("--output")
        p.add_argument("--force", action="store_true")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        result = self_test()
        emit_json(result)
        return 0 if result["self_test"] == "PASS" else 1
    if not args.command:
        parser.error("choose proof or coverage, or --self-test")
    try:
        if args.command == "proof":
            result = proof_command(args)
        else:
            spec = load_json(args.spec)
            require_valid(spec, "proof-coverage.schema.json")
            result = coverage(spec)
        emit_json(result, args.output, args.force)
        return 1 if result["status"] == "FAIL" else 0
    except (ValueError, OSError) as exc:
        print(json.dumps({"tool": "output_proof", "error": f"{type(exc).__name__}: {exc}"}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

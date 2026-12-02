#!/usr/bin/env python3
"""HDR delivery: put scene light and graphics on an absolute luminance scale, encode PQ or HLG, measure what
a master asks of displays, and preview it on lesser displays.

Subcommands
  encode    linear frames (.hdr or .npy floats, or PNG read as linear or as sRGB graphics) -> Rec. 2020 PQ or
            HLG 16-bit PNGs carrying a cICP chunk. --white-nits states what 1.0 means: 203 cd/m2 by default,
            the BT.2408 reference white for diffuse white and graphics. Colour is converted from --primaries
            into Rec. 2020 (colour outside it is desaturated toward its own luminance, keeping hue); light
            above --mastering-peak is rolled off with the BT.2390 EETF (or clipped). HLG goes through the
            BT.2100 inverse OOTF for a --hlg-peak display, so reference white lands at 75% signal. Reports
            MaxCLL, MaxFALL and the HDR10 metadata strings for x265 and ffmpeg.
  stats     PQ or HLG frames -> MaxCLL and MaxFALL, each frame's peak and average light level, the area above
            reference white and its multiples, frames whose peak exceeds the mastering display, graphics level
            against reference white (--graphics-mask), and frame-to-frame steps of the average level in stops.
  view      PQ or HLG frames -> what a display of --peak shows (BT.2390 EETF on max(R,G,B), or per channel),
            written as PQ, or as an SDR preview: reference white to SDR white, highlights rolled off, Rec. 2020
            brought into sRGB by OkLab chroma reduction.
  --self-test
Requires numpy; Pillow for 8-bit PNG input.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

import _colour_core as cc
from _colour_io import emit_json, finding, list_frames, overall, read_image, write_bytes
from colour_delivery import png_bytes, png_chunks, quantise, tag_chunks, to_destination

REFERENCE_WHITE = 203.0                       # cd/m2, ITU-R BT.2408 reference (diffuse) white
Y2020 = np.array([0.2627, 0.6780, 0.0593])
MASTERING_PRIMARIES = {"p3": ((0.680, 0.320), (0.265, 0.690), (0.150, 0.060)),
                       "rec2020": ((0.708, 0.292), (0.170, 0.797), (0.131, 0.046))}
FRAME_SUFFIXES = (".png", ".hdr", ".npy")


# ---------------------------------------------------------------- light levels
def to_rec2020_linear(rgb, primaries):
    """Linear RGB in the named primaries -> linear Rec. 2020, with colour outside Rec. 2020 desaturated toward
    its own luminance (hue and luminance kept). Returns (rgb, fraction of pixels that were outside)."""
    space = cc.space_name(primaries if primaries in ("acescg", "aces2065-1") or primaries.endswith("-linear")
                          else f"{primaries}-linear")
    xyz = cc.apply_matrix(cc.rgb_matrices(space)[0], rgb)
    out = cc.apply_matrix(cc.rgb_matrices("rec2020-linear")[1], xyz)
    low = out.min(axis=-1)
    outside = low < -1e-6
    if outside.any():
        y = np.maximum(out @ Y2020, 0)[..., None]
        k = np.where(outside[..., None], y / np.maximum(y - low[..., None], 1e-12), 1.0)
        out = np.where(outside[..., None], y + k * (out - y), out)
    return np.clip(out, 0, None), float(outside.mean())


def roll_off(nits, source_peak, target_peak, mode="maxrgb"):
    """BT.2390 EETF from source_peak to target_peak, on max(R,G,B) with the ratio applied to all channels
    (keeps hue and saturation) or on each channel (desaturates highlights toward white)."""
    if source_peak <= target_peak:
        return nits
    if mode == "rgb":
        return cc.bt2390_eetf(nits, source_peak, target_peak)
    peak = nits.max(axis=-1)
    mapped = cc.bt2390_eetf(peak, source_peak, target_peak)
    return nits * np.where(peak > 0, mapped / np.maximum(peak, 1e-12), 0.0)[..., None]


def light_levels(nits):
    """Per-frame content light level figures from display light: max(R,G,B) per pixel, as CTA-861.3 defines."""
    m = nits.max(axis=-1)
    return {"peak": float(m.max()), "average": float(m.mean()), "luminance_average": float((nits @ Y2020).mean()),
            "above_reference_white": float(np.mean(m > REFERENCE_WHITE)),
            "above_2x_reference_white": float(np.mean(m > 2 * REFERENCE_WHITE)),
            "above_4x_reference_white": float(np.mean(m > 4 * REFERENCE_WHITE))}


def hdr10_metadata(max_cll, max_fall, primaries, peak, black):
    """Mastering display and content light level strings as x265 and ffmpeg's hevc encoders take them."""
    (rx, ry), (gx, gy), (bx, by) = MASTERING_PRIMARIES[primaries]
    def q(v):
        return int(round(v / 0.00002))
    display = (f"G({q(gx)},{q(gy)})B({q(bx)},{q(by)})R({q(rx)},{q(ry)})WP({q(0.3127)},{q(0.3290)})"
               f"L({int(round(peak * 10000))},{int(round(black * 10000))})")
    cll = f"{int(math.ceil(max_cll))},{int(math.ceil(max_fall))}"
    return {"master_display": display, "max_cll": cll,
            "x265_params": f"hdr10=1:repeat-headers=1:colorprim=bt2020:transfer=smpte2084:colormatrix=bt2020nc:"
                           f"range=limited:master-display={display}:max-cll={cll}"}


def summarise(levels, mastering_peak):
    peaks = [l["peak"] for l in levels]
    averages = [l["average"] for l in levels]
    lum = np.maximum([l["luminance_average"] for l in levels], 1e-6)
    steps = np.abs(np.diff(np.log2(lum))) if len(lum) > 1 else np.zeros(1)
    return {"max_cll": round(max(peaks), 2), "max_fall": round(max(averages), 2),
            "frames": len(levels), "frames_above_mastering_peak": int(sum(p > mastering_peak + 0.5 for p in peaks)),
            "largest_average_step_stops": round(float(steps.max()), 3),
            "largest_step_at_frame": int(steps.argmax()) + 1 if len(lum) > 1 else 0,
            "area_above_reference_white_max": round(max(l["above_reference_white"] for l in levels), 4),
            "area_above_4x_reference_white_max": round(max(l["above_4x_reference_white"] for l in levels), 4)}


# ---------------------------------------------------------------- PNG chunks for HDR stills
def hdr_chunks(transfer, mastering_primaries=None, peak=None, black=None, max_cll=None, max_fall=None):
    """cICP (Rec. 2020 with PQ or HLG, full range), and for PQ the mDCV and cLLI chunks of PNG third edition:
    primaries R, G, B and white as x, y / 0.00002; luminance / 0.0001 cd/m2."""
    import struct
    chunks = [(b"cICP", bytes([9, 16 if transfer == "pq" else 18, 0, 1]))]
    if transfer == "pq" and mastering_primaries:
        (rx, ry), (gx, gy), (bx, by) = MASTERING_PRIMARIES[mastering_primaries]
        xy = [rx, ry, gx, gy, bx, by, 0.3127, 0.3290]
        chunks.append((b"mDCV", struct.pack(">8H2I", *[int(round(v / 0.00002)) for v in xy],
                                            int(round(peak / 0.0001)), int(round(black / 0.0001)))))
    if transfer == "pq" and max_cll is not None:
        chunks.append((b"cLLI", struct.pack(">2I", int(round(max_cll / 0.0001)), int(round(max_fall / 0.0001)))))
    return chunks


def read_signal(path, transfer="auto", hlg_peak=1000.0):
    """A PQ or HLG PNG -> (display light in cd/m2, Rec. 2020 linear; transfer used)."""
    path = Path(path)
    data = path.read_bytes()
    cicp = None
    if data.startswith(b"\x89PNG"):
        for kind, body in png_chunks(data):
            if kind == b"cICP":
                cicp = tuple(body[:4])
    if transfer == "auto":
        if not cicp or cicp[1] not in (16, 18):
            raise ValueError(f"{path.name} carries no PQ or HLG cICP tag; pass --transfer pq or hlg")
        if cicp[0] != 9:
            raise ValueError(f"{path.name}: cICP primaries {cicp[0]} are not Rec. 2020")
        transfer = "pq" if cicp[1] == 16 else "hlg"
    if cicp and cicp[3] == 0:
        raise ValueError(f"{path.name} declares limited-range RGB; convert it to full range first")
    array, info = read_image(path)
    if info["format"] in ("hdr", "npy"):
        raise ValueError(f"{path.name}: expected an encoded PQ or HLG PNG")
    rgb = array[..., :3] if array.shape[-1] >= 3 else np.repeat(array[..., :1], 3, -1)
    if transfer == "pq":
        return cc.pq_eotf(rgb), transfer
    return cc.hlg_ootf(cc.hlg_inverse_oetf(rgb), hlg_peak), transfer


def read_linear(path, encoding, white_nits):
    """A linear (or sRGB-encoded graphics) frame -> light in cd/m2 in its own primaries."""
    array, info = read_image(path)
    rgb = array[..., :3] if array.shape[-1] >= 3 else np.repeat(array[..., :1], 3, -1)
    lin = rgb if info["format"] in ("hdr", "npy") or encoding == "linear" else cc.srgb_decode(rgb)
    if not np.all(np.isfinite(lin)):
        raise ValueError(f"{Path(path).name} contains non-finite values")
    return lin * white_nits, array.shape[-1] in (2, 4)


def _frames(args):
    if args.input:
        return [Path(args.input)]
    paths = [p for p in list_frames(args.frames, args.pattern) if p.suffix.lower() in FRAME_SUFFIXES]
    if not paths:
        raise ValueError("no frames found")
    return paths


# ---------------------------------------------------------------- encode
def encode(args):
    paths = _frames(args)
    if args.transfer == "hlg" and args.mastering_peak > args.hlg_peak:
        args.mastering_peak = args.hlg_peak                  # HLG signal ends at the display's peak
    peaks, outside, alpha_seen = [], 0.0, False
    for path in paths:                                        # pass 1: one source peak for the whole sequence
        nits, has_alpha = read_linear(path, args.encoding, args.white_nits)
        rec, out_fraction = to_rec2020_linear(nits, args.primaries)
        peaks.append(float(np.percentile(rec.max(axis=-1), args.peak_percentile)) if args.peak_percentile < 100
                     else float(rec.max()))
        outside, alpha_seen = max(outside, out_fraction), alpha_seen or has_alpha
    source_peak = max(peaks)
    out_dir = Path(args.out_dir)
    levels, written = [], []
    for path in paths:                                        # pass 2: map, encode and write
        nits, _ = read_linear(path, args.encoding, args.white_nits)
        rec, _ = to_rec2020_linear(nits, args.primaries)
        if args.peak_handling == "eetf":
            display = roll_off(rec, source_peak, args.mastering_peak, args.roll_off)
        else:
            display = np.minimum(rec, args.mastering_peak)
        display = np.minimum(display, args.mastering_peak)
        levels.append(light_levels(display))
        if args.transfer == "pq":
            signal = cc.pq_inverse_eotf(display)
        else:
            signal = cc.hlg_oetf(np.clip(cc.hlg_inverse_ootf(display, args.hlg_peak), 0, 1))
        chunks = hdr_chunks(args.transfer, args.mastering_primaries, args.mastering_peak, args.mastering_black, 0, 0)
        written.append(write_bytes(out_dir / f"{path.stem}.png", png_bytes(quantise(signal, 16), 16, chunks),
                                   args.force, [path]))
    summary = summarise(levels, args.mastering_peak)
    if args.transfer == "pq":                                 # the sequence's light levels exist only now
        for target in written:
            patch_clli(target, summary["max_cll"], summary["max_fall"])
    found = []
    if source_peak > args.mastering_peak:
        found.append(finding("WARN", "above-mastering-peak", f"the content reaches {source_peak:.0f} cd/m2; it was "
                             f"{'rolled off (BT.2390)' if args.peak_handling == 'eetf' else 'clipped'} to "
                             f"{args.mastering_peak:.0f}"))
    if outside > 0:
        found.append(finding("WARN", "outside-rec2020", f"up to {outside:.2%} of pixels lay outside Rec. 2020 and were "
                             "desaturated toward their own luminance"))
    if alpha_seen:
        found.append(finding("WARN", "alpha-dropped", "alpha was ignored; flatten layers before encoding a master"))
    found += level_findings(summary, args.mastering_peak)
    metadata = hdr10_metadata(summary["max_cll"], summary["max_fall"], args.mastering_primaries,
                              args.mastering_peak, args.mastering_black) if args.transfer == "pq" else None
    found.append(finding("PASS", "written", f"{len(written)} {args.transfer.upper()} frame(s) written with "
                         f"{'cICP, mDCV and cLLI' if args.transfer == 'pq' else 'cICP'} chunks"))
    return {"transfer": args.transfer, "white_nits": args.white_nits, "source_peak_nits": round(source_peak, 2),
            "mastering_peak_nits": args.mastering_peak, "light_levels": summary, "hdr10": metadata,
            "outputs": written, "findings": found, "status": overall(found)}


def patch_clli(path, max_cll, max_fall):
    """Replace the body of a written file's cLLI chunk (same length) and its CRC."""
    import struct
    import zlib
    data = bytearray(Path(path).read_bytes())
    position = 8
    while position + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[position:position + 8])
        if kind == b"cLLI":
            body = struct.pack(">2I", int(round(max_cll / 0.0001)), int(round(max_fall / 0.0001)))
            data[position + 8:position + 16] = body
            data[position + 16:position + 20] = struct.pack(">I", zlib.crc32(b"cLLI" + body) & 0xFFFFFFFF)
            Path(path).write_bytes(bytes(data))
            return
        position += 12 + length
    raise ValueError(f"{path} has no cLLI chunk to update")


def level_findings(summary, mastering_peak):
    found = []
    if summary["max_fall"] > 400:
        found.append(finding("WARN", "high-frame-average", f"MaxFALL {summary['max_fall']:.0f} cd/m2: many displays "
                             "limit full-screen brightness and will dim the whole picture"))
    if summary["area_above_4x_reference_white_max"] > 0.1:
        found.append(finding("WARN", "large-highlight-area", f"up to {summary['area_above_4x_reference_white_max']:.0%} "
                             "of a frame is above four times reference white: highlights stop reading as highlights "
                             "and the frame tires the eye"))
    if summary["largest_average_step_stops"] > 1.0:
        found.append(finding("WARN", "average-level-jump", f"the frame-average luminance jumps "
                             f"{summary['largest_average_step_stops']} stops at frame {summary['largest_step_at_frame']}; "
                             "check flashes with luminance_flicker.py on display light"))
    if summary["frames_above_mastering_peak"]:
        found.append(finding("FAIL", "peak-exceeds-mastering", f"{summary['frames_above_mastering_peak']} frame(s) "
                             f"exceed the {mastering_peak:.0f} cd/m2 mastering display"))
    return found


# ---------------------------------------------------------------- stats
def stats(args):
    paths = _frames(args)
    mask = None
    if args.graphics_mask:
        mask_array, _ = read_image(args.graphics_mask)
        mask = mask_array[..., 0] > 0.5
    levels, graphics, transfers = [], [], set()
    for path in paths:
        display, transfer = read_signal(path, args.transfer, args.hlg_peak)
        transfers.add(transfer)
        levels.append(light_levels(display))
        if mask is not None:
            if mask.shape != display.shape[:2]:
                raise ValueError("the graphics mask must match the frame size")
            if mask.any():
                graphics.append(float(np.median((display @ Y2020)[mask])))
    summary = summarise(levels, args.mastering_peak)
    found = level_findings(summary, args.mastering_peak)
    if graphics:
        level = float(np.median(graphics))
        summary["graphics_luminance_median"] = round(level, 1)
        if not 0.6 * REFERENCE_WHITE <= level <= 1.5 * REFERENCE_WHITE:
            found.append(finding("WARN", "graphics-level", f"graphics sit at {level:.0f} cd/m2 against the "
                                 f"{REFERENCE_WHITE:.0f} cd/m2 reference white: they will look "
                                 f"{'glaring beside picture whites' if level > REFERENCE_WHITE else 'dim and grey'}"))
    found.append(finding("PASS", "measured", f"{len(paths)} frame(s) measured"))
    per_frame = [{k: round(v, 4) for k, v in l.items()} for l in levels]
    return {"transfer": sorted(transfers), "light_levels": summary, "frames": per_frame,
            "hdr10": hdr10_metadata(summary["max_cll"], summary["max_fall"], args.mastering_primaries,
                                    args.mastering_peak, args.mastering_black),
            "findings": found, "status": overall(found)}


# ---------------------------------------------------------------- view on another display
def view(args):
    paths = _frames(args)
    out_dir = Path(args.out_dir)
    written, clipped = [], 0.0
    for path in paths:
        display, _ = read_signal(path, args.transfer, args.hlg_peak)
        if args.target == "sdr":
            shown = roll_off(display, args.source_peak, args.sdr_white * args.headroom, args.roll_off)
            relative = shown / args.sdr_white
            xyz = cc.apply_matrix(cc.rgb_matrices("rec2020-linear")[0], np.clip(relative, 0, None))
            lin, outside = to_destination(xyz, "srgb-linear", "chroma")
            clipped = max(clipped, float(outside.mean()))
            codes = quantise(cc.srgb_encode(lin), 8)
            data = png_bytes(codes, 8, tag_chunks("srgb", "both"))
        else:
            shown = roll_off(display, args.source_peak, args.peak, args.roll_off)
            codes = quantise(cc.pq_inverse_eotf(np.minimum(shown, args.peak)), 16)
            data = png_bytes(codes, 16, hdr_chunks("pq"))
        written.append(write_bytes(out_dir / f"{path.stem}.png", data, args.force, [path]))
    found = [finding("PASS", "written", f"{len(written)} preview frame(s) for "
                     f"{'SDR' if args.target == 'sdr' else f'a {args.peak:.0f} cd/m2 display'}")]
    if clipped > 0:
        found.append(finding("WARN", "outside-srgb", f"up to {clipped:.2%} of pixels lay outside sRGB and were reduced "
                             "in chroma for the preview"))
    return {"target": args.target, "outputs": written,
            "note": "a preview of display behaviour, not a graded SDR version or a broadcast conversion",
            "findings": found, "status": overall(found)}


# ---------------------------------------------------------------- command line
def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--self-test", action="store_true")
    sub = parser.add_subparsers(dest="command")

    def common(p, signal=True):
        p.add_argument("--input")
        p.add_argument("--frames")
        p.add_argument("--pattern", default="*")
        if signal:
            p.add_argument("--transfer", choices=("auto", "pq", "hlg"), default="auto")
        p.add_argument("--hlg-peak", type=float, default=1000.0, help="HLG reference display peak, cd/m2")
        p.add_argument("--roll-off", choices=("maxrgb", "rgb"), default="maxrgb")
        p.add_argument("--report")
        p.add_argument("--force", action="store_true")

    def mastering(p):
        p.add_argument("--mastering-peak", type=float, default=1000.0, help="cd/m2")
        p.add_argument("--mastering-black", type=float, default=0.0001, help="cd/m2")
        p.add_argument("--mastering-primaries", choices=tuple(MASTERING_PRIMARIES), default="p3")

    p = sub.add_parser("encode")
    common(p, signal=False)
    mastering(p)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--transfer", choices=("pq", "hlg"), default="pq")
    p.add_argument("--encoding", choices=("linear", "srgb"), default="linear",
                   help="how PNG input is read: linear light, or sRGB-encoded graphics; .hdr and .npy are linear")
    p.add_argument("--primaries", choices=("srgb", "display-p3", "rec2020", "acescg"), default="srgb")
    p.add_argument("--white-nits", type=float, default=REFERENCE_WHITE, help="cd/m2 that 1.0 stands for")
    p.add_argument("--peak-handling", choices=("eetf", "clip"), default="eetf")
    p.add_argument("--peak-percentile", type=float, default=100.0,
                   help="source peak for the roll-off; below 100 ignores isolated hot pixels")

    p = sub.add_parser("stats")
    common(p)
    mastering(p)
    p.add_argument("--graphics-mask", help="white where graphics or text sit, for the graphics-level check")

    p = sub.add_parser("view")
    common(p)
    p.add_argument("--out-dir", required=True)
    p.add_argument("--target", choices=("display", "sdr"), default="sdr")
    p.add_argument("--peak", type=float, default=600.0, help="target display peak, cd/m2 (display target)")
    p.add_argument("--source-peak", type=float, default=1000.0, help="mastering peak of the input, cd/m2")
    p.add_argument("--sdr-white", type=float, default=REFERENCE_WHITE, help="cd/m2 shown as SDR white")
    p.add_argument("--headroom", type=float, default=1.0, help="SDR peak as a multiple of --sdr-white")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    handlers = {"encode": encode, "stats": stats, "view": view}
    if args.command not in handlers:
        parser.error("choose encode, stats or view, or pass --self-test")
    try:
        if not (args.input or args.frames):
            raise ValueError("pass --input or --frames")
        result = handlers[args.command](args)
    except (ValueError, KeyError, FileExistsError, FileNotFoundError, OSError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    emit_json(result, args.report, args.force)
    return 0 if result["status"] != "FAIL" else 1


# ---------------------------------------------------------------- self-test
def self_test():
    import struct
    import tempfile
    parser = build_parser()
    # transfer anchors: BT.2408 reference white is 58% PQ and 75% HLG (on a 1000 cd/m2 display)
    assert abs(float(cc.pq_inverse_eotf(203.0)) - 0.5807) < 5e-4
    assert abs(float(cc.pq_eotf(cc.pq_inverse_eotf(1000.0))) - 1000.0) < 1e-6
    grey = np.array([203.0, 203.0, 203.0])
    assert abs(float(cc.hlg_oetf(cc.hlg_inverse_ootf(grey, 1000.0))[0]) - 0.75) < 5e-4
    assert np.allclose(cc.hlg_ootf(cc.hlg_inverse_ootf(np.array([30.0, 400.0, 5.0])), 1000.0), [30.0, 400.0, 5.0])
    # BT.2390: unchanged below the knee, source peak lands on target peak, monotonic in between
    ramp = np.geomspace(0.01, 4000, 400)
    mapped = cc.bt2390_eetf(ramp, 4000.0, 600.0)
    assert np.all(np.diff(mapped) > 0) and abs(mapped[-1] - 600.0) < 0.5 and np.allclose(mapped[:100], ramp[:100])
    within = ramp[ramp <= 600.0]
    assert np.allclose(cc.bt2390_eetf(within, 600.0, 600.0), within)
    # ICtCp: neutral colours have no Ct or Cp
    neutral = cc.ictcp_from_rec2020_nits(np.array([100.0, 100.0, 100.0]))
    assert abs(neutral[1]) < 1e-6 and abs(neutral[2]) < 1e-6
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        # a sequence: sRGB graphics white (1.0) must land at 203 cd/m2; a 3000 cd/m2 sun is rolled off to 1000
        (root / "lin").mkdir()
        for index in range(3):
            frame = np.full((16, 24, 3), 0.18)
            frame[2:6, 2:6] = 1.0                                       # diffuse white
            frame[8:10, 10:12] = 3000.0 / 203.0 * (1 + index) / 3       # highlight growing to 3000 cd/m2
            np.save(root / "lin" / f"f{index}.npy", frame)
        report = encode(parser.parse_args(["encode", "--frames", str(root / "lin"), "--out-dir", str(root / "pq")]))
        assert report["source_peak_nits"] > 2999 and report["light_levels"]["max_cll"] <= 1000.0 + 1e-6, report
        assert "above-mastering-peak" in {f["code"] for f in report["findings"]}
        display, transfer = read_signal(root / "pq" / "f0.png")
        assert transfer == "pq" and abs(float(display[3, 3, 0]) - 203.0) < 0.5, display[3, 3]
        data = (root / "pq" / "f2.png").read_bytes()
        chunks = dict(png_chunks(data))
        cll, fall = struct.unpack(">2I", chunks[b"cLLI"])
        assert abs(cll * 0.0001 - report["light_levels"]["max_cll"]) < 0.01 and fall > 0
        assert struct.unpack(">8H2I", chunks[b"mDCV"])[:2] == (34000, 16000) and chunks[b"cICP"] == bytes([9, 16, 0, 1])
        measured = stats(parser.parse_args(["stats", "--frames", str(root / "pq")]))
        assert abs(measured["light_levels"]["max_cll"] - report["light_levels"]["max_cll"]) < 0.05, measured
        assert measured["hdr10"]["master_display"].startswith("G(13250,34500)B(7500,3000)R(34000,16000)WP(15635,16450)")
        # HLG: reference white at 75% signal
        report = encode(parser.parse_args(["encode", "--frames", str(root / "lin"), "--out-dir", str(root / "hlg"),
                                           "--transfer", "hlg"]))
        codes = read_image(root / "hlg" / "f0.png")[0]
        assert abs(float(codes[3, 3, 1]) - 0.75) < 1e-3, codes[3, 3]
        # graphics placed brighter than reference white are reported
        mask = np.zeros((16, 24))
        mask[2:6, 2:6] = 1
        from _colour_io import write_image
        write_image(root / "mask.png", mask)
        np.save(root / "bright.npy", np.full((16, 24, 3), 2.5))
        encode(parser.parse_args(["encode", "--input", str(root / "bright.npy"), "--out-dir", str(root / "b")]))
        checked = stats(parser.parse_args(["stats", "--input", str(root / "b" / "bright.png"), "--graphics-mask",
                                           str(root / "mask.png")]))
        assert "graphics-level" in {f["code"] for f in checked["findings"]}, checked["findings"]
        # previews: a 600 cd/m2 display gets the master rolled off; SDR keeps reference white near SDR white
        shown = view(parser.parse_args(["view", "--frames", str(root / "pq"), "--out-dir", str(root / "v600"),
                                        "--target", "display", "--peak", "600"]))
        assert float(read_signal(Path(shown["outputs"][2]))[0].max()) <= 600.5
        view(parser.parse_args(["view", "--frames", str(root / "pq"), "--out-dir", str(root / "sdr")]))
        sdr = read_image(root / "sdr" / "f0.png")[0]
        assert 0.85 < float(sdr[3, 3, 1]) <= 1.0 and float(sdr[12, 20, 1]) < float(sdr[3, 3, 1]), (sdr[3, 3], sdr[12, 20])
    print("hdr_delivery self-test: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())

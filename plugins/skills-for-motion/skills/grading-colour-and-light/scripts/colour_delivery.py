#!/usr/bin/env python3
"""Deliver stills and frame sequences in a declared colour form, then decode what was written and check it.

Subcommands
  convert   still or frame folder -> PNG files in a declared form. Colour values are converted, not
            relabelled: the source interpretation comes from --source-space or from the file (PNG cICP,
            then an embedded ICC profile, then the sRGB chunk; untagged files are assumed sRGB and
            reported). Any matrix/TRC ICC profile is honoured exactly (Adobe RGB, ProPhoto, camera
            profiles), LUT-only profiles through LittleCMS at 8 bits. Out-of-gamut colour is clipped or
            reduced in OkLab chroma at fixed lightness and hue. Alpha is read straight or premultiplied
            and written straight, premultiplied, or flattened over a background in linear light. EXIF
            orientation is applied to the pixels. A canvas is filled by contain, cover (cropping only
            with --allow-crop), stretch or none, resampling in premultiplied linear light. 8 or 16 bits,
            optional dither. Tags are written to match the pixels (sRGB chunk or ICC profile, and cICP);
            EXIF, XMP and text metadata are dropped and listed. Every written file is decoded again, its
            codes compared with what was meant, and its colour re-derived from its own tags.
  encode    frame folder -> video: the R'G'B' to Y'CbCr matrix, range and chroma subsampling are applied
            here, so the stated matrix is the one used, and ffmpeg only runs the codec and writes the
            stated tags (or none). The stream's tags are read back, its planes decoded and turned into
            RGB as a tag-respecting player would, and as a player that ignores tags would guess, then
            compared with the frames: colour shift in flat areas and its most likely cause, luma and
            chroma edge contrast kept, 8x8 blocking, and how steady the error is over time.
  profile   write an ICC v2 matrix/TRC display profile for a named RGB space.
  --self-test
Requires numpy and Pillow; encode needs ffmpeg (on PATH, --ffmpeg, or the imageio-ffmpeg package).
"""
from __future__ import annotations

import argparse
import io
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import numpy as np

import _colour_core as cc
from _colour_io import emit_json, finding, list_frames, overall, parse_hex, read_image, write_bytes

IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp")
OUTPUT_SPACES = ("srgb", "display-p3", "rec2020", "srgb-linear", "display-p3-linear", "rec2020-linear")
LINEAR_OF = {"srgb": "srgb-linear", "display-p3": "display-p3-linear", "rec2020": "rec2020-linear"}
# ITU-T H.273 code points as the PNG cICP chunk carries them: (colour primaries, transfer characteristics)
CICP = {"srgb": (1, 13), "display-p3": (12, 13), "rec2020": (9, 14), "srgb-linear": (1, 8),
        "display-p3-linear": (12, 8), "rec2020-linear": (9, 8)}
CICP_PRIMARIES = {1: "srgb", 12: "display-p3", 9: "rec2020"}
CICP_TRANSFERS = {13: "srgb", 8: "linear", 1: "rec2020", 6: "rec2020", 14: "rec2020", 15: "rec2020"}
PROFILE_NAMES = {"srgb": "sRGB IEC61966-2.1", "display-p3": "Display P3", "rec2020": "ITU-R BT.2020",
                 "srgb-linear": "sRGB primaries, linear", "display-p3-linear": "Display P3, linear",
                 "rec2020-linear": "ITU-R BT.2020, linear", "acescg": "ACEScg (AP1, linear)"}
ICC_D50 = np.array([0.9642, 1.0, 0.8249])
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


# ---------------------------------------------------------------- PNG chunks and writing
def png_chunks(data):
    """(type, body) pairs of a PNG file."""
    position = 8
    while position + 8 <= len(data):
        length, kind = struct.unpack(">I4s", data[position:position + 8])
        yield kind, data[position + 8:position + 8 + length]
        position += 12 + length
        if kind == b"IEND":
            break


def _chunk(kind, body):
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF)


def png_bytes(codes, bits, extra_chunks=()):
    """Integer codes HxWxC (C 3 or 4, 8 or 16 bits) -> PNG bytes, every row Paeth-filtered.
    extra_chunks (type, body) go between IHDR and IDAT, where cICP, iCCP and sRGB belong."""
    h, w, c = codes.shape
    raw = codes.astype(">u2" if bits == 16 else np.uint8).view(np.uint8).reshape(h, -1).astype(np.int16)
    bpp = c * bits // 8
    left, up, upper_left = np.zeros_like(raw), np.zeros_like(raw), np.zeros_like(raw)
    left[:, bpp:], up[1:], upper_left[1:, bpp:] = raw[:, :-bpp], raw[:-1], raw[:-1, :-bpp]
    p = left + up - upper_left
    pa, pb, pc = np.abs(p - left), np.abs(p - up), np.abs(p - upper_left)
    predicted = np.where((pa <= pb) & (pa <= pc), left, np.where(pb <= pc, up, upper_left))
    filtered = ((raw - predicted) % 256).astype(np.uint8)
    body = np.concatenate([np.full((h, 1), 4, np.uint8), filtered], 1).tobytes()
    header = struct.pack(">IIBBBBB", w, h, bits, 6 if c == 4 else 2, 0, 0, 0)
    return (PNG_SIGNATURE + _chunk(b"IHDR", header) + b"".join(_chunk(k, v) for k, v in extra_chunks)
            + _chunk(b"IDAT", zlib.compress(body, 6)) + _chunk(b"IEND", b""))


def tag_chunks(space, tag):
    """The chunks that state a named output space: sRGB chunk or iCCP, and cICP."""
    chunks = []
    if tag in ("both", "icc"):
        if space == "srgb":
            chunks.append((b"sRGB", bytes([0])))
        else:
            name = PROFILE_NAMES.get(space, space).encode("latin-1")[:79]
            chunks.append((b"iCCP", name + b"\0\0" + zlib.compress(build_icc(space))))
    if tag in ("both", "cicp"):
        primaries, transfer = CICP[space]
        chunks.append((b"cICP", bytes([primaries, transfer, 0, 1])))
    return chunks


# ---------------------------------------------------------------- ICC matrix/TRC profiles
def _s15(value):
    return struct.pack(">i", int(round(float(value) * 65536)))


def _xyz_tag(xyz):
    return b"XYZ \0\0\0\0" + b"".join(_s15(v) for v in xyz)


def _curve_tag(transfer):
    if transfer == "linear":
        return b"curv\0\0\0\0" + struct.pack(">I", 0)
    if transfer.startswith("gamma"):
        return b"curv\0\0\0\0" + struct.pack(">IH", 1, int(round(float(transfer[5:]) * 256)))
    table = np.round(np.clip(cc.TRANSFERS[transfer][0](np.linspace(0, 1, 4096)), 0, 1) * 65535).astype(">u2")
    return b"curv\0\0\0\0" + struct.pack(">I", table.size) + table.tobytes()


def _desc_tag(text):
    ascii_text = text.encode("ascii", "replace") + b"\0"
    return (b"desc\0\0\0\0" + struct.pack(">I", len(ascii_text)) + ascii_text + struct.pack(">IIHB", 0, 0, 0, 0)
            + b"\0" * 67)


def primaries_matrix_d50(primaries_key):
    """Linear RGB -> PCS XYZ (D50) as ICC colorant tags hold it: Bradford from the space's white to D50."""
    r, g, b, white = cc.PRIMARIES[primaries_key]
    to_xyz = cc.rgb_to_xyz_matrix((r, g, b), cc.WHITES_XY[white])
    return cc.adaptation_matrix(cc.white_xyz(white), ICC_D50) @ to_xyz


def build_icc(space, description=None):
    """An ICC v2.1 display (mntr) profile, RGB to XYZ: colorants Bradford-adapted to D50, media white the
    space's own white, the transfer as a 4096-entry curve (a single gamma or identity where exact)."""
    space = cc.space_name(space)
    if space not in cc.RGB_SPACES:
        raise ValueError(f"{space} is not an RGB space")
    primaries_key, transfer = cc.RGB_SPACES[space]
    matrix = primaries_matrix_d50(primaries_key)
    tags = [(b"desc", _desc_tag(description or PROFILE_NAMES.get(space, space))),
            (b"cprt", b"text\0\0\0\0No copyright, use freely.\0"),
            (b"wtpt", _xyz_tag(cc.white_xyz(cc.PRIMARIES[primaries_key][3]))),
            (b"rXYZ", _xyz_tag(matrix[:, 0])), (b"gXYZ", _xyz_tag(matrix[:, 1])), (b"bXYZ", _xyz_tag(matrix[:, 2]))]
    curve = _curve_tag(transfer)
    table_size = 4 + 12 * (len(tags) + 3)
    offset = 128 + table_size
    entries, blobs = [], []
    for sig, data in tags:
        entries.append(struct.pack(">4sII", sig, offset, len(data)))
        data += b"\0" * (-len(data) % 4)                           # each element starts on a 4-byte boundary
        blobs.append(data)
        offset += len(data)
    for sig in (b"rTRC", b"gTRC", b"bTRC"):                       # the three curves share one element
        entries.append(struct.pack(">4sII", sig, offset, len(curve)))
    blobs.append(curve + b"\0" * (-len(curve) % 4))
    body = struct.pack(">I", len(tags) + 3) + b"".join(entries) + b"".join(blobs)
    size = 128 + len(body)
    header = (struct.pack(">I4sI4s4s4s", size, b"\0\0\0\0", 0x02100000, b"mntr", b"RGB ", b"XYZ ")
              + struct.pack(">6H", 2026, 1, 1, 0, 0, 0) + b"acsp" + b"\0" * 24 + struct.pack(">I", 0)
              + b"".join(_s15(v) for v in ICC_D50) + b"\0" * 48)
    return header + body


def _icc_tags(data):
    count = struct.unpack(">I", data[128:132])[0]
    tags = {}
    for i in range(count):
        sig, offset, size = struct.unpack(">4sII", data[132 + 12 * i:144 + 12 * i])
        tags[sig] = data[offset:offset + size]
    return tags


def _icc_curve(tag):
    kind = tag[:4]
    if kind == b"curv":
        n = struct.unpack(">I", tag[8:12])[0]
        if n == 0:
            return lambda x: np.clip(x, 0, 1)
        if n == 1:
            gamma = struct.unpack(">H", tag[12:14])[0] / 256.0
            return lambda x: np.clip(x, 0, 1) ** gamma
        table = np.frombuffer(tag[12:12 + 2 * n], ">u2").astype(np.float64) / 65535.0
        grid = np.linspace(0, 1, n)
        return lambda x: np.interp(np.clip(x, 0, 1), grid, table)
    if kind == b"para":
        function = struct.unpack(">H", tag[8:10])[0]
        count = {0: 1, 1: 3, 2: 4, 3: 5, 4: 7}[function]
        p = [v / 65536.0 for v in struct.unpack(f">{count}i", tag[12:12 + 4 * count])] + [0.0] * (7 - count)
        g, a, b, c, d, e, f = p
        if function == 0:
            return lambda x: np.clip(x, 0, 1) ** g
        if function in (1, 2):
            return lambda x: np.where(np.clip(x, 0, 1) >= -b / a, np.maximum(a * np.clip(x, 0, 1) + b, 0) ** g + c, c)
        return lambda x: np.where(np.clip(x, 0, 1) >= d, np.maximum(a * np.clip(x, 0, 1) + b, 0) ** g + e,
                                  c * np.clip(x, 0, 1) + f)
    raise ValueError(f"ICC curve type {kind!r} is not supported")


def icc_description(data):
    try:
        tag = _icc_tags(data).get(b"desc", b"")
        if tag[:4] == b"desc":
            n = struct.unpack(">I", tag[8:12])[0]
            return tag[12:12 + n].rstrip(b"\0").decode("latin-1")
        if tag[:4] == b"mluc":
            size, offset = struct.unpack(">II", tag[20:28])
            return tag[offset:offset + size].decode("utf-16-be")
    except (struct.error, UnicodeDecodeError):
        pass
    return "unnamed profile"


def icc_source(data):
    """A matrix/TRC RGB profile -> (to_xyz65, matched space name or None, note); None when the profile
    has no matrix/TRC description (LUT-only, CMYK, grey)."""
    if len(data) < 132 or data[16:20] != b"RGB " or data[20:24] not in (b"XYZ ", b"Lab "):
        return None
    tags = _icc_tags(data)
    needed = (b"rXYZ", b"gXYZ", b"bXYZ", b"rTRC", b"gTRC", b"bTRC")
    if not all(k in tags for k in needed):
        return None
    m50 = np.column_stack([np.array(struct.unpack(">3i", tags[k][8:20])) / 65536.0 for k in needed[:3]])
    curves = [_icc_curve(tags[k]) for k in needed[3:]]
    to_d65 = cc.adaptation_matrix(ICC_D50, cc.D65) @ m50

    def to_xyz(codes):
        return cc.apply_matrix(to_d65, np.stack([curves[c](codes[..., c]) for c in range(3)], -1))

    xs = np.linspace(0, 1, 65)
    transfer = next((key for key, (decode, _) in cc.TRANSFERS.items()
                     if all(np.max(np.abs(curve(xs) - decode(xs))) < 0.003 for curve in curves)), None)
    match = None
    for name, (primaries_key, space_transfer) in cc.RGB_SPACES.items():
        if space_transfer == transfer and np.max(np.abs(primaries_matrix_d50(primaries_key) - m50)) < 0.003:
            match = name
            break
    note = "matrix/TRC" + ("; the profile also has LUT tags, which were not used" if b"A2B0" in tags else "")
    return to_xyz, match, note


# ---------------------------------------------------------------- reading a source and what it says about itself
STRUCTURAL_INFO = {"icc_profile", "exif", "dpi", "gamma", "srgb", "transparency", "compression", "chromaticity",
                   "aspect", "interlace", "progressive", "progression", "jfif", "jfif_version", "jfif_unit",
                   "jfif_density", "adobe", "adobe_transform", "loop", "duration", "background", "lossless"}
ORIENTATIONS = {1: "as stored", 2: "mirrored left-right", 3: "rotated 180", 4: "mirrored top-bottom",
                5: "transposed", 6: "rotated 90 clockwise", 7: "transversed", 8: "rotated 90 anticlockwise"}


def orient(array, orientation):
    """Apply an EXIF orientation (1-8) to the pixels, as a viewer that honours the tag would display them."""
    return {1: lambda a: a, 2: lambda a: a[:, ::-1], 3: lambda a: a[::-1, ::-1], 4: lambda a: a[::-1],
            5: lambda a: a.swapaxes(0, 1), 6: lambda a: np.rot90(a, -1), 7: lambda a: a[::-1, ::-1].swapaxes(0, 1),
            8: lambda a: np.rot90(a, 1)}[orientation](array)


def load_source(path):
    """-> (rgb codes HxWx3, alpha HxW or None, bits, metadata). Codes stay encoded; nothing is converted."""
    path = Path(path)
    data = path.read_bytes()
    meta = {"icc": None, "cicp": None, "srgb_chunk": False, "orientation": 1, "dropped": []}
    from PIL import Image
    with Image.open(io.BytesIO(data)) as image:
        if image.mode in ("CMYK", "YCbCr", "LAB"):
            raise ValueError(f"{path.name}: {image.mode} pixels; convert them to RGB through their profile first")
        meta["icc"] = image.info.get("icc_profile") or None
        exif = image.getexif()
        meta["orientation"] = int(exif.get(0x0112, 1) or 1)
        if len(exif):
            meta["dropped"].append(f"EXIF ({len(exif)} tags{', GPS location' if 0x8825 in exif else ''})")
        meta["dropped"] += sorted(f"{key}" for key in image.info if key not in STRUCTURAL_INFO)
    if data.startswith(PNG_SIGNATURE):
        for kind, body in png_chunks(data):
            if kind == b"cICP":
                meta["cicp"] = tuple(body[:4])
            elif kind == b"sRGB":
                meta["srgb_chunk"] = True
    array, info = read_image(path)
    channels = array.shape[-1]
    rgb = array[..., :3] if channels >= 3 else np.repeat(array[..., :1], 3, -1)
    alpha = array[..., 3] if channels == 4 else (array[..., 1] if channels == 2 else None)
    if meta["orientation"] not in ORIENTATIONS:
        meta["orientation"] = 1
    return rgb, alpha, info["bits"], meta


def named_source(space, how):
    space = cc.space_name(space)
    if space not in cc.RGB_SPACES:
        raise ValueError(f"source space must be an RGB space, not {space}")
    return {"label": space, "how": how, "to_xyz": lambda v: cc.to_xyz65(v, space)}


def _cicp_source(cicp):
    primaries, transfer, matrix, full = cicp
    if matrix != 0:
        raise ValueError("cICP describes YCbCr samples (matrix not 0); this PNG is not RGB as stored")
    if primaries not in CICP_PRIMARIES or transfer not in CICP_TRANSFERS:
        raise ValueError(f"cICP primaries {primaries} / transfer {transfer} (PQ, HLG or other) is not handled "
                         "here; HDR stills need the HDR display-transform route")
    key, transfer_key = CICP_PRIMARIES[primaries], CICP_TRANSFERS[transfer]
    m = cc.rgb_to_xyz_matrix(cc.PRIMARIES[key][:3], cc.WHITES_XY[cc.PRIMARIES[key][3]])
    decode = cc.TRANSFERS[transfer_key][0]
    name = next((n for n, (p, t) in cc.RGB_SPACES.items() if p == key and t == transfer_key), f"{key}+{transfer_key}")
    scale = (lambda v: v) if full else (lambda v: (v - 16 / 255) * 255 / 219)
    return {"label": name, "how": f"PNG cICP {primaries}/{transfer}/{matrix}/{full}",
            "to_xyz": lambda v: cc.apply_matrix(m, decode(scale(v)))}


def resolve_source(meta, requested):
    """Decide what the stored codes mean. Returns (source, warnings)."""
    warnings = []
    from_cicp = _cicp_source(meta["cicp"]) if meta["cicp"] else None
    from_icc = None
    if meta["icc"]:
        parsed = icc_source(meta["icc"])
        name = icc_description(meta["icc"])
        if parsed is None:
            from_icc = {"label": f"ICC '{name}' (LUT)", "how": "LittleCMS", "lut_icc": meta["icc"]}
        else:
            to_xyz, match, note = parsed
            from_icc = {"label": match or f"ICC '{name}'", "how": f"ICC '{name}', {note}", "to_xyz": to_xyz}
    tagged = from_cicp or from_icc or (named_source("srgb", "PNG sRGB chunk") if meta["srgb_chunk"] else None)
    if from_cicp and from_icc and from_icc["label"] != from_cicp["label"]:
        warnings.append(f"cICP says {from_cicp['label']} but the ICC profile says {from_icc['label']}; "
                        "cICP takes precedence (PNG third edition)")
    if requested != "auto":
        chosen = named_source(requested, "--source-space")
        if tagged and tagged["label"] != chosen["label"]:
            warnings.append(f"the file is tagged {tagged['label']} ({tagged['how']}); overridden by --source-space")
        return chosen, warnings
    if tagged:
        return tagged, warnings
    warnings.append("untagged: read as sRGB")
    return named_source("srgb", "untagged, assumed"), warnings


def lut_to_srgb(rgb, icc):
    """LUT-only profiles: LittleCMS at 8 bits, relative colorimetric, into sRGB."""
    from PIL import Image, ImageCms
    image = Image.fromarray(np.round(np.clip(rgb, 0, 1) * 255).astype(np.uint8))
    source = ImageCms.ImageCmsProfile(io.BytesIO(icc))
    out = ImageCms.profileToProfile(image, source, ImageCms.createProfile("sRGB"), renderingIntent=1)
    return np.asarray(out, dtype=np.float64) / 255.0


# ---------------------------------------------------------------- conversion steps
def to_destination(xyz, linear_space, method):
    """XYZ (D65) -> destination linear RGB in 0..1, with the mask of colours that were outside.
    clip: clamp each channel. chroma: keep OkLab lightness (clamped to 0..1) and hue, and bisect the
    largest chroma that fits; neutrals always fit, so the search always ends inside."""
    m = cc.rgb_matrices(linear_space)[1]
    lin = cc.apply_matrix(m, xyz)
    outside = np.any((lin < -1e-5) | (lin > 1 + 1e-5), axis=-1)
    if method == "chroma" and outside.any():
        lab = cc.convert(xyz[outside], "xyz-d65", "oklab")
        lab[:, 0] = np.clip(lab[:, 0], 0, 1)
        lo, hi = np.zeros(len(lab)), np.ones(len(lab))
        for _ in range(24):
            mid = (lo + hi) / 2
            trial = cc.apply_matrix(m, cc.convert(lab * np.stack([np.ones_like(mid), mid, mid], -1), "oklab", "xyz-d65"))
            fits = np.all((trial >= -1e-7) & (trial <= 1 + 1e-7), axis=-1)
            lo, hi = np.where(fits, mid, lo), np.where(fits, hi, mid)
        lin[outside] = cc.apply_matrix(m, cc.convert(lab * np.stack([np.ones_like(lo), lo, lo], -1), "oklab", "xyz-d65"))
    return np.clip(lin, 0, 1), outside


def resample(plane, size):
    """One float plane resized to (width, height) with Lanczos (a = 3)."""
    from PIL import Image
    return np.asarray(Image.fromarray(plane.astype(np.float32)).resize(size, Image.LANCZOS), dtype=np.float64)


def plan_canvas(width, height, canvas, fit, allow_crop):
    """Where the picture goes on the canvas: scaled size, offset (negative = cropped), crop in pixels."""
    if canvas is None:
        return {"canvas": [width, height], "scaled": [width, height], "offset": [0, 0], "cropped_px": [0, 0]}
    cw, ch = canvas
    if fit == "stretch":
        scaled = (cw, ch)
    elif fit == "none":
        if width > cw or height > ch:
            raise ValueError(f"{width}x{height} does not fit a {cw}x{ch} canvas unscaled; use contain, cover or stretch")
        scaled = (width, height)
    else:
        s = (min if fit == "contain" else max)(cw / width, ch / height)
        scaled = (max(1, round(width * s)), max(1, round(height * s)))
    cropped = [max(0, scaled[0] - cw), max(0, scaled[1] - ch)]
    if any(cropped) and not allow_crop:
        raise ValueError(f"cover would crop {cropped[0]} x {cropped[1]} px of the picture; pass --allow-crop "
                         "to accept that, or use contain")
    return {"canvas": [cw, ch], "scaled": list(scaled), "offset": [(cw - scaled[0]) // 2, (ch - scaled[1]) // 2],
            "cropped_px": cropped}


def place(image, plan):
    """Put an already scaled array onto a zero canvas at the planned offset."""
    cw, ch = plan["canvas"]
    ox, oy = plan["offset"]
    out = np.zeros((ch, cw) + image.shape[2:])
    sy, sx, dy, dx = max(0, -oy), max(0, -ox), max(0, oy), max(0, ox)
    h, w = min(image.shape[0] - sy, ch - dy), min(image.shape[1] - sx, cw - dx)
    out[dy:dy + h, dx:dx + w] = image[sy:sy + h, sx:sx + w]
    return out


def bleed(rgb, alpha, steps):
    """Spread edge colour into fully transparent pixels, `steps` pixels deep, so tools that filter straight
    alpha do not pull dark fringes in from colourless transparent areas."""
    def neighbour(a, dy, dx):
        out = np.zeros_like(a)
        h, w = a.shape[:2]
        out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] = a[max(-dy, 0):h + min(-dy, 0), max(-dx, 0):w + min(-dx, 0)]
        return out

    known = alpha > 0
    rgb = rgb.copy()
    for _ in range(steps):
        total, count = np.zeros_like(rgb), np.zeros(alpha.shape)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            shifted_known = neighbour(known, dy, dx)
            total += neighbour(rgb, dy, dx) * shifted_known[..., None]
            count += shifted_known
        grow = ~known & (count > 0)
        if not grow.any():
            break
        rgb[grow] = total[grow] / count[grow][:, None]
        known = known | grow
    return rgb


def quantise(encoded, bits, dither=False, rng=None):
    top = 2 ** bits - 1
    noise = (rng.random(encoded.shape) - rng.random(encoded.shape)) if dither else 0.0      # TPDF, +-1 LSB
    return np.clip(np.round(np.clip(encoded, 0, 1) * top + noise), 0, top).astype(np.uint16 if bits == 16 else np.uint8)


def _lab65(xyz):
    return cc.xyz_to_lab(xyz, cc.D65)


def read_back(path, expected_codes, expected_xyz, opaque):
    """Decode a written file independently of how it was made: codes, then colour from its own tags."""
    rgb, alpha, bits, meta = load_source(path)
    top = 2 ** bits - 1
    stored = np.dstack([rgb, alpha]) if alpha is not None else rgb
    codes_match = stored.shape == expected_codes.shape and int(np.max(np.abs(np.round(stored * top) - expected_codes))) == 0
    source, _ = resolve_source(meta, "auto")
    where = np.flatnonzero(opaque)
    if where.size > 250000:                                   # a fixed sample keeps large frames quick
        where = np.random.default_rng(0).choice(where, 250000, replace=False)
    if where.size:
        de = cc.delta_e2000(_lab65(source["to_xyz"](rgb.reshape(-1, 3)[where])), _lab65(expected_xyz.reshape(-1, 3)[where]))
    else:
        de = np.zeros(1)
    return {"codes_match": codes_match, "tagged_as": source["label"], "tag_source": source["how"],
            "colour_from_tags_delta_e2000": {"mean": round(float(de.mean()), 3), "max": round(float(de.max()), 3)}}


# ---------------------------------------------------------------- convert
def convert_one(path, out_path, args, rng):
    rgb, alpha, bits_in, meta = load_source(path)
    source, notes = resolve_source(meta, args.source_space)
    if "lut_icc" in source:
        rgb = lut_to_srgb(rgb, source["lut_icc"])
        notes.append(f"{source['label']}: LUT-only profile converted to sRGB at 8 bits by LittleCMS; colour beyond "
                     "sRGB was clipped there")
        source = named_source("srgb", "LittleCMS from a LUT profile")
    turn = meta["orientation"] if args.orientation == "apply" else 1
    if turn != 1:
        rgb, alpha = orient(rgb, turn), (orient(alpha, turn) if alpha is not None else None)
    elif meta["orientation"] != 1:
        notes.append(f"EXIF orientation '{ORIENTATIONS[meta['orientation']]}' ignored and dropped: the picture will "
                     "display as stored")
    has_alpha = alpha is not None
    a = alpha.copy() if has_alpha else np.ones(rgb.shape[:2])
    above_coverage = hidden_colour = 0
    if has_alpha and args.alpha_in == "premultiplied":
        above_coverage = int(np.sum(np.any(rgb > a[..., None] + 1.5 / 255, axis=-1)))
        rgb = np.where(a[..., None] > 0, rgb / np.maximum(a, 1e-12)[..., None], 0.0)
    elif has_alpha:
        hidden_colour = int(np.sum((a == 0) & np.any(rgb > 0, axis=-1)))
    xyz = source["to_xyz"](rgb)
    height, width = a.shape
    plan = plan_canvas(width, height, args.canvas, args.fit, args.allow_crop)
    if plan["scaled"] != [width, height]:                     # resample premultiplied linear light
        size = tuple(plan["scaled"])
        premultiplied = np.stack([resample(xyz[..., c] * a, size) for c in range(3)], -1)
        a = np.clip(resample(a, size), 0, 1)
        xyz = np.where(a[..., None] > 1e-6, premultiplied / np.maximum(a, 1e-6)[..., None], 0.0)
    if plan["canvas"] != plan["scaled"] or plan["offset"] != [0, 0]:
        xyz, a = place(xyz, plan), place(a, plan)
    linear_space = LINEAR_OF.get(args.output_space, args.output_space)
    lin, outside = to_destination(xyz, linear_space, args.gamut)
    keep_alpha = has_alpha and args.alpha_out != "flatten"
    edge = None
    if not keep_alpha:
        background = to_destination(cc.to_xyz65(np.array(parse_hex(args.background)[0]), "srgb")[None],
                                    linear_space, "clip")[0][0]
        flat = lin * a[..., None] + background * (1 - a[..., None])
        fractional = (a > 0.002) & (a < 0.998)
        if fractional.any():                                  # what the same flatten would give in encoded values
            encoded_over = (cc.encode(lin, args.output_space) * a[..., None]
                            + cc.encode(background, args.output_space) * (1 - a[..., None]))
            de = cc.delta_e2000(_lab65(cc.to_xyz65(encoded_over[fractional], args.output_space)),
                                _lab65(cc.to_xyz65(cc.encode(flat[fractional], args.output_space), args.output_space)))
            edge = {"fractional_pixels": int(fractional.sum()), "linear_vs_encoded_over_delta_e2000_p95":
                    round(float(np.percentile(de, 95)), 3), "max": round(float(de.max()), 3)}
        lin = flat
    elif args.bleed:
        lin = bleed(lin, a, args.bleed)
    encoded = cc.encode(lin, args.output_space)
    if keep_alpha and args.alpha_out == "premultiplied":
        encoded = encoded * a[..., None]
    bits = args.bits or (16 if args.output_space.endswith("linear") or bits_in == 16 else 8)
    codes = quantise(encoded, bits, args.dither != "none", rng)
    if keep_alpha:
        codes = np.dstack([codes, quantise(a, bits)])
    written = write_bytes(out_path, png_bytes(codes, bits, tag_chunks(args.output_space, args.tag)),
                          args.force, [path])
    opaque = a > 0.5 if keep_alpha else np.ones(a.shape, bool)
    check = read_back(written, codes, cc.to_xyz65(encoded, args.output_space), opaque)
    return {"input": str(path), "output": written, "source": source["label"], "read_as": source["how"],
            "orientation": ORIENTATIONS[turn], "size_in": [width, height], "placement": plan, "bits": bits,
            "alpha": {"in": args.alpha_in if has_alpha else "none", "out": args.alpha_out if keep_alpha else
                      ("flattened" if has_alpha else "none"), "colour_above_coverage_px": above_coverage,
                      "colour_under_zero_alpha_px": hidden_colour},
            "out_of_gamut_fraction": round(float(outside.mean()), 5), "flatten_edges": edge,
            "metadata_dropped": meta["dropped"], "check": check, "notes": notes}


def convert(args):
    if not (args.input or args.frames):
        raise ValueError("convert needs --input or --frames")
    if args.output_space not in OUTPUT_SPACES:
        raise ValueError(f"output space must be one of {OUTPUT_SPACES}")
    paths = [Path(args.input)] if args.input else [p for p in list_frames(args.frames, args.pattern)
                                                     if p.suffix.lower() in IMAGE_SUFFIXES]
    if not paths:
        raise ValueError("no image files to convert")
    stems = [p.stem for p in paths]
    if len(set(stems)) != len(stems):
        raise ValueError("two inputs share a name and would write the same output; rename one")
    out_dir = Path(args.out_dir)
    frames = []
    for index, path in enumerate(paths):
        rng = np.random.default_rng(0 if args.dither == "static" else index)
        frames.append(convert_one(path, out_dir / f"{path.stem}.png", args, rng))
    found = []
    untagged = [f["input"] for f in frames if f["read_as"] == "untagged, assumed"]
    if untagged:
        found.append(finding("WARN", "untagged-source", f"{len(untagged)} file(s) carry no colour tag and were read as "
                             "sRGB; confirm, or pass --source-space", files=untagged[:10]))
    labels = sorted({f["source"] for f in frames})
    if len(labels) > 1:
        found.append(finding("WARN", "mixed-sources", f"the inputs are in different colour spaces: {labels}"))
    sizes = sorted({tuple(f["size_in"]) for f in frames})
    if len(sizes) > 1 and args.canvas is None:
        found.append(finding("WARN", "mixed-sizes", f"frames come in {len(sizes)} sizes and no --canvas was given"))
    for f in frames:
        for note in f["notes"]:
            found.append(finding("WARN", "source-note", f"{Path(f['input']).name}: {note}"))
        if f["placement"]["cropped_px"] != [0, 0]:
            found.append(finding("WARN", "cropped", f"{Path(f['input']).name}: {f['placement']['cropped_px']} px cropped by cover"))
        if f["alpha"]["colour_above_coverage_px"]:
            found.append(finding("WARN", "colour-above-coverage", f"{Path(f['input']).name}: "
                                 f"{f['alpha']['colour_above_coverage_px']} px have colour above their alpha (additive "
                                 "light such as a glow, or damaged premultiplication); unpremultiplied they exceed 1 "
                                 "and are clipped. Keep such layers premultiplied in float, or add them, not over them"))
        if not f["check"]["codes_match"]:
            found.append(finding("FAIL", "decode-mismatch", f"{f['output']} does not decode to the codes written"))
        tagged = f["check"]["colour_from_tags_delta_e2000"]
        linear8 = args.output_space.endswith("linear") and f["bits"] == 8
        if tagged["mean"] > 0.5 or (tagged["max"] > 2.0 and not linear8 and args.dither == "none"):
            found.append(finding("FAIL", "tags-disagree", f"{Path(f['output']).name} read through its own tags "
                                 f"({f['check']['tagged_as']}) is {tagged['mean']} dE2000 from the colour meant"))
    gamut = max(f["out_of_gamut_fraction"] for f in frames)
    if gamut > 0:
        found.append(finding("WARN", "out-of-gamut", f"up to {gamut:.2%} of pixels lay outside {args.output_space} and "
                             f"were {'reduced in chroma at fixed lightness and hue' if args.gamut == 'chroma' else 'clipped per channel'}"))
    if args.output_space.endswith("linear") and any(f["bits"] == 8 for f in frames):
        found.append(finding("WARN", "linear-8bit", "linear light in 8 bits bands in the shadows; write 16 bits"))
    if args.alpha_out == "premultiplied":
        found.append(finding("WARN", "premultiplied-png", "PNG defines straight alpha; a premultiplied PNG must be "
                             "labelled as such for the tool that reads it"))
    if args.tag == "none":
        found.append(finding("WARN", "untagged-output", "no colour tags written: every reader will assume sRGB"))
    dropped = sorted({item for f in frames for item in f["metadata_dropped"]})
    found.append(finding("PASS", "written", f"{len(frames)} file(s) written in {args.output_space}, decoded again and "
                         "checked", metadata_dropped=dropped))
    return {"output_space": args.output_space, "tags": args.tag, "gamut": args.gamut, "frames": frames,
            "findings": found, "status": overall(found)}


# ---------------------------------------------------------------- encode through ffmpeg and decode again
# The RGB <-> YCbCr conversion, range scaling and chroma subsampling are done here, not by ffmpeg's scaler,
# so the matrix stated is the matrix used whatever the ffmpeg version negotiates; ffmpeg only runs the codec.
KR_KB = {"bt709": (0.2126, 0.0722), "bt601": (0.299, 0.114), "bt2020": (0.2627, 0.0593)}
TAG_MATRIX = {"bt709": "bt709", "bt601": "smpte170m", "bt2020": "bt2020nc"}
MATRIX_FROM_TAG = {"bt709": "bt709", "smpte170m": "bt601", "bt470bg": "bt601", "bt2020nc": "bt2020", "bt2020c": "bt2020"}
PRIMARIES_TAG = {"srgb": "bt709", "display-p3": "smpte432", "rec2020": "bt2020"}
TRANSFER_TAG = {"bt709": "bt709", "srgb": "iec61966-2-1", "pq": "smpte2084", "hlg": "arib-std-b67"}
LUMA_709 = np.array([0.2126, 0.7152, 0.0722])


def find_ffmpeg(explicit=None):
    if explicit:
        return explicit
    found = shutil.which("ffmpeg")
    if found:
        return found
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        return None


def pixel_format(codec_args):
    """(name, (horizontal, vertical) chroma subsampling, bit depth) from the codec arguments' -pix_fmt."""
    match = re.search(r"-pix_fmt\s+(\S+)", codec_args)
    name = match.group(1) if match else "yuv420p"
    parsed = re.fullmatch(r"yuv(420|422|444)p(?:(10|12)le)?", name)
    if not parsed:
        raise ValueError(f"-pix_fmt {name}: encode handles planar yuv420p, yuv422p and yuv444p, optionally 10le or 12le")
    return name, {"420": (2, 2), "422": (2, 1), "444": (1, 1)}[parsed.group(1)], int(parsed.group(2) or 8)


def _down_h(c):
    """Halve chroma horizontally at the left (co-sited) position: [1 2 1] / 4 around each even column."""
    padded = np.pad(c, ((0, 0), (1, 1)), mode="edge")
    return 0.25 * padded[:, 0:-2:2] + 0.5 * padded[:, 1:-1:2] + 0.25 * padded[:, 2::2]


def _up_h(c):
    out = np.empty((c.shape[0], c.shape[1] * 2))
    out[:, 0::2] = c
    out[:, 1::2] = (c + np.concatenate([c[:, 1:], c[:, -1:]], 1)) / 2
    return out


def _up_v(c):
    """Chroma rows sit between luma rows 2j and 2j+1."""
    previous, following = np.concatenate([c[:1], c[:-1]], 0), np.concatenate([c[1:], c[-1:]], 0)
    out = np.empty((c.shape[0] * 2, c.shape[1]))
    out[0::2], out[1::2] = 0.75 * c + 0.25 * previous, 0.75 * c + 0.25 * following
    return out


def rgb_to_planes(rgb, matrix, value_range, subsampling, depth):
    """Encoded R'G'B' 0..1 -> quantised Y', Cb, Cr planes (limited 'tv' or full 'pc' range)."""
    kr, kb = KR_KB[matrix]
    y = kr * rgb[..., 0] + (1 - kr - kb) * rgb[..., 1] + kb * rgb[..., 2]
    cb, cr = (rgb[..., 2] - y) / (2 * (1 - kb)), (rgb[..., 0] - y) / (2 * (1 - kr))
    if subsampling[0] == 2:
        cb, cr = _down_h(cb), _down_h(cr)
    if subsampling[1] == 2:
        cb, cr = (cb[0::2] + cb[1::2]) / 2, (cr[0::2] + cr[1::2]) / 2
    top, scale = 2 ** depth - 1, 2 ** (depth - 8)
    if value_range == "tv":
        planes = [(16 + 219 * y) * scale, (128 + 224 * cb) * scale, (128 + 224 * cr) * scale]
    else:
        planes = [y * top, 2 ** (depth - 1) + top * cb, 2 ** (depth - 1) + top * cr]
    return [np.clip(np.round(p), 0, top).astype("<u2" if depth > 8 else np.uint8) for p in planes]


def planes_to_rgb(planes, matrix, value_range, subsampling, depth):
    """Y', Cb, Cr planes -> encoded R'G'B' (unclipped), upsampling chroma bilinearly from its siting."""
    y, cb, cr = (p.astype(np.float64) for p in planes)
    top, scale = 2 ** depth - 1, 2 ** (depth - 8)
    if value_range == "tv":
        y, cb, cr = (y / scale - 16) / 219, (cb / scale - 128) / 224, (cr / scale - 128) / 224
    else:
        y, cb, cr = y / top, (cb - 2 ** (depth - 1)) / top, (cr - 2 ** (depth - 1)) / top
    if subsampling[1] == 2:
        cb, cr = _up_v(cb), _up_v(cr)
    if subsampling[0] == 2:
        cb, cr = _up_h(cb), _up_h(cr)
    kr, kb = KR_KB[matrix]
    r, b = y + 2 * (1 - kr) * cr, y + 2 * (1 - kb) * cb
    return np.stack([r, (y - kr * r - kb * b) / (1 - kr - kb), b], -1)


def stream_info(ffmpeg, path):
    """Pixel format, range and colour tags of the first video stream, as ffmpeg reports them."""
    run = subprocess.run([ffmpeg, "-hide_banner", "-i", str(path)], capture_output=True, text=True)
    line = next((l for l in run.stderr.splitlines() if "Video:" in l), "")
    match = re.search(r"Video: .*?, (\w+)(?:\(([^)]*)\))?, (\d+)x(\d+)", line)
    info = {"line": line.strip(), "pix_fmt": None, "range": None, "matrix_tag": None, "primaries_tag": None,
            "transfer_tag": None}
    if not match:
        return info
    info["pix_fmt"] = match.group(1)
    for token in (match.group(2) or "").split(", "):
        if token in ("tv", "pc"):
            info["range"] = token
        elif "/" in token:
            info["matrix_tag"], info["primaries_tag"], info["transfer_tag"] = (token.split("/") + [None, None])[:3]
        elif token in MATRIX_FROM_TAG:
            info["matrix_tag"] = info["primaries_tag"] = info["transfer_tag"] = token
    return info


def decoded_planes(ffmpeg, path, pix_fmt, subsampling, depth, width, height):
    """Yield the decoded Y', Cb, Cr planes of each frame, exactly as the codec returns them."""
    command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(path), "-f", "rawvideo", "-pix_fmt", pix_fmt, "-"]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    cw, ch = width // subsampling[0], height // subsampling[1]
    dtype, unit = ("<u2", 2) if depth > 8 else (np.uint8, 1)
    shapes = [(height, width), (ch, cw), (ch, cw)]
    size = (width * height + 2 * cw * ch) * unit
    try:
        while True:
            data = process.stdout.read(size)
            if len(data) < size:
                break
            flat = np.frombuffer(data, dtype)
            ends = np.cumsum([0] + [h * w for h, w in shapes])
            yield [flat[ends[i]:ends[i + 1]].reshape(shapes[i]) for i in range(3)]
    finally:
        process.stdout.close()
        process.wait()


def _gradient(plane):
    gy, gx = np.gradient(plane)
    return np.hypot(gx, gy)


def local_mean(image, pick, radius=3):
    """Mean of the (2r+1)^2 window around each flat index in `pick`, from an integral image (edges shrink)."""
    h, w = image.shape[:2]
    integral = np.zeros((h + 1, w + 1, image.shape[2]))
    integral[1:, 1:] = image.cumsum(0).cumsum(1)
    ys, xs = np.divmod(pick, w)
    y0, y1 = np.clip(ys - radius, 0, h), np.clip(ys + radius + 1, 0, h)
    x0, x1 = np.clip(xs - radius, 0, w), np.clip(xs + radius + 1, 0, w)
    total = integral[y1, x1] - integral[y0, x1] - integral[y1, x0] + integral[y0, x0]
    return total / ((y1 - y0) * (x1 - x0))[:, None]


def hdr_nits(codes, transfer):
    """PQ or HLG Rec. 2020 codes -> display light in cd/m2 (HLG on its 1000 cd/m2 reference display)."""
    return cc.pq_eotf(codes) if transfer == "pq" else cc.hlg_ootf(cc.hlg_inverse_oetf(codes), 1000.0)


def difference(a, b, space, transfer):
    """Per-pixel colour difference of two code arrays: CIEDE2000 for SDR, BT.2124 dE ITP for PQ and HLG."""
    if transfer in ("pq", "hlg"):
        return cc.delta_e_itp(cc.ictcp_from_rec2020_nits(hdr_nits(a, transfer)),
                              cc.ictcp_from_rec2020_nits(hdr_nits(b, transfer)))
    return cc.delta_e2000(_lab65(cc.to_xyz65(a, space)), _lab65(cc.to_xyz65(b, space)))


def frame_metrics(source, decoded, space, pick, transfer="sdr"):
    """Flat-area colour shift (7x7 local means at sampled pixels whose source window is flat, so edge, chroma
    siting and block damage stay out of it) and whole-picture difference at the sampled pixels `pick`; edge
    contrast kept in luma and chroma, and 8x8 block-boundary emphasis, over the whole frame."""
    mean_s = local_mean(source, pick)
    spread = np.sqrt(np.maximum(local_mean(source * source, pick) - mean_s ** 2, 0)).max(axis=-1)
    flat_pick = pick[spread < 0.01] if np.sum(spread < 0.01) >= 100 else pick
    blur_s, blur_d = local_mean(source, flat_pick), local_mean(decoded, flat_pick)
    flat = difference(blur_s, blur_d, space, transfer)
    whole = difference(source.reshape(-1, 3)[pick], decoded.reshape(-1, 3)[pick], space, transfer)
    luma_s, luma_d = source @ LUMA_709, decoded @ LUMA_709
    g_s, g_d = _gradient(luma_s), _gradient(luma_d)
    edges = g_s > max(np.percentile(g_s, 90), 0.02)
    if transfer in ("pq", "hlg"):
        ok_s = cc.ictcp_from_rec2020_nits(hdr_nits(source, transfer))
        ok_d = cc.ictcp_from_rec2020_nits(hdr_nits(decoded, transfer))
        floor = 0.002
    else:
        ok_s, ok_d = cc.convert(source, space, "oklab"), cc.convert(decoded, space, "oklab")
        floor = 0.01
    c_s = np.hypot(_gradient(ok_s[..., 1]), _gradient(ok_s[..., 2]))
    c_d = np.hypot(_gradient(ok_d[..., 1]), _gradient(ok_d[..., 2]))
    colour_edges = c_s > max(np.percentile(c_s, 90), floor)
    error = luma_d - luma_s
    blocking = None
    if min(error.shape) >= 24:
        ratios = []
        for diffs in (np.abs(np.diff(error, axis=1)), np.abs(np.diff(error, axis=0)).T):
            inner = np.delete(diffs, np.s_[7::8], axis=1)
            ratios.append(float(diffs[:, 7::8].mean() / max(inner.mean(), 1e-9)))
        blocking = round(max(ratios), 3)
    return {"mean_difference": round(float(whole.mean()), 3), "p95_difference": round(float(np.percentile(whole, 95)), 3),
            "flat_difference": round(float(flat.mean()), 3),
            "luma_edge_contrast_kept": round(float(g_d[edges].sum() / g_s[edges].sum()), 3) if edges.any() else None,
            "chroma_edge_contrast_kept": round(float(c_d[colour_edges].sum() / c_s[colour_edges].sum()), 3)
            if colour_edges.any() else None, "block_boundary_ratio": blocking}, blur_s, blur_d


def _read_rgb(path):
    array, info = read_image(path)
    if array.shape[-1] in (2, 4):
        raise ValueError(f"{Path(path).name} carries alpha, which a video encode drops; flatten it first "
                         "(convert --alpha-out flatten) or use an alpha-capable codec deliberately")
    return (array if array.shape[-1] == 3 else np.repeat(array, 3, -1)), info["bits"]


def encode(args):
    import shlex
    from colour_pipeline_audit import rank_mismatches
    ffmpeg = find_ffmpeg(args.ffmpeg)
    if not ffmpeg:
        raise ValueError("ffmpeg not found: put it on PATH, pass --ffmpeg, or install the imageio-ffmpeg package")
    paths = [p for p in list_frames(args.frames, args.pattern) if p.suffix.lower() in IMAGE_SUFFIXES]
    if not paths:
        raise ValueError("no image frames found")
    if args.stride < 1:
        raise ValueError("--stride must be 1 or more")
    codec_args = shlex.split(args.codec_args)
    pix_fmt, subsampling, depth = pixel_format(args.codec_args)
    if "-pix_fmt" not in codec_args:
        codec_args += ["-pix_fmt", pix_fmt]
    first, _ = _read_rgb(paths[0])
    height, width = first.shape[:2]
    if width % subsampling[0] or height % subsampling[1]:
        raise ValueError(f"{width}x{height} cannot carry {pix_fmt}: pad to even dimensions with convert --canvas")
    out = Path(args.out).expanduser().resolve()
    if out.exists() and not args.force:
        raise FileExistsError(f"output exists: {out}; pass --force to replace it")
    out.parent.mkdir(parents=True, exist_ok=True)
    tag_matrix = args.matrix if args.tag_matrix == "same" else args.tag_matrix
    if tag_matrix == "none":
        label = "setparams=colorspace=unknown:color_primaries=unknown:color_trc=unknown:range=unknown"
        tags = []
    else:
        label = (f"setparams=colorspace={TAG_MATRIX[tag_matrix]}:color_primaries={PRIMARIES_TAG[args.primaries]}:"
                 f"color_trc={TRANSFER_TAG[args.transfer_tag]}:range={args.range}")
        tags = ["-colorspace", TAG_MATRIX[tag_matrix], "-color_primaries", PRIMARIES_TAG[args.primaries],
                "-color_trc", TRANSFER_TAG[args.transfer_tag], "-color_range", args.range]
    command = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", pix_fmt,
               "-s", f"{width}x{height}", "-framerate", str(args.fps), "-i", "-", "-vf", label, *codec_args, *tags, str(out)]
    process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    try:
        for path in paths:
            frame, _ = _read_rgb(path)
            if frame.shape[:2] != (height, width):
                raise ValueError(f"{path.name} is {frame.shape[1]}x{frame.shape[0]}, not {width}x{height}")
            planes = rgb_to_planes(np.clip(frame, 0, 1), args.matrix, args.range, subsampling, depth)
            try:
                process.stdin.write(b"".join(p.tobytes() for p in planes))
            except OSError:
                break                                         # ffmpeg stopped reading; its message follows
        try:
            process.stdin.close()
        except OSError:
            pass
    except Exception:
        process.kill()
        raise
    error = process.stderr.read().decode("utf-8", "replace")
    if process.wait() != 0:
        raise ValueError(f"ffmpeg failed: {error.strip()[-600:]}")
    stream = stream_info(ffmpeg, out)
    guess = "bt601" if height < 720 else "bt709"
    tagged = MATRIX_FROM_TAG.get(stream["matrix_tag"] or "")
    readings = {"as_tagged": (tagged, stream["range"] or "tv")} if tagged else {}
    if readings.get("as_tagged") != (guess, "tv"):            # identical readings are measured once
        readings["untagged_guess"] = (guess, "tv")
    hdr = args.transfer_tag in ("pq", "hlg")
    metric = "dE ITP" if hdr else "dE2000"
    collected = {name: {"frames": [], "indices": [], "s": [], "d": []} for name in readings}
    rng = np.random.default_rng(1)
    count, probe = 0, None
    for index, planes in enumerate(decoded_planes(ffmpeg, out, stream["pix_fmt"] or pix_fmt, subsampling, depth,
                                                  width, height)):
        if index >= len(paths):
            break
        count += 1
        if index % args.stride:
            continue
        source, _ = _read_rgb(paths[index])
        pick = rng.choice(width * height, size=min(width * height, 60000), replace=False)
        probe = probe or (planes, source, pick)
        for name, (matrix, value_range) in readings.items():
            decoded = np.clip(planes_to_rgb(planes, matrix, value_range, subsampling, depth), 0, 1)
            metrics, blur_s, blur_d = frame_metrics(source, decoded, args.primaries, pick, args.transfer_tag)
            collected[name]["frames"].append(metrics)
            collected[name]["indices"].append(index)
            collected[name]["s"].append(blur_s[:3000])
            collected[name]["d"].append(blur_d[:3000])
    if count != len(paths):
        raise ValueError(f"the video decoded to {count} frames, not {len(paths)}")
    results = {}
    for name, (matrix, value_range) in readings.items():
        frames = collected[name]["frames"]
        flats = [m["flat_difference"] for m in frames]
        if hdr:                                               # which matrix and range the stream was really made with
            planes, source, pick = probe
            ranking = []
            for m in KR_KB:
                for r in ("tv", "pc"):
                    decoded = np.clip(planes_to_rgb(planes, m, r, subsampling, depth), 0, 1)
                    d = difference(local_mean(source, pick), local_mean(decoded, pick), args.primaries, "pq"
                                   if args.transfer_tag == "pq" else "hlg")
                    ranking.append({"hypothesis": "as intended" if (m, r) == (matrix, value_range) else
                                    f"converted with {m} {r}-range but read as {matrix} {value_range}-range",
                                    "mean_difference": round(float(d.mean()), 3)})
            likely = sorted(ranking, key=lambda x: x["mean_difference"])[:3]
        else:
            likely = [{"hypothesis": r["hypothesis"], "mean_difference": r["mean_delta_e2000"]}
                      for r in rank_mismatches(np.concatenate(collected[name]["s"]), np.concatenate(collected[name]["d"]))[:3]]
        results[name] = {"matrix": matrix, "range": value_range, "metric": metric,
                         "frames_analysed": collected[name]["indices"],
                         "flat_difference_mean": round(float(np.mean(flats)), 3),
                         "flat_step_max": round(float(np.max(np.abs(np.diff(flats)))), 3) if len(flats) > 1 else 0.0,
                         "worst_frame": collected[name]["indices"][int(np.argmax([m["mean_difference"] for m in frames]))],
                         "likely_cause": likely, "frames": frames}
    main = results.get("as_tagged", results.get("untagged_guess"))
    if "untagged_guess" not in results:
        results["untagged_guess"] = {"matrix": guess, "range": "tv", "same_as": "as_tagged",
                                     "flat_difference_mean": main["flat_difference_mean"]}
    found = []
    if not tagged:
        found.append(finding("WARN", "untagged-stream", f"no colour tags: players guess, commonly BT.601 below 720 "
                             f"lines and BT.709 from 720 up; this {height}-line video would be read as {guess}"))
    if hdr and (args.primaries != "rec2020" or args.matrix != "bt2020"):
        found.append(finding("WARN", "hdr-not-bt2020", "PQ and HLG delivery normally carries Rec. 2020 primaries and "
                             "the BT.2020 matrix; check what the platform accepts"))
    tolerance = args.tolerance if args.tolerance is not None else (3.0 if hdr else 1.5)
    best = main["likely_cause"][0]
    intended = next((c["mean_difference"] for c in main["likely_cause"] if c["hypothesis"] == "as intended"), math.inf)
    if best["hypothesis"] != "as intended" and best["mean_difference"] < 0.7 * intended and intended > tolerance / 2:
        found.append(finding("FAIL", "colour-shift", f"flat areas moved {main['flat_difference_mean']} {metric} after "
                             f"decode; most likely: {best['hypothesis']} ({best['mean_difference']} left)"))
    elif main["flat_difference_mean"] > tolerance:
        found.append(finding("WARN", "colour-shift-unexplained", f"flat areas moved {main['flat_difference_mean']} "
                             f"{metric} after decode and no interpretation mistake explains it: compression or "
                             "quantisation; raise the quality or bit depth"))
    if tagged and results["untagged_guess"]["flat_difference_mean"] > tolerance:
        found.append(finding("WARN", "guessing-players-shift", f"a player that ignores the tags and assumes {guess} "
                             f"shows a {results['untagged_guess']['flat_difference_mean']} {metric} shift"))
    luma = [m["luma_edge_contrast_kept"] for m in main["frames"] if m["luma_edge_contrast_kept"] is not None]
    chroma = [m["chroma_edge_contrast_kept"] for m in main["frames"] if m["chroma_edge_contrast_kept"] is not None]
    blocks = [m["block_boundary_ratio"] for m in main["frames"] if m["block_boundary_ratio"] is not None]
    if luma and min(luma) < 0.85:
        found.append(finding("WARN", "detail-softened", f"luma edge contrast kept falls to {min(luma)}: thin lines "
                             "thin out and small gaps close; raise quality, enlarge the marks, or remove sharpening "
                             "that feeds noise to the encoder"))
    if luma and max(luma) > 1.15:
        found.append(finding("WARN", "edges-exaggerated", f"luma edge contrast rises to {max(luma)}: ringing or "
                             "sharpening around edges"))
    if chroma and min(chroma) < 0.7:
        found.append(finding("WARN", "chroma-detail-lost", f"colour edge contrast kept falls to {min(chroma)}: "
                             f"{pix_fmt} carries colour at reduced resolution; put fine distinctions in luminance "
                             "or deliver 4:4:4"))
    if blocks and max(blocks) > 1.3:
        found.append(finding("WARN", "blocking", f"error concentrates on the 8x8 grid (ratio {max(blocks)}): raise "
                             "the bitrate or quality for this content"))
    if main["flat_step_max"] > 0.75:
        found.append(finding("WARN", "error-pumping", f"the flat-area error jumps {main['flat_step_max']} {metric} between "
                             "frames, typically at keyframes; raise quality or adjust the keyframe interval"))
    if not found:
        found.append(finding("PASS", "delivered", "colour and detail survive the encode within tolerance"))
    return {"output": str(out), "pix_fmt": pix_fmt, "conversion": {"matrix": args.matrix, "range": args.range},
            "ffmpeg": " ".join([Path(command[0]).name] + command[1:]), "stream": stream, "decodes": results,
            "findings": found, "status": overall(found)}


def write_profile(args):
    data = build_icc(args.space, args.description)
    written = write_bytes(args.out, data, args.force)
    _, match, _ = icc_source(data)
    return {"space": cc.space_name(args.space), "output": written, "bytes": len(data), "reads_back_as": match,
            "findings": [finding("PASS", "written", f"ICC v2 matrix/TRC profile for {match}")], "status": "PASS"}


# ---------------------------------------------------------------- command line
def parse_canvas(text):
    match = re.fullmatch(r"(\d+)x(\d+)", str(text).strip().lower())
    if not match or int(match.group(1)) < 1 or int(match.group(2)) < 1:
        raise argparse.ArgumentTypeError("canvas is WIDTHxHEIGHT, e.g. 1920x1080")
    return int(match.group(1)), int(match.group(2))


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--self-test", action="store_true")
    sub = parser.add_subparsers(dest="command")

    def common(p):
        p.add_argument("--report", help="also write the JSON report here")
        p.add_argument("--force", action="store_true", help="replace existing outputs")

    p = sub.add_parser("convert")
    p.add_argument("--input", help="one picture")
    p.add_argument("--frames", help="a folder of pictures instead")
    p.add_argument("--pattern", default="*")
    p.add_argument("--out-dir", required=True)
    p.add_argument("--source-space", default="auto", help="auto (from the file's tags) or an RGB space name")
    p.add_argument("--output-space", default="srgb", choices=OUTPUT_SPACES)
    p.add_argument("--gamut", choices=("chroma", "clip"), default="chroma")
    p.add_argument("--alpha-in", choices=("straight", "premultiplied"), default="straight")
    p.add_argument("--alpha-out", choices=("straight", "premultiplied", "flatten"), default="straight")
    p.add_argument("--background", default="#000000", help="sRGB colour under flattened or padded areas")
    p.add_argument("--canvas", type=parse_canvas, help="WIDTHxHEIGHT of the delivered frame")
    p.add_argument("--fit", choices=("contain", "cover", "stretch", "none"), default="contain")
    p.add_argument("--allow-crop", action="store_true", help="let cover crop the picture")
    p.add_argument("--bits", type=int, choices=(8, 16), help="default 16 for linear output or 16-bit input, else 8")
    p.add_argument("--dither", choices=("none", "static", "per-frame"), default="none")
    p.add_argument("--bleed", type=int, default=0, help="pixels of edge colour spread under zero alpha")
    p.add_argument("--orientation", choices=("apply", "ignore"), default="apply")
    p.add_argument("--tag", choices=("both", "icc", "cicp", "none"), default="both")
    common(p)

    p = sub.add_parser("encode")
    p.add_argument("--frames", required=True, help="folder of frames already in the delivery colour space")
    p.add_argument("--pattern", default="*")
    p.add_argument("--out", required=True, help="video file, e.g. out.mp4")
    p.add_argument("--fps", type=float, default=24.0)
    p.add_argument("--primaries", choices=tuple(PRIMARIES_TAG), default="srgb", help="what the frames' RGB means")
    p.add_argument("--matrix", choices=tuple(TAG_MATRIX), default="bt709", help="RGB to YCbCr conversion matrix")
    p.add_argument("--tag-matrix", choices=("same",) + tuple(TAG_MATRIX) + ("none",), default="same",
                   help="matrix written in the stream's tags; 'none' writes no colour tags")
    p.add_argument("--transfer-tag", choices=tuple(TRANSFER_TAG), default="bt709")
    p.add_argument("--range", choices=("tv", "pc"), default="tv")
    p.add_argument("--codec-args", default="-c:v libx264 -preset medium -crf 18 -pix_fmt yuv420p",
                   help="encoder arguments; pass as --codec-args='-c:v ...' because the value starts with a dash")
    p.add_argument("--ffmpeg", help="path to ffmpeg")
    p.add_argument("--tolerance", type=float, help="flat-area mean difference accepted: default 1.5 dE2000 for SDR, "
                   "3 dE ITP for PQ and HLG (10-bit PQ quantisation and 4:2:0 alone reach 1 to 2)")
    p.add_argument("--stride", type=int, default=1, help="analyse every Nth frame of a long sequence")
    common(p)

    p = sub.add_parser("profile")
    p.add_argument("--space", required=True, help="srgb, display-p3, rec2020, their -linear forms, acescg, ...")
    p.add_argument("--out", required=True, help=".icc file")
    p.add_argument("--description")
    common(p)
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    handlers = {"convert": convert, "encode": encode, "profile": write_profile}
    if args.command not in handlers:
        parser.error("choose convert, encode or profile, or pass --self-test")
    try:
        result = handlers[args.command](args)
    except (ValueError, KeyError, FileExistsError, FileNotFoundError, OSError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    emit_json(result, args.report, args.force)
    return 0 if result["status"] != "FAIL" else 1


# ---------------------------------------------------------------- self-test
def self_test():
    import tempfile
    from PIL import Image, ImageCms, ImageOps
    parser = build_parser()
    rng = np.random.default_rng(3)
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)

        # ICC: LittleCMS converts through the written Display P3 profile as this module does; profiles written
        # here and LittleCMS's own (v4, parametric curves) are recognised by their colorants and curves
        p3 = build_icc("display-p3")
        assert icc_source(p3)[1] == "display-p3" and icc_source(build_icc("rec2020-linear"))[1] == "rec2020-linear"
        lcms_srgb = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        assert icc_source(lcms_srgb)[1] == "srgb", icc_source(lcms_srgb)
        codes = rng.integers(0, 256, (32, 32, 3)).astype(np.uint8)
        lcms = np.asarray(ImageCms.profileToProfile(Image.fromarray(codes), ImageCms.ImageCmsProfile(io.BytesIO(p3)),
                                                    ImageCms.createProfile("sRGB"), renderingIntent=1), dtype=float)
        ours = cc.convert(codes / 255.0, "display-p3", "srgb") * 255
        inside = np.all((ours >= 0.5) & (ours <= 254.5), axis=-1)
        assert np.max(np.abs(lcms[inside] - ours[inside])) < 2.5, np.max(np.abs(lcms[inside] - ours[inside]))

        # orientation: all eight EXIF values match Pillow's exif_transpose
        base = rng.integers(0, 256, (5, 7, 3)).astype(np.uint8)
        for value in range(1, 9):
            exif = Image.Exif()
            exif[0x0112] = value
            Image.fromarray(base).save(root / f"o{value}.png", exif=exif)
            rgb, _, _, meta = load_source(root / f"o{value}.png")
            with Image.open(root / f"o{value}.png") as image:
                expected = np.asarray(ImageOps.exif_transpose(image).convert("RGB"))
            assert meta["orientation"] == value
            assert np.array_equal(np.round(orient(rgb, value) * 255).astype(np.uint8), expected), value

        # convert: 16-bit Display P3 RGBA tagged by ICC -> 8-bit sRGB on a larger canvas, straight alpha kept
        yy, xx = np.mgrid[0:40, 0:60]
        picture = np.stack([xx / 59, yy / 39, np.full(xx.shape, 0.3)], -1)
        picture[4:16, 4:20] = [0.0, 1.0, 0.0]                                  # Display P3 green, beyond sRGB
        alpha = np.clip((59 - xx) / 14, 0, 1)
        codes16 = np.round(np.dstack([picture, alpha]) * 65535).astype(np.uint16)
        (root / "p3.png").write_bytes(png_bytes(codes16, 16, tag_chunks("display-p3", "icc")))
        report = convert(parser.parse_args(["convert", "--input", str(root / "p3.png"), "--out-dir", str(root / "a"),
                                            "--canvas", "120x100", "--bits", "8"]))
        frame = report["frames"][0]
        assert frame["source"] == "display-p3" and frame["check"]["codes_match"], frame
        assert frame["placement"] == {"canvas": [120, 100], "scaled": [120, 80], "offset": [0, 10], "cropped_px": [0, 0]}
        assert frame["out_of_gamut_fraction"] > 0 and report["status"] == "WARN", report["findings"]
        out = read_image(root / "a" / "p3.png")[0]
        assert out.shape == (100, 120, 4) and out[:10, :, 3].max() == 0 and out[50, 20, 3] == 1.0
        green_hue = cc.convert([0.0, 1.0, 0.0], "display-p3", "oklch")[2]
        delivered_hue = cc.convert(out[10 + 20, 22, :3], "srgb", "oklch")[2]
        assert abs(delivered_hue - green_hue) < 3.0, (delivered_hue, green_hue)

        # premultiplied in -> straight out recovers the colour; untagged input is reported
        colour = np.array([0.8, 0.4, 0.2])
        premultiplied = np.round(np.dstack([np.broadcast_to(colour * 0.5, (8, 8, 3)), np.full((8, 8), 0.5)]) * 255)
        (root / "pm.png").write_bytes(png_bytes(premultiplied.astype(np.uint8), 8))
        report = convert(parser.parse_args(["convert", "--input", str(root / "pm.png"), "--out-dir", str(root / "b"),
                                            "--alpha-in", "premultiplied"]))
        out = read_image(root / "b" / "pm.png")[0]
        assert np.max(np.abs(out[4, 4, :3] - colour)) < 2.5 / 255, out[4, 4]
        assert "untagged-source" in {f["code"] for f in report["findings"]}

        # flatten: half-covered white over black is mixed in linear light (code 188), not in codes (128)
        (root / "half.png").write_bytes(png_bytes(np.dstack([np.full((8, 8, 3), 255), np.full((8, 8), 128)]).astype(np.uint8),
                                                  8, tag_chunks("srgb", "both")))
        report = convert(parser.parse_args(["convert", "--input", str(root / "half.png"), "--out-dir", str(root / "c"),
                                            "--alpha-out", "flatten"]))
        out = read_image(root / "c" / "half.png")[0]
        assert out.shape == (8, 8, 3) and round(out[0, 0, 0] * 255) == round(cc.srgb_encode(128 / 255) * 255) == 188
        assert report["frames"][0]["flatten_edges"]["max"] > 10

        # cover refuses to crop unless allowed; linear 16-bit reads back through its tags exactly;
        # pixels converted to Display P3 but written untagged contradict their (absent) tags
        try:
            convert(parser.parse_args(["convert", "--input", str(root / "p3.png"), "--out-dir", str(root / "d"),
                                       "--canvas", "40x40", "--fit", "cover"]))
            raise AssertionError("cover cropped without --allow-crop")
        except ValueError:
            pass
        report = convert(parser.parse_args(["convert", "--input", str(root / "p3.png"), "--out-dir", str(root / "e"),
                                            "--output-space", "rec2020-linear"]))
        assert report["frames"][0]["bits"] == 16 and report["frames"][0]["check"]["colour_from_tags_delta_e2000"]["max"] < 0.05
        assert report["frames"][0]["check"]["tagged_as"] == "rec2020-linear"
        report = convert(parser.parse_args(["convert", "--input", str(root / "p3.png"), "--out-dir", str(root / "f"),
                                            "--output-space", "display-p3", "--tag", "none"]))
        assert report["status"] == "FAIL" and "tags-disagree" in {f["code"] for f in report["findings"]}

        # YCbCr: 4:4:4 round trips within quantisation in either range; 4:2:0 keeps flat colour exactly; the
        # BT.709/BT.601 swap here is the same mistake colour_pipeline_audit's trace hypothesis models
        sample = rng.random((8, 8, 3))
        for value_range in ("tv", "pc"):
            back = planes_to_rgb(rgb_to_planes(sample, "bt709", value_range, (1, 1), 10), "bt709", value_range, (1, 1), 10)
            assert np.max(np.abs(back - sample)) < 3.0 / 876, (value_range, np.max(np.abs(back - sample)))
        flat = np.broadcast_to([0.7, 0.3, 0.2], (8, 8, 3))
        back = planes_to_rgb(rgb_to_planes(flat, "bt709", "tv", (2, 2), 8), "bt709", "tv", (2, 2), 8)
        assert np.max(np.abs(back - flat)) < 1.5 / 219
        from colour_pipeline_audit import HYPOTHESES
        swapped = planes_to_rgb(rgb_to_planes(flat, "bt601", "tv", (1, 1), 10), "bt709", "tv", (1, 1), 10)
        assert np.max(np.abs(swapped - HYPOTHESES["BT.601 video decoded with the BT.709 matrix"](flat))) < 3.0 / 876

        # encode: a correct BT.709 encode survives; a BT.601-converted stream tagged BT.709 is caught and named
        ffmpeg = find_ffmpeg()
        if ffmpeg is None:
            print("colour_delivery self-test: encode NOT RUN (no ffmpeg)")
        else:
            palette = [[0.85, 0.1, 0.1], [0.1, 0.7, 0.2], [0.15, 0.25, 0.9], [0.9, 0.85, 0.1], [0.1, 0.8, 0.85],
                       [0.8, 0.2, 0.75], [0.87, 0.68, 0.55], [0.5, 0.5, 0.5], [0.15, 0.15, 0.15], [0.95, 0.95, 0.95],
                       [0.55, 0.35, 0.2], [0.3, 0.45, 0.6]]
            tiles = np.array(palette).reshape(3, 4, 3)
            scene = np.repeat(np.repeat(tiles, 22, 0), 24, 1)[:64, :96]
            (root / "frames").mkdir()
            for index in range(6):
                frame = scene.copy()
                frame[30, :] = 0.05
                frame[:, 10 + 12 * index:13 + 12 * index] = 1.0
                (root / "frames" / f"f{index:03d}.png").write_bytes(png_bytes(np.round(frame * 255).astype(np.uint8), 8))
            good = encode(parser.parse_args(["encode", "--frames", str(root / "frames"), "--out", str(root / "ok.mp4")]))
            codes = {f["code"] for f in good["findings"]}
            assert good["stream"]["matrix_tag"] == "bt709" and good["decodes"]["as_tagged"]["flat_difference_mean"] < 1.5, good
            assert "colour-shift" not in codes and "guessing-players-shift" in codes, codes
            bad = encode(parser.parse_args(["encode", "--frames", str(root / "frames"), "--out", str(root / "bad.mp4"),
                                            "--matrix", "bt601", "--tag-matrix", "bt709"]))
            assert bad["status"] == "FAIL", bad["findings"]
            assert bad["decodes"]["as_tagged"]["likely_cause"][0]["hypothesis"] == "BT.601 video decoded with the BT.709 matrix"
            # HDR10: PQ Rec. 2020 frames through HEVC 10-bit, measured in dE ITP; a BT.709-converted stream
            # tagged BT.2020 is traced to its real matrix
            (root / "pq").mkdir()
            nits = cc.apply_matrix(cc.rgb_matrices("rec2020-linear")[1],
                                   cc.apply_matrix(cc.rgb_matrices("srgb-linear")[0], cc.srgb_decode(scene))) * 203.0
            for index in range(4):
                frame = cc.pq_inverse_eotf(np.clip(nits, 0, None))
                frame[:, 10 + 12 * index:13 + 12 * index] = float(cc.pq_inverse_eotf(1000.0))
                (root / "pq" / f"p{index:03d}.png").write_bytes(
                    png_bytes(np.round(frame * 65535).astype(np.uint16), 16, [(b"cICP", bytes([9, 16, 0, 1]))]))
            hevc = "--codec-args=-c:v libx265 -preset fast -crf 12 -pix_fmt yuv420p10le -x265-params log-level=error"
            hdr10 = encode(parser.parse_args(["encode", "--frames", str(root / "pq"), "--out", str(root / "hdr.mp4"),
                                              "--primaries", "rec2020", "--matrix", "bt2020", "--transfer-tag", "pq", hevc]))
            reading = hdr10["decodes"]["as_tagged"]
            assert hdr10["stream"]["transfer_tag"] == "smpte2084" and reading["metric"] == "dE ITP", hdr10["stream"]
            assert reading["flat_difference_mean"] < 3.0 and reading["likely_cause"][0]["hypothesis"] == "as intended", reading
            assert not [f for f in hdr10["findings"] if f["code"].startswith("colour-shift")], hdr10["findings"]
            wrong = encode(parser.parse_args(["encode", "--frames", str(root / "pq"), "--out", str(root / "hdr_bad.mp4"),
                                              "--primaries", "rec2020", "--matrix", "bt709", "--tag-matrix", "bt2020",
                                              "--transfer-tag", "pq", hevc]))
            assert wrong["status"] == "FAIL" and wrong["decodes"]["as_tagged"]["likely_cause"][0]["hypothesis"] == \
                "converted with bt709 tv-range but read as bt2020 tv-range", wrong["decodes"]["as_tagged"]["likely_cause"]
    print("colour_delivery self-test: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())

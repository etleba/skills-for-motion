#!/usr/bin/env python3
"""Colour mathematics shared by the Grading Colour and Light scripts. Import only; there is no command line.

Coordinates
  RGB spaces built from primaries and white: sRGB, Display P3, Rec. 2020, ACEScg and ACES2065-1, each
  encoded or linear; CIE XYZ (D65, and D50 through Bradford adaptation); CIELAB and LCh with an explicit
  reference white; Oklab and OkLCh (Ottosson 2020, defined through linear sRGB); CAM16 under stated viewing
  conditions, with CAM16-UCS; HCT (CAM16 hue and chroma with CIE L* tone, as Material colour uses it).
Measures
  WCAG 2 relative luminance and contrast ratio; APCA-W3 0.0.98G-4g Lc; colour differences CIE76, CIE94
  (graphic arts), CIEDE2000, Oklab and CAM16-UCS; Nayatani (1997) Helmholtz-Kohlrausch lightness.
Operations
  chromatic adaptation (Bradford, CAT16); gamut tests and mapping (clip, strict chroma reduction, the
  CSS Color 4 algorithm, adaptive-lightness projection); colour-vision-deficiency simulation (Brettel
  1997, Viénot 1999, Machado 2009 with severity); PQ and HLG transfer functions; light colour from
  correlated colour temperature (Planckian locus after Kim et al. 2002, and CIE daylight).
Every array function works on the last axis, so a single colour and a whole image use the same code.
"""
from __future__ import annotations

import math

import numpy as np

# ---------------------------------------------------------------- whites, primaries, matrices
WHITES_XY = {"D65": (0.3127, 0.3290), "D50": (0.3457, 0.3585), "ACES": (0.32168, 0.33767)}

PRIMARIES = {
    "srgb": ((0.640, 0.330), (0.300, 0.600), (0.150, 0.060), "D65"),
    "display-p3": ((0.680, 0.320), (0.265, 0.690), (0.150, 0.060), "D65"),
    "rec2020": ((0.708, 0.292), (0.170, 0.797), (0.131, 0.046), "D65"),
    "acescg": ((0.713, 0.293), (0.165, 0.830), (0.128, 0.044), "ACES"),
    "aces2065-1": ((0.7347, 0.2653), (0.0, 1.0), (0.0001, -0.077), "ACES"),
}


def xy_to_xyz(x, y):
    return np.array([x / y, 1.0, (1.0 - x - y) / y])


def white_xyz(name):
    return xy_to_xyz(*WHITES_XY[name])


def rgb_to_xyz_matrix(primaries, white_xy):
    """Normalised primary matrix: columns are the primaries' XYZ, scaled so RGB (1,1,1) maps to the white."""
    p = np.column_stack([xy_to_xyz(*xy) for xy in primaries])
    return p * np.linalg.solve(p, xy_to_xyz(*white_xy))


BRADFORD = np.array([[0.8951, 0.2664, -0.1614], [-0.7502, 1.7135, 0.0367], [0.0389, -0.0685, 1.0296]])
CAT16 = np.array([[0.401288, 0.650173, -0.051461], [-0.250268, 1.204414, 0.045854],
                  [-0.002079, 0.048952, 0.953127]])


def adaptation_matrix(source_white, destination_white, cat=BRADFORD):
    """von Kries scaling in a cone-like space: XYZ under source white -> corresponding XYZ under destination."""
    s = cat @ np.asarray(source_white, float)
    d = cat @ np.asarray(destination_white, float)
    return np.linalg.inv(cat) @ np.diag(d / s) @ cat


def apply_matrix(m, values):
    return np.asarray(values, dtype=np.float64) @ np.asarray(m).T


# ---------------------------------------------------------------- transfer functions
def srgb_decode(v):
    """sRGB piecewise curve, extended to negative values by symmetry (as CSS Color 4 does)."""
    v = np.asarray(v, dtype=np.float64)
    a = np.abs(v)
    return np.sign(v) * np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)


def srgb_encode(v):
    v = np.asarray(v, dtype=np.float64)
    a = np.abs(v)
    return np.sign(v) * np.where(a <= 0.0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - 0.055)


_R2020_ALPHA, _R2020_BETA = 1.09929682680944, 0.018053968510807


def rec2020_decode(v):
    """Inverse of the Rec. 2020 (and Rec. 709) camera OETF, as CSS Color 4 uses for rec2020."""
    v = np.asarray(v, dtype=np.float64)
    a = np.abs(v)
    return np.sign(v) * np.where(a < _R2020_BETA * 4.5, a / 4.5, ((a + _R2020_ALPHA - 1) / _R2020_ALPHA) ** (1 / 0.45))


def rec2020_encode(v):
    v = np.asarray(v, dtype=np.float64)
    a = np.abs(v)
    return np.sign(v) * np.where(a < _R2020_BETA, 4.5 * a, _R2020_ALPHA * a ** 0.45 - (_R2020_ALPHA - 1))


def gamma_decode(v, gamma):
    v = np.asarray(v, dtype=np.float64)
    return np.sign(v) * np.abs(v) ** gamma


def gamma_encode(v, gamma):
    v = np.asarray(v, dtype=np.float64)
    return np.sign(v) * np.abs(v) ** (1.0 / gamma)


_PQ_M1, _PQ_M2 = 2610 / 16384, 2523 / 4096 * 128
_PQ_C1, _PQ_C2, _PQ_C3 = 3424 / 4096, 2413 / 4096 * 32, 2392 / 4096 * 32


def pq_eotf(e):
    """SMPTE ST 2084: non-linear signal 0..1 -> absolute luminance in cd/m^2 (0..10000)."""
    p = np.clip(np.asarray(e, dtype=np.float64), 0, 1) ** (1 / _PQ_M2)
    return 10000.0 * (np.maximum(p - _PQ_C1, 0) / (_PQ_C2 - _PQ_C3 * p)) ** (1 / _PQ_M1)


def pq_inverse_eotf(nits):
    y = np.clip(np.asarray(nits, dtype=np.float64) / 10000.0, 0, 1) ** _PQ_M1
    return ((_PQ_C1 + _PQ_C2 * y) / (1 + _PQ_C3 * y)) ** _PQ_M2


_HLG_A = 0.17883277
_HLG_B = 1 - 4 * _HLG_A
_HLG_C = 0.5 - _HLG_A * math.log(4 * _HLG_A)


def hlg_oetf(e):
    """BT.2100 HLG OETF: normalised scene light 0..1 -> signal 0..1."""
    e = np.clip(np.asarray(e, dtype=np.float64), 0, 1)
    return np.where(e <= 1 / 12, np.sqrt(3 * e), _HLG_A * np.log(np.maximum(12 * e - _HLG_B, 1e-12)) + _HLG_C)


def hlg_inverse_oetf(s):
    s = np.clip(np.asarray(s, dtype=np.float64), 0, 1)
    return np.where(s <= 0.5, s * s / 3, (np.exp((s - _HLG_C) / _HLG_A) + _HLG_B) / 12)


def hlg_system_gamma(peak_nits):
    """BT.2100 nominal system gamma for a display of the given peak luminance."""
    return 1.2 + 0.42 * math.log10(peak_nits / 1000.0)


_Y2020 = np.array([0.2627, 0.6780, 0.0593])


def hlg_ootf(scene, peak_nits=1000.0):
    """BT.2100 HLG OOTF (black level 0): normalised scene-linear Rec. 2020 RGB -> display light in cd/m^2."""
    scene = np.clip(np.asarray(scene, dtype=np.float64), 0, None)
    gamma = hlg_system_gamma(peak_nits)
    ys = scene @ _Y2020
    return peak_nits * (np.maximum(ys, 1e-12) ** (gamma - 1))[..., None] * scene


def hlg_inverse_ootf(display_nits, peak_nits=1000.0):
    """Display light (cd/m^2, Rec. 2020) -> normalised scene light, the inverse of hlg_ootf."""
    display = np.clip(np.asarray(display_nits, dtype=np.float64), 0, None)
    gamma = hlg_system_gamma(peak_nits)
    yd = display @ _Y2020
    ys = (yd / peak_nits) ** (1 / gamma)
    return np.where(yd[..., None] > 0, display / (peak_nits * np.maximum(ys, 1e-12) ** (gamma - 1))[..., None], 0.0)


def bt2390_eetf(nits, source_peak, target_peak, source_black=0.0, target_black=0.0):
    """ITU-R BT.2390 EETF: compress absolute luminance from a source (mastering) range into a target display's
    range in the PQ domain. Below the knee (1.5 x target max - 0.5, normalised) values pass unchanged; above it
    a Hermite spline lands the source peak on the target peak; the target black lift is blended in at the bottom."""
    pq_b, pq_w = pq_inverse_eotf(source_black), pq_inverse_eotf(source_peak)
    span = pq_w - pq_b
    e1 = np.clip((pq_inverse_eotf(nits) - pq_b) / span, 0, 1)
    max_lum = (pq_inverse_eotf(target_peak) - pq_b) / span
    min_lum = (pq_inverse_eotf(target_black) - pq_b) / span
    knee = 1.5 * max_lum - 0.5
    t = np.clip((e1 - knee) / max(1 - knee, 1e-9), 0, 1)
    spline = ((2 * t ** 3 - 3 * t ** 2 + 1) * knee + (t ** 3 - 2 * t ** 2 + t) * (1 - knee)
              + (-2 * t ** 3 + 3 * t ** 2) * max_lum)
    e2 = np.where(e1 < knee, e1, spline) if max_lum < 1 else e1
    e3 = e2 + min_lum * (1 - e2) ** 4
    return pq_eotf(e3 * span + pq_b)


_ICTCP_LMS = np.array([[1688, 2146, 262], [683, 2951, 462], [99, 309, 3688]]) / 4096
_ICTCP = np.array([[2048, 2048, 0], [6610, -13613, 7003], [17933, -17390, -543]]) / 4096


def ictcp_from_rec2020_nits(rgb_nits):
    """Linear Rec. 2020 display light in cd/m^2 -> ICtCp (BT.2100, PQ form)."""
    lms = apply_matrix(_ICTCP_LMS, np.clip(np.asarray(rgb_nits, dtype=np.float64), 0, None))
    return apply_matrix(_ICTCP, pq_inverse_eotf(lms))


def delta_e_itp(ictcp1, ictcp2):
    """ITU-R BT.2124 colour difference for HDR and wide gamut: 720 x the distance in I, T = Ct / 2, P = Cp.
    About 1 is a just-noticeable difference under the recommendation's viewing conditions."""
    d = np.asarray(ictcp1, dtype=np.float64) - np.asarray(ictcp2, dtype=np.float64)
    return 720 * np.sqrt(d[..., 0] ** 2 + (0.5 * d[..., 1]) ** 2 + d[..., 2] ** 2)


TRANSFERS = {
    "srgb": (srgb_decode, srgb_encode),
    "rec2020": (rec2020_decode, rec2020_encode),
    "gamma2.2": (lambda v: gamma_decode(v, 2.2), lambda v: gamma_encode(v, 2.2)),
    "gamma2.4": (lambda v: gamma_decode(v, 2.4), lambda v: gamma_encode(v, 2.4)),
    "linear": (lambda v: np.asarray(v, dtype=np.float64), lambda v: np.asarray(v, dtype=np.float64)),
}


# ---------------------------------------------------------------- named spaces
RGB_SPACES = {
    "srgb": ("srgb", "srgb"), "srgb-linear": ("srgb", "linear"),
    "display-p3": ("display-p3", "srgb"), "display-p3-linear": ("display-p3", "linear"),
    "rec2020": ("rec2020", "rec2020"), "rec2020-linear": ("rec2020", "linear"),
    "rec709-gamma2.4": ("srgb", "gamma2.4"), "srgb-gamma2.2": ("srgb", "gamma2.2"),
    "acescg": ("acescg", "linear"), "aces2065-1": ("aces2065-1", "linear"),
}
OTHER_SPACES = ("xyz-d65", "xyz-d50", "lab-d50", "lab-d65", "lch-d50", "lch-d65", "oklab", "oklch")
SPACE_ALIASES = {"lab": "lab-d50", "lch": "lch-d50", "xyz": "xyz-d65", "linear-srgb": "srgb-linear",
                 "p3": "display-p3", "rec2100-linear": "rec2020-linear"}
D65 = white_xyz("D65")
D50 = white_xyz("D50")
_D65_TO_D50 = adaptation_matrix(D65, D50)
_D50_TO_D65 = np.linalg.inv(_D65_TO_D50)


def space_name(name):
    key = SPACE_ALIASES.get(str(name).lower(), str(name).lower())
    if key not in RGB_SPACES and key not in OTHER_SPACES:
        raise ValueError(f"unknown colour space {name!r}; known: {sorted(RGB_SPACES) + list(OTHER_SPACES)}")
    return key


def rgb_matrices(space):
    """(linear RGB -> XYZ D65, XYZ D65 -> linear RGB) for an RGB space, adapting non-D65 whites by Bradford."""
    primaries_key, _ = RGB_SPACES[space]
    r, g, b, white = PRIMARIES[primaries_key]
    m = rgb_to_xyz_matrix((r, g, b), WHITES_XY[white])
    if white != "D65":
        m = adaptation_matrix(white_xyz(white), D65) @ m
    return m, np.linalg.inv(m)


def decode(values, space):
    """Encoded RGB -> linear RGB in the same primaries."""
    return TRANSFERS[RGB_SPACES[space][1]][0](values)


def encode(values, space):
    return TRANSFERS[RGB_SPACES[space][1]][1](values)


def _lab_f(t):
    eps = 216 / 24389
    return np.where(t > eps, np.cbrt(t), (24389 / 27 * t + 16) / 116)


def _lab_finv(f):
    eps = 216 / 24389
    t = f ** 3
    return np.where(t > eps, t, (116 * f - 16) / (24389 / 27))


def xyz_to_lab(xyz, white):
    f = _lab_f(np.asarray(xyz, dtype=np.float64) / white)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def lab_to_xyz(lab, white):
    lab = np.asarray(lab, dtype=np.float64)
    fy = (lab[..., 0] + 16) / 116
    fx = fy + lab[..., 1] / 500
    fz = fy - lab[..., 2] / 200
    return np.stack([_lab_finv(fx), _lab_finv(fy), _lab_finv(fz)], axis=-1) * white


def to_polar(lab):
    """(L, a, b) -> (L, C, h degrees in [0, 360))."""
    lab = np.asarray(lab, dtype=np.float64)
    c = np.hypot(lab[..., 1], lab[..., 2])
    h = np.degrees(np.arctan2(lab[..., 2], lab[..., 1])) % 360.0
    return np.stack([lab[..., 0], c, h], axis=-1)


def from_polar(lch):
    lch = np.asarray(lch, dtype=np.float64)
    h = np.radians(lch[..., 2])
    return np.stack([lch[..., 0], lch[..., 1] * np.cos(h), lch[..., 1] * np.sin(h)], axis=-1)


_OK_M1 = np.array([[0.4122214708, 0.5363325363, 0.0514459929], [0.2119034982, 0.6806995451, 0.1073969566],
                   [0.0883024619, 0.2817188376, 0.6299787005]])
_OK_M2 = np.array([[0.2104542553, 0.7936177850, -0.0040720468], [1.9779984951, -2.4285922050, 0.4505937099],
                   [0.0259040371, 0.7827717662, -0.8086757660]])
_OK_M1_INV, _OK_M2_INV = np.linalg.inv(_OK_M1), np.linalg.inv(_OK_M2)


def linear_srgb_to_oklab(rgb):
    return apply_matrix(_OK_M2, np.cbrt(apply_matrix(_OK_M1, rgb)))


def oklab_to_linear_srgb(lab):
    return apply_matrix(_OK_M1_INV, apply_matrix(_OK_M2_INV, lab) ** 3)


_SRGB_TO_XYZ, _XYZ_TO_SRGB = rgb_matrices("srgb-linear")


def to_xyz65(values, space):
    """Values in a named space -> CIE XYZ relative to D65 with Y(white) = 1."""
    space = space_name(space)
    v = np.asarray(values, dtype=np.float64)
    if space in RGB_SPACES:
        return apply_matrix(rgb_matrices(space)[0], decode(v, space))
    if space == "xyz-d65":
        return v
    if space == "xyz-d50":
        return apply_matrix(_D50_TO_D65, v)
    if space in ("lab-d50", "lch-d50"):
        lab = from_polar(v) if space.startswith("lch") else v
        return apply_matrix(_D50_TO_D65, lab_to_xyz(lab, D50))
    if space in ("lab-d65", "lch-d65"):
        lab = from_polar(v) if space.startswith("lch") else v
        return lab_to_xyz(lab, D65)
    lab = from_polar(v) if space == "oklch" else v
    return apply_matrix(_SRGB_TO_XYZ, oklab_to_linear_srgb(lab))


def from_xyz65(xyz, space):
    space = space_name(space)
    xyz = np.asarray(xyz, dtype=np.float64)
    if space in RGB_SPACES:
        return encode(apply_matrix(rgb_matrices(space)[1], xyz), space)
    if space == "xyz-d65":
        return xyz
    if space == "xyz-d50":
        return apply_matrix(_D65_TO_D50, xyz)
    if space in ("lab-d50", "lch-d50"):
        lab = xyz_to_lab(apply_matrix(_D65_TO_D50, xyz), D50)
        return to_polar(lab) if space.startswith("lch") else lab
    if space in ("lab-d65", "lch-d65"):
        lab = xyz_to_lab(xyz, D65)
        return to_polar(lab) if space.startswith("lch") else lab
    lab = linear_srgb_to_oklab(apply_matrix(_XYZ_TO_SRGB, xyz))
    return to_polar(lab) if space == "oklch" else lab


def convert(values, source, destination):
    source, destination = space_name(source), space_name(destination)
    if source == destination:
        return np.asarray(values, dtype=np.float64)
    if source in ("srgb", "srgb-linear") and destination in ("oklab", "oklch"):
        lin = decode(values, source) if source == "srgb" else np.asarray(values, dtype=np.float64)
        lab = linear_srgb_to_oklab(lin)
        return to_polar(lab) if destination == "oklch" else lab
    if source in ("oklab", "oklch") and destination in ("srgb", "srgb-linear"):
        lab = from_polar(values) if source == "oklch" else np.asarray(values, dtype=np.float64)
        lin = oklab_to_linear_srgb(lab)
        return encode(lin, destination) if destination == "srgb" else lin
    return from_xyz65(to_xyz65(values, source), destination)


def in_gamut(values, space, tolerance=1e-6):
    """True where the colour fits the RGB space's [0, 1] cube in linear light (the transfer is monotonic)."""
    space = space_name(space)
    lin = decode(values, space) if space in RGB_SPACES else values
    lin = np.asarray(lin, dtype=np.float64)
    return np.all((lin >= -tolerance) & (lin <= 1 + tolerance), axis=-1)


def relative_luminance(srgb):
    """WCAG 2 relative luminance of encoded sRGB (0..1): sRGB decoding with the 0.04045 threshold."""
    lin = srgb_decode(np.clip(np.asarray(srgb, dtype=np.float64), 0, 1))
    return lin @ np.array([0.2126, 0.7152, 0.0722])


def wcag_ratio(fg_srgb, bg_srgb):
    a, b = relative_luminance(fg_srgb), relative_luminance(bg_srgb)
    return (np.maximum(a, b) + 0.05) / (np.minimum(a, b) + 0.05)


def composite_over(fg_srgb, alpha, bg_srgb):
    """Source-over in encoded sRGB, the way browsers and most UI compositors blend by default."""
    fg, bg = np.asarray(fg_srgb, dtype=np.float64), np.asarray(bg_srgb, dtype=np.float64)
    alpha = np.asarray(alpha, dtype=np.float64)[..., None] if np.ndim(alpha) else alpha
    return fg * alpha + bg * (1 - alpha)


def apca_lc(text_srgb, background_srgb):
    """APCA-W3 0.0.98G-4g lightness contrast Lc (signed: positive for dark text on a light ground)."""
    coef = np.array([0.2126729, 0.7151522, 0.0721750])
    def y(c):
        v = np.clip(np.asarray(c, dtype=np.float64), 0, 1) ** 2.4 @ coef
        return np.where(v > 0.022, v, v + np.maximum(0.022 - v, 0.0) ** 1.414)
    yt, yb = y(text_srgb), y(background_srgb)
    normal = (yb ** 0.56 - yt ** 0.57) * 1.14
    reverse = (yb ** 0.65 - yt ** 0.62) * 1.14
    sapc = np.where(yb > yt, normal, reverse)
    out = np.where(yb > yt, np.where(sapc < 0.1, 0.0, sapc - 0.027), np.where(sapc > -0.1, 0.0, sapc + 0.027))
    return np.where(np.abs(yb - yt) < 0.0005, 0.0, out * 100.0)


# ---------------------------------------------------------------- colour differences
def delta_e76(lab1, lab2):
    return np.linalg.norm(np.asarray(lab1, float) - np.asarray(lab2, float), axis=-1)


def delta_e94(lab1, lab2, kl=1.0, k1=0.045, k2=0.015):
    """CIE94 with graphic-arts weights by default; lab1 is the reference (its chroma sets the weights)."""
    l1, l2 = np.asarray(lab1, float), np.asarray(lab2, float)
    c1, c2 = np.hypot(l1[..., 1], l1[..., 2]), np.hypot(l2[..., 1], l2[..., 2])
    dl, dc = l1[..., 0] - l2[..., 0], c1 - c2
    da, db = l1[..., 1] - l2[..., 1], l1[..., 2] - l2[..., 2]
    dh2 = np.maximum(da * da + db * db - dc * dc, 0.0)
    return np.sqrt((dl / kl) ** 2 + (dc / (1 + k1 * c1)) ** 2 + dh2 / (1 + k2 * c1) ** 2)


def delta_e2000(lab1, lab2, kl=1.0, kc=1.0, kh=1.0):
    """CIEDE2000, following Sharma, Wu and Dalal (2005), including their hue-mean and hue-difference rules."""
    l1, l2 = np.asarray(lab1, float), np.asarray(lab2, float)
    L1, a1, b1 = l1[..., 0], l1[..., 1], l1[..., 2]
    L2, a2, b2 = l2[..., 0], l2[..., 1], l2[..., 2]
    cbar = (np.hypot(a1, b1) + np.hypot(a2, b2)) / 2
    g = 0.5 * (1 - np.sqrt(cbar ** 7 / (cbar ** 7 + 25.0 ** 7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p = np.where((a1p == 0) & (b1 == 0), 0.0, np.degrees(np.arctan2(b1, a1p)) % 360)
    h2p = np.where((a2p == 0) & (b2 == 0), 0.0, np.degrees(np.arctan2(b2, a2p)) % 360)
    zero = (c1p * c2p) == 0
    dh = h2p - h1p
    dh = np.where(zero, 0.0, np.where(dh > 180, dh - 360, np.where(dh < -180, dh + 360, dh)))
    dL, dC = L2 - L1, c2p - c1p
    dH = 2 * np.sqrt(c1p * c2p) * np.sin(np.radians(dh / 2))
    lbar, cbarp = (L1 + L2) / 2, (c1p + c2p) / 2
    hsum = h1p + h2p
    hbar = np.where(zero, hsum, np.where(np.abs(h1p - h2p) <= 180, hsum / 2,
                                         np.where(hsum < 360, (hsum + 360) / 2, (hsum - 360) / 2)))
    t = (1 - 0.17 * np.cos(np.radians(hbar - 30)) + 0.24 * np.cos(np.radians(2 * hbar))
         + 0.32 * np.cos(np.radians(3 * hbar + 6)) - 0.20 * np.cos(np.radians(4 * hbar - 63)))
    dtheta = 30 * np.exp(-(((hbar - 275) / 25) ** 2))
    rc = 2 * np.sqrt(cbarp ** 7 / (cbarp ** 7 + 25.0 ** 7))
    sl = 1 + 0.015 * (lbar - 50) ** 2 / np.sqrt(20 + (lbar - 50) ** 2)
    sc, sh = 1 + 0.045 * cbarp, 1 + 0.015 * cbarp * t
    rt = -np.sin(np.radians(2 * dtheta)) * rc
    tl, tc, th = dL / (kl * sl), dC / (kc * sc), dH / (kh * sh)
    return np.sqrt(np.maximum(tl ** 2 + tc ** 2 + th ** 2 + rt * tc * th, 0.0))


def delta_eok(ok1, ok2):
    """Euclidean distance in Oklab (L on its 0..1 scale); CSS Color 4 treats 0.02 as a just-noticeable step."""
    return np.linalg.norm(np.asarray(ok1, float) - np.asarray(ok2, float), axis=-1)


# ---------------------------------------------------------------- Helmholtz-Kohlrausch (Nayatani 1997)
def uv_prime(xyz):
    """CIE 1976 UCS chromaticity (u', v')."""
    xyz = np.asarray(xyz, float)
    d = xyz[..., 0] + 15 * xyz[..., 1] + 3 * xyz[..., 2]
    d = np.where(d == 0, 1e-12, d)
    return 4 * xyz[..., 0] / d, 9 * xyz[..., 1] / d


_uv_prime = uv_prime


def nayatani_hk_lightness(xyz, white=D65, adapting_luminance=63.66, method="VCC"):
    """L* corrected for chromatic brightness, for object colours. The two methods come from two matching
    experiments: VAC varies a grey until it matches the chromatic colour's brightness; VCC varies the
    chromatic colour until it matches a grey. VCC predicts the larger effect. adapting_luminance is L_A in
    cd/m^2. Returns (L*_HK, L*)."""
    xyz = np.asarray(xyz, float)
    u, v = _uv_prime(xyz)
    uc, vc = _uv_prime(np.asarray(white, float))
    theta = np.arctan2(v - vc, u - uc)
    q = (-0.01585 - 0.03017 * np.cos(theta) - 0.04556 * np.cos(2 * theta) - 0.02667 * np.cos(3 * theta)
         - 0.00295 * np.cos(4 * theta) + 0.14592 * np.sin(theta) + 0.05084 * np.sin(2 * theta)
         - 0.01900 * np.sin(3 * theta) - 0.00764 * np.sin(4 * theta))
    la = adapting_luminance ** 0.4495
    kbr = 0.2717 * (6.469 + 6.362 * la) / (6.469 + la)
    suv = 13 * np.hypot(u - uc, v - vc)
    lstar = 116 * _lab_f(xyz[..., 1] / white[1]) - 16
    weight = {"VAC": -0.1340, "VCC": -0.8660}[method.upper()]
    return lstar + (weight * q + 0.0872 * kbr) * suv * lstar, lstar


# ---------------------------------------------------------------- CAM16
SURROUNDS = {"average": (1.0, 0.69, 1.0), "dim": (0.9, 0.59, 0.9), "dark": (0.8, 0.525, 0.8)}


class ViewingConditions:
    """CAM16 viewing conditions (Li et al. 2017).

    white: XYZ of the adopted white scaled so Y_w = 100; adapting_luminance: L_A in cd/m^2 (often 20%
    of the white's luminance); background_y: relative luminance Y_b of the background (0..100);
    surround: 'average', 'dim', 'dark' or a number in 0..2 interpolated as Material colour does
    (0 dark, 1 dim, 2 average); discount: assume complete adaptation (D = 1)."""

    def __init__(self, white=(95.047, 100.0, 108.883), adapting_luminance=64 / math.pi * 0.2,
                 background_y=20.0, surround="average", discount=False):
        self.white = np.asarray(white, float)
        self.la, self.yb = float(adapting_luminance), float(background_y)
        if isinstance(surround, str):
            self.f, self.c, self.nc = SURROUNDS[surround]
        else:
            f = 0.8 + float(surround) / 10.0
            self.f = f
            self.c = (0.59 + (0.69 - 0.59) * (f - 0.9) * 10) if f >= 0.9 else (0.525 + (0.59 - 0.525) * (f - 0.8) * 10)
            self.nc = f
        self.surround, self.discount = surround, discount
        k = 1 / (5 * self.la + 1)
        self.fl = 0.2 * k ** 4 * 5 * self.la + 0.1 * (1 - k ** 4) ** 2 * (5 * self.la) ** (1 / 3)
        self.n = self.yb / self.white[1]
        self.z = 1.48 + math.sqrt(self.n)
        self.nbb = self.ncb = 0.725 * self.n ** -0.2
        d = 1.0 if discount else self.f * (1 - (1 / 3.6) * math.exp((-self.la - 42) / 92))
        self.d = min(max(d, 0.0), 1.0)
        rgb_w = CAT16 @ self.white
        self.d_rgb = self.d * self.white[1] / rgb_w + 1 - self.d
        rgb_aw = self._adapt(self.d_rgb * rgb_w)
        self.aw = (2 * rgb_aw[0] + rgb_aw[1] + 0.05 * rgb_aw[2]) * self.nbb

    def _adapt(self, rgb_c):
        x = (self.fl * np.abs(rgb_c) / 100) ** 0.42
        return np.sign(rgb_c) * 400 * x / (x + 27.13)

    def describe(self):
        return {"white": self.white.round(4).tolist(), "adapting_luminance": self.la, "background_y": self.yb,
                "surround": self.surround, "discount_illuminant": self.discount, "D": round(self.d, 6)}


def cam16_forward(xyz100, vc):
    """XYZ (Y_w = 100) -> dict of arrays J, C, h, M, s, Q. The 0.1 offsets of the CIECAM02 form cancel and are
    omitted throughout, with the 0.305 restored in the chroma denominator."""
    rgb_a = vc._adapt(vc.d_rgb * apply_matrix(CAT16, xyz100))
    r, g, b = rgb_a[..., 0], rgb_a[..., 1], rgb_a[..., 2]
    a = (11 * r - 12 * g + b) / 11
    bb = (r + g - 2 * b) / 9
    u = (20 * r + 20 * g + 21 * b) / 20
    p2 = (40 * r + 20 * g + b) / 20
    h = np.degrees(np.arctan2(bb, a)) % 360
    big_a = p2 * vc.nbb
    j = 100 * np.maximum(big_a / vc.aw, 0) ** (vc.c * vc.z)
    q = 4 / vc.c * np.sqrt(j / 100) * (vc.aw + 4) * vc.fl ** 0.25
    e_hue = 0.25 * (np.cos(np.radians(h) + 2) + 3.8)
    t = 50000 / 13 * e_hue * vc.nc * vc.ncb * np.hypot(a, bb) / (u + 0.305)
    alpha = t ** 0.9 * (1.64 - 0.29 ** vc.n) ** 0.73
    c = alpha * np.sqrt(j / 100)
    m = c * vc.fl ** 0.25
    s = 50 * np.sqrt(alpha * vc.c / (vc.aw + 4))
    return {"J": j, "C": c, "h": h, "M": m, "s": s, "Q": q}


def cam16_inverse(j, c, h, vc):
    """(J, C, h) under vc -> XYZ with Y_w = 100."""
    j, c, h = (np.asarray(x, float) for x in (j, c, h))
    alpha = np.where((c == 0) | (j == 0), 0.0, c / np.sqrt(np.maximum(j, 1e-12) / 100))
    t = (alpha / (1.64 - 0.29 ** vc.n) ** 0.73) ** (1 / 0.9)
    hr = np.radians(h)
    e_hue = 0.25 * (np.cos(hr + 2) + 3.8)
    ac = vc.aw * (np.maximum(j, 0) / 100) ** (1 / (vc.c * vc.z))
    p1 = e_hue * 50000 / 13 * vc.nc * vc.ncb
    p2 = ac / vc.nbb
    hs, hc = np.sin(hr), np.cos(hr)
    gamma = 23 * (p2 + 0.305) * t / (23 * p1 + 11 * t * hc + 108 * t * hs)
    a, b = gamma * hc, gamma * hs
    r_a = (460 * p2 + 451 * a + 288 * b) / 1403
    g_a = (460 * p2 - 891 * a - 261 * b) / 1403
    b_a = (460 * p2 - 220 * a - 6300 * b) / 1403
    rgb_a = np.stack([r_a, g_a, b_a], axis=-1)
    base = np.maximum(0, 27.13 * np.abs(rgb_a) / (400 - np.abs(rgb_a)))
    rgb_c = np.sign(rgb_a) * 100 / vc.fl * base ** (1 / 0.42)
    return apply_matrix(np.linalg.inv(CAT16), rgb_c / vc.d_rgb)


def hellwig2022_forward(xyz100, vc):
    """Hellwig and Fairchild (2022) revision of CAM16 (brightness Q = (2/c)(J/100)A_w, colourfulness
    M = 43 N_c e_t |ab| with a new eccentricity series, chroma C = 35 M / A_w), with the Hellwig, Stolitzka
    and Fairchild (2022) Helmholtz-Kohlrausch extension J_HK = J + f(h) C^0.587 and Q_HK from J_HK.
    Same viewing conditions as CAM16; returns a dict of arrays."""
    rgb_a = vc._adapt(vc.d_rgb * apply_matrix(CAT16, xyz100))
    rgb_aw = vc._adapt(vc.d_rgb * (CAT16 @ vc.white))
    r, g, b = rgb_a[..., 0], rgb_a[..., 1], rgb_a[..., 2]
    a = (11 * r - 12 * g + b) / 11
    bb = (r + g - 2 * b) / 9
    h = np.degrees(np.arctan2(bb, a)) % 360
    big_a = 2 * r + g + 0.05 * b
    a_w = 2 * rgb_aw[0] + rgb_aw[1] + 0.05 * rgb_aw[2]
    j = 100 * np.maximum(big_a / a_w, 0) ** (vc.c * vc.z)
    q = (2 / vc.c) * (j / 100) * a_w
    hr = np.radians(h)
    e_t = (1 - 0.0582 * np.cos(hr) - 0.0258 * np.cos(2 * hr) - 0.1347 * np.cos(3 * hr) + 0.0289 * np.cos(4 * hr)
           - 0.1475 * np.sin(hr) - 0.0308 * np.sin(2 * hr) + 0.0385 * np.sin(3 * hr) + 0.0096 * np.sin(4 * hr))
    m = 43.0 * vc.nc * e_t * np.hypot(a, bb)
    c = 35 * m / a_w
    s = np.where(q > 0, 100 * m / np.where(q > 0, q, 1), 0.0)
    f_hk = -0.160 * np.cos(hr) + 0.132 * np.cos(2 * hr) - 0.405 * np.sin(hr) + 0.080 * np.sin(2 * hr) + 0.792
    j_hk = j + f_hk * np.power(np.maximum(c, 0), 0.587)
    return {"J": j, "C": c, "h": h, "M": m, "s": s, "Q": q, "J_HK": j_hk, "Q_HK": (2 / vc.c) * (j_hk / 100) * a_w}


def cam16_ucs(j, m, h):
    """CAM16-UCS (Li et al. 2017): J' = 1.7J/(1+0.007J), M' = ln(1+0.0228M)/0.0228."""
    jp = 1.7 * j / (1 + 0.007 * j)
    mp = np.log1p(0.0228 * m) / 0.0228
    hr = np.radians(h)
    return np.stack([jp, mp * np.cos(hr), mp * np.sin(hr)], axis=-1)


# ---------------------------------------------------------------- HCT
def lstar_from_y(y100):
    return 116 * _lab_f(np.asarray(y100, float) / 100) - 16


def y_from_lstar(lstar):
    return 100 * _lab_finv((np.asarray(lstar, float) + 16) / 116)


# Material colour's own constants, so tones and palettes match its HCT (material-color-utilities).
HCT_VC = ViewingConditions(white=(95.047, 100.0, 108.883),
                           adapting_luminance=200 / math.pi * float(y_from_lstar(50.0)) / 100,
                           background_y=float(y_from_lstar(50.0)), surround=2.0, discount=False)
_HCT_SRGB_TO_XYZ = np.array([[0.41233895, 0.35762064, 0.18051042], [0.2126, 0.7152, 0.0722],
                             [0.01932141, 0.11916382, 0.95034478]])
_HCT_XYZ_TO_SRGB = np.linalg.inv(_HCT_SRGB_TO_XYZ)


def srgb_to_hct(srgb):
    """Encoded sRGB (0..1) -> stacked (hue, chroma, tone)."""
    xyz = apply_matrix(_HCT_SRGB_TO_XYZ, srgb_decode(srgb) * 100)
    cam = cam16_forward(xyz, HCT_VC)
    return np.stack([cam["h"], cam["C"], lstar_from_y(xyz[..., 1])], axis=-1)


def hct_to_srgb(hue, chroma, tone):
    """Solve for the sRGB colour with this CAM16 hue and CIE L* tone and the requested chroma, or the largest
    chroma sRGB can show at that hue and tone. Returns (encoded sRGB 0..1, chroma_reduced, unreachable).

    Under HCT's viewing conditions adaptation is incomplete, so sRGB white itself has a chroma near 3 and
    the HCT axis is not the display's neutral. Near black and white some hues therefore have no in-gamut
    colour at any chroma; those come back clipped from the chroma-0 solution and flagged unreachable."""
    hue, chroma, tone = np.broadcast_arrays(*(np.asarray(v, float) for v in (hue, chroma, tone)))
    target_y = y_from_lstar(np.clip(tone, 0, 100))

    def linear_for(c):
        lo, hi = np.zeros_like(c), np.full_like(c, 150.0)
        for _ in range(48):
            mid = (lo + hi) / 2
            below = cam16_inverse(mid, c, hue, HCT_VC)[..., 1] < target_y
            lo, hi = np.where(below, mid, lo), np.where(below, hi, mid)
        xyz = cam16_inverse((lo + hi) / 2, c, hue, HCT_VC)
        return apply_matrix(_HCT_XYZ_TO_SRGB, xyz) / 100

    def inside(rgb):
        return np.all((rgb >= -1e-7) & (rgb <= 1 + 1e-7), axis=-1)

    rgb = linear_for(chroma)
    fits = inside(rgb)
    unreachable = np.zeros_like(fits)
    if not np.all(fits):
        # Coarse scan for the largest in-gamut chroma below the request (the in-gamut chroma range need not
        # start at 0), then bisect between that sample and the next one up.
        steps = 64
        grid = chroma[..., None] * np.linspace(0, 1, steps + 1)
        ok = np.stack([inside(linear_for(grid[..., k])) for k in range(steps + 1)], axis=-1)
        any_ok = ok.any(axis=-1)
        last = np.where(any_ok, steps - np.argmax(ok[..., ::-1], axis=-1), 0)
        lo = np.take_along_axis(grid, last[..., None], -1)[..., 0]
        hi = np.take_along_axis(grid, np.minimum(last + 1, steps)[..., None], -1)[..., 0]
        for _ in range(30):
            mid = (lo + hi) / 2
            good = inside(linear_for(mid))
            lo, hi = np.where(good, mid, lo), np.where(good, hi, mid)
        rgb = np.where(fits[..., None], rgb, linear_for(np.where(any_ok, lo, 0.0)))
        unreachable = ~fits & ~any_ok
    rgb = np.where((tone <= 1e-4)[..., None], 0.0, np.where((tone >= 100 - 1e-4)[..., None], 1.0, rgb))
    return srgb_encode(np.clip(rgb, 0, 1)), ~fits, unreachable


# ---------------------------------------------------------------- gamut mapping (in OkLCh)
def _oklch_to_space(lch, space):
    return convert(lch, "oklch", space)


def _clip_in(lch, space):
    """Clip a colour to the destination's cube in its own encoding, returned as OkLCh."""
    rgb = np.clip(_oklch_to_space(lch, space), 0, 1)
    return convert(rgb, space, "oklch")


def gamut_map(lch, space, method="css4", jnd=0.02, epsilon=1e-4, alpha=0.05):
    """Bring one OkLCh colour into an RGB space's gamut. Returns (OkLCh, note).

    clip           clamp each encoded channel; hue and lightness may shift.
    chroma-strict  hold L and h, bisect chroma to the largest value strictly inside the gamut.
    css4           CSS Color 4: reduce chroma, but accept the clipped colour once it is within `jnd`
                   (deltaEOK) of the reduced one, which keeps more chroma near the gamut edge.
    adaptive-l     Ottosson's adaptive-L0 projection (the 0.5 variant): move toward a lightness anchor
                   L0 that depends on L and C, trading some lightness for chroma; solved here by bisection
                   along the projection line, so it works for any RGB destination, not only sRGB.
    """
    lch = np.asarray(lch, float).copy()
    if lch[0] >= 1.0:
        return np.array([1.0, 0.0, 0.0]), "lightness at or above white: white"
    if lch[0] <= 0.0:
        return np.array([0.0, 0.0, 0.0]), "lightness at or below black: black"
    if bool(in_gamut(_oklch_to_space(lch, space), space)):
        return lch, "already in gamut"
    if method == "clip":
        return _clip_in(lch, space), "clipped per channel"
    if method == "chroma-strict":
        lo, hi = 0.0, lch[1]
        while hi - lo > epsilon / 10:
            mid = (lo + hi) / 2
            inside = bool(in_gamut(_oklch_to_space([lch[0], mid, lch[2]], space), space))
            lo, hi = (mid, hi) if inside else (lo, mid)
        return np.array([lch[0], lo, lch[2]]), "chroma reduced at fixed lightness and hue"
    if method == "css4":
        def deok(a, b):
            return float(delta_eok(from_polar(a), from_polar(b)))
        clipped = _clip_in(lch, space)
        if deok(clipped, lch) < jnd:
            return clipped, "clipped colour within JND of the original"
        lo, hi, lo_inside = 0.0, lch[1], True
        current = lch.copy()
        while hi - lo > epsilon:
            current[1] = (lo + hi) / 2
            if lo_inside and bool(in_gamut(_oklch_to_space(current, space), space)):
                lo = current[1]
                continue
            clipped = _clip_in(current, space)
            e = deok(clipped, current)
            if e < jnd:
                if jnd - e < epsilon:
                    return clipped, "CSS Color 4 chroma reduction"
                lo_inside, lo = False, current[1]
            else:
                hi = current[1]
        return clipped, "CSS Color 4 chroma reduction"
    if method == "adaptive-l":
        light, chroma = lch[0], lch[1]
        ld = light - 0.5
        e1 = 0.5 + abs(ld) + alpha * chroma
        l0 = 0.5 * (1 + math.copysign(1, ld) * (e1 - math.sqrt(max(e1 * e1 - 2 * abs(ld), 0.0))))
        lo, hi = 0.0, 1.0
        for _ in range(60):
            mid = (lo + hi) / 2
            point = [l0 * (1 - mid) + mid * light, mid * chroma, lch[2]]
            lo, hi = (mid, hi) if bool(in_gamut(_oklch_to_space(point, space), space)) else (lo, mid)
        return np.array([l0 * (1 - lo) + lo * light, lo * chroma, lch[2]]), f"projected toward L0={l0:.4f}"
    raise ValueError("method must be clip, chroma-strict, css4 or adaptive-l")


# ---------------------------------------------------------------- colour-vision-deficiency simulation
# Smith-Pokorny (1975) cone fundamentals from CIE 1931 XYZ, with the sRGB matrix used by Viénot and
# DaltonLens, so that RGB white stays white. Brettel's anchors are CIE 1931 2-degree XYZ at 475/575 nm
# (protan, deutan) and 485/660 nm (tritan).
_LMS_FROM_XYZ = np.array([[0.15514, 0.54312, -0.03286], [-0.15514, 0.45684, 0.03286], [0.0, 0.0, 0.01608]])
_CVD_XYZ_FROM_RGB = np.array([[0.412456, 0.3575761, 0.1804375], [0.212672, 0.7151522, 0.072175],
                              [0.019333, 0.119192, 0.9503041]])
LMS_FROM_RGB = _LMS_FROM_XYZ @ _CVD_XYZ_FROM_RGB
RGB_FROM_LMS = np.linalg.inv(LMS_FROM_RGB)
_AXIS = {"protan": 0, "deutan": 1, "tritan": 2}
_ANCHORS = {"protan": ([0.1421, 0.1126, 1.0419], [0.8425, 0.9154, 0.0018]),
            "deutan": ([0.1421, 0.1126, 1.0419], [0.8425, 0.9154, 0.0018]),
            "tritan": ([0.05795, 0.1693, 0.6162], [0.1649, 0.0610, 0.0])}


def _projection(normal, axis):
    """Matrix that replaces the missing cone response so an LMS colour lands on the plane through black."""
    m = np.eye(3)
    others = [i for i in range(3) if i != axis]
    m[axis, axis] = 0.0
    for i in others:
        m[axis, i] = -normal[i] / normal[axis]
    return m


def cvd_vienot(linear_rgb, kind):
    """Viénot, Brettel and Mollon (1999): one plane through black, blue and yellow (protan, deutan).
    Its tritan plane (through red and cyan) is a rough approximation; prefer Brettel for tritan."""
    axis = _AXIS[kind]
    if kind == "tritan":
        n = np.cross(LMS_FROM_RGB @ [0.0, 1.0, 1.0], LMS_FROM_RGB @ [1.0, 0.0, 0.0])
    else:
        n = np.cross(LMS_FROM_RGB @ [1.0, 1.0, 0.0], LMS_FROM_RGB @ [0.0, 0.0, 1.0])
    m = RGB_FROM_LMS @ _projection(n, axis) @ LMS_FROM_RGB
    return apply_matrix(m, linear_rgb)


def cvd_brettel(linear_rgb, kind):
    """Brettel, Viénot and Mollon (1997): two half-planes through the neutral axis and two anchor
    wavelengths; each colour is projected onto the half-plane on its side of the separating plane."""
    axis = _AXIS[kind]
    neutral = LMS_FROM_RGB @ np.ones(3)
    w1, w2 = (_LMS_FROM_XYZ @ np.asarray(x) for x in _ANCHORS[kind])
    n1, n2 = np.cross(neutral, w1), np.cross(neutral, w2)
    confusion = np.zeros(3)
    confusion[axis] = 1.0
    separator = np.cross(neutral, confusion)
    if np.dot(separator, w1) < 0:
        n1, n2 = n2, n1
    lms = apply_matrix(LMS_FROM_RGB, linear_rgb)
    on1 = apply_matrix(_projection(n1, axis), lms)
    on2 = apply_matrix(_projection(n2, axis), lms)
    side = (lms @ separator) < 0
    return apply_matrix(RGB_FROM_LMS, np.where(side[..., None], on2, on1))


def machado_matrix(kind, severity):
    """Machado, Oliveira and Fernandes (2009) matrix for anomalous trichromacy, linearly interpolated
    between the published 0.1 steps; severity 1.0 is the dichromatic endpoint of the model."""
    table = _MACHADO_TABLE[{"protan": "Protanomaly", "deutan": "Deuteranomaly", "tritan": "Tritanomaly"}[kind]]
    severity = min(max(float(severity), 0.0), 1.0)
    lower = math.floor(severity * 10 + 1e-9) / 10
    upper = min(lower + 0.1, 1.0)
    a, b = np.array(table[f"{lower:.1f}"]), np.array(table[f"{upper:.1f}"])
    weight = 0.0 if upper == lower else (severity - lower) / (upper - lower)
    return a + (b - a) * weight


def cvd_machado(linear_rgb, kind, severity=1.0):
    return apply_matrix(machado_matrix(kind, severity), linear_rgb)


def simulate_cvd(srgb, kind, model="brettel", severity=1.0):
    """Encoded sRGB in, encoded sRGB out (simulated linear values clipped to the display cube)."""
    lin = srgb_decode(np.clip(np.asarray(srgb, float), 0, 1))
    if model == "brettel":
        out = cvd_brettel(lin, kind)
    elif model == "vienot":
        out = cvd_vienot(lin, kind)
    elif model == "machado":
        out = cvd_machado(lin, kind, severity)
    else:
        raise ValueError("model must be brettel, vienot or machado")
    return srgb_encode(np.clip(out, 0, 1))


# Machado et al. (2009) matrices (linear RGB), severities 0.0-1.0 in 0.1 steps, as tabulated in the paper's
# supplementary material and distributed by colour-science (CVD_MATRICES_MACHADO2010).
_MACHADO_TABLE = {
    "Protanomaly": {
        "0.0": [[1.000000, 0.000000, -0.000000], [0.000000, 1.000000, 0.000000], [-0.000000, -0.000000, 1.000000]],
        "0.1": [[0.856167, 0.182038, -0.038205], [0.029342, 0.955115, 0.015544], [-0.002880, -0.001563, 1.004443]],
        "0.2": [[0.734766, 0.334872, -0.069637], [0.051840, 0.919198, 0.028963], [-0.004928, -0.004209, 1.009137]],
        "0.3": [[0.630323, 0.465641, -0.095964], [0.069181, 0.890046, 0.040773], [-0.006308, -0.007724, 1.014032]],
        "0.4": [[0.539009, 0.579343, -0.118352], [0.082546, 0.866121, 0.051332], [-0.007136, -0.011959, 1.019095]],
        "0.5": [[0.458064, 0.679578, -0.137642], [0.092785, 0.846313, 0.060902], [-0.007494, -0.016807, 1.024301]],
        "0.6": [[0.385450, 0.769005, -0.154455], [0.100526, 0.829802, 0.069673], [-0.007442, -0.022190, 1.029632]],
        "0.7": [[0.319627, 0.849633, -0.169261], [0.106241, 0.815969, 0.077790], [-0.007025, -0.028051, 1.035076]],
        "0.8": [[0.259411, 0.923008, -0.182420], [0.110296, 0.804340, 0.085364], [-0.006276, -0.034346, 1.040622]],
        "0.9": [[0.203876, 0.990338, -0.194214], [0.112975, 0.794542, 0.092483], [-0.005222, -0.041043, 1.046265]],
        "1.0": [[0.152286, 1.052583, -0.204868], [0.114503, 0.786281, 0.099216], [-0.003882, -0.048116, 1.051998]],
    },
    "Deuteranomaly": {
        "0.0": [[1.000000, 0.000000, -0.000000], [0.000000, 1.000000, 0.000000], [-0.000000, -0.000000, 1.000000]],
        "0.1": [[0.866435, 0.177704, -0.044139], [0.049567, 0.939063, 0.011370], [-0.003453, 0.007233, 0.996220]],
        "0.2": [[0.760729, 0.319078, -0.079807], [0.090568, 0.889315, 0.020117], [-0.006027, 0.013325, 0.992702]],
        "0.3": [[0.675425, 0.433850, -0.109275], [0.125303, 0.847755, 0.026942], [-0.007950, 0.018572, 0.989378]],
        "0.4": [[0.605511, 0.528560, -0.134071], [0.155318, 0.812366, 0.032316], [-0.009376, 0.023176, 0.986200]],
        "0.5": [[0.547494, 0.607765, -0.155259], [0.181692, 0.781742, 0.036566], [-0.010410, 0.027275, 0.983136]],
        "0.6": [[0.498864, 0.674741, -0.173604], [0.205199, 0.754872, 0.039929], [-0.011131, 0.030969, 0.980162]],
        "0.7": [[0.457771, 0.731899, -0.189670], [0.226409, 0.731012, 0.042579], [-0.011595, 0.034333, 0.977261]],
        "0.8": [[0.422823, 0.781057, -0.203881], [0.245752, 0.709602, 0.044646], [-0.011843, 0.037423, 0.974421]],
        "0.9": [[0.392952, 0.823610, -0.216562], [0.263559, 0.690210, 0.046232], [-0.011910, 0.040281, 0.971630]],
        "1.0": [[0.367322, 0.860646, -0.227968], [0.280085, 0.672501, 0.047413], [-0.011820, 0.042940, 0.968881]],
    },
    "Tritanomaly": {
        "0.0": [[1.000000, 0.000000, -0.000000], [0.000000, 1.000000, 0.000000], [-0.000000, -0.000000, 1.000000]],
        "0.1": [[0.926670, 0.092514, -0.019184], [0.021191, 0.964503, 0.014306], [0.008437, 0.054813, 0.936750]],
        "0.2": [[0.895720, 0.133330, -0.029050], [0.029997, 0.945400, 0.024603], [0.013027, 0.104707, 0.882266]],
        "0.3": [[0.905871, 0.127791, -0.033662], [0.026856, 0.941251, 0.031893], [0.013410, 0.148296, 0.838294]],
        "0.4": [[0.948035, 0.089490, -0.037526], [0.014364, 0.946792, 0.038844], [0.010853, 0.193991, 0.795156]],
        "0.5": [[1.017277, 0.027029, -0.044306], [-0.006113, 0.958479, 0.047634], [0.006379, 0.248708, 0.744913]],
        "0.6": [[1.104996, -0.046633, -0.058363], [-0.032137, 0.971635, 0.060503], [0.001336, 0.317922, 0.680742]],
        "0.7": [[1.193214, -0.109812, -0.083402], [-0.058496, 0.979410, 0.079086], [-0.002346, 0.403492, 0.598854]],
        "0.8": [[1.257728, -0.139648, -0.118081], [-0.078003, 0.975409, 0.102594], [-0.003316, 0.501214, 0.502102]],
        "0.9": [[1.278864, -0.125333, -0.153531], [-0.084748, 0.957674, 0.127074], [-0.000989, 0.601151, 0.399838]],
        "1.0": [[1.255528, -0.076749, -0.178779], [-0.078411, 0.930809, 0.147602], [0.004733, 0.691367, 0.303900]],
    },
}


# ---------------------------------------------------------------- timing
def cubic_bezier(x1, y1, x2, y2):
    """CSS cubic-bezier timing function: returns f(progress) -> eased progress, inverting x(u) = progress
    by Newton steps with a bisection fallback, as browsers do (not evaluating the curve at u = progress)."""
    if not (0 <= x1 <= 1 and 0 <= x2 <= 1):
        raise ValueError("cubic-bezier x values must lie in [0, 1]")

    def bez(u, p1, p2):
        return 3 * (1 - u) ** 2 * u * p1 + 3 * (1 - u) * u * u * p2 + u ** 3

    def slope(u, p1, p2):
        return 3 * (1 - u) ** 2 * p1 + 6 * (1 - u) * u * (p2 - p1) + 3 * u * u * (1 - p2)

    def f(x):
        x = min(max(float(x), 0.0), 1.0)
        u = x
        for _ in range(8):
            err = bez(u, x1, x2) - x
            d = slope(u, x1, x2)
            if abs(err) < 1e-9 or abs(d) < 1e-9:
                break
            u = min(max(u - err / d, 0.0), 1.0)
        if abs(bez(u, x1, x2) - x) > 1e-7:
            lo, hi = 0.0, 1.0
            for _ in range(60):
                u = (lo + hi) / 2
                lo, hi = (u, hi) if bez(u, x1, x2) < x else (lo, u)
        return bez(u, y1, y2)
    return f


EASINGS = {"linear": (0.0, 0.0, 1.0, 1.0), "ease": (0.25, 0.1, 0.25, 1.0), "ease-in": (0.42, 0.0, 1.0, 1.0),
           "ease-out": (0.0, 0.0, 0.58, 1.0), "ease-in-out": (0.42, 0.0, 0.58, 1.0)}


def easing(spec):
    """'linear', a CSS keyword, or [x1, y1, x2, y2] -> callable."""
    if spec in (None, "linear"):
        return lambda x: min(max(float(x), 0.0), 1.0)
    if isinstance(spec, str):
        if spec not in EASINGS:
            raise ValueError(f"easing must be one of {sorted(EASINGS)} or [x1, y1, x2, y2]")
        return cubic_bezier(*EASINGS[spec])
    if isinstance(spec, (list, tuple)) and len(spec) == 4:
        return cubic_bezier(*(float(v) for v in spec))
    raise ValueError("easing must be a keyword or [x1, y1, x2, y2]")


def colour_from_spec(value, default_space="srgb"):
    """'#hex' (sRGB), {'space': name, 'values': [..], 'alpha': a} or [r, g, b] in default_space
    -> (values in that space, space, alpha)."""
    if isinstance(value, str):
        text = value.strip().lstrip("#")
        if len(text) == 3:
            text = "".join(c * 2 for c in text)
        if len(text) not in (6, 8) or any(c not in "0123456789abcdefABCDEF" for c in text):
            raise ValueError(f"colour must be #rgb, #rrggbb, #rrggbbaa or an object, got {value!r}")
        rgb = np.array([int(text[i:i + 2], 16) / 255 for i in (0, 2, 4)])
        return rgb, "srgb", (int(text[6:8], 16) / 255 if len(text) == 8 else 1.0)
    if isinstance(value, dict):
        values = np.asarray(value["values"], dtype=float)
        if values.shape != (3,) or not np.all(np.isfinite(values)):
            raise ValueError("colour values must be three finite numbers")
        return values, space_name(value.get("space", default_space)), float(value.get("alpha", 1.0))
    values = np.asarray(value, dtype=float)
    if values.shape != (3,) or not np.all(np.isfinite(values)):
        raise ValueError("colour must be a hex string, an object or three numbers")
    return values, space_name(default_space), 1.0


# ---------------------------------------------------------------- correlated colour temperature
def planckian_xy(cct):
    """Chromaticity of a black body at cct kelvin, 1667-25000 K (Kim et al. 2002 cubic approximation)."""
    t = float(cct)
    if not 1667 <= t <= 25000:
        raise ValueError("Planckian approximation covers 1667-25000 K")
    if t <= 4000:
        x = -0.2661239e9 / t ** 3 - 0.2343589e6 / t ** 2 + 0.8776956e3 / t + 0.179910
    else:
        x = -3.0258469e9 / t ** 3 + 2.1070379e6 / t ** 2 + 0.2226347e3 / t + 0.240390
    if t <= 2222:
        y = -1.1063814 * x ** 3 - 1.34811020 * x ** 2 + 2.18555832 * x - 0.20219683
    elif t <= 4000:
        y = -0.9549476 * x ** 3 - 1.37418593 * x ** 2 + 2.09137015 * x - 0.16748867
    else:
        y = 3.0817580 * x ** 3 - 5.87338670 * x ** 2 + 3.75112997 * x - 0.37001483
    return x, y


def daylight_xy(cct):
    """Chromaticity of CIE daylight (D-series) at cct kelvin, 4000-25000 K."""
    t = float(cct)
    if not 4000 <= t <= 25000:
        raise ValueError("CIE daylight covers 4000-25000 K")
    if t <= 7000:
        x = 0.244063 + 0.09911e3 / t + 2.9678e6 / t ** 2 - 4.6070e9 / t ** 3
    else:
        x = 0.237040 + 0.24748e3 / t + 1.9018e6 / t ** 2 - 2.0064e9 / t ** 3
    return x, -3.0 * x * x + 2.870 * x - 0.275


def kelvin_to_linear_srgb(cct, locus="planckian"):
    """Linear sRGB of a light at cct kelvin with luminance Y = 1, as seen by a viewer adapted to D65
    (the sRGB white). A 6500 K black body is not exactly that white: D65 lies on the daylight locus,
    slightly off the Planckian one, so use locus='daylight' for daylight-balanced sources."""
    x, y = planckian_xy(cct) if locus == "planckian" else daylight_xy(cct)
    return from_xyz65(xy_to_xyz(x, y), "srgb-linear")

#!/usr/bin/env python3
"""Internal colour maths for the Making Motion Accessible scripts: contrast, colour difference and
colour-vision simulation. Import only; this module has no command line.

Contents
- WCAG 2.x relative luminance and contrast ratio on sRGB values decoded with the 0.04045 threshold.
- APCA-W3 0.0.98G-4g lightness contrast (signed Lc) and the published use-case guidance levels.
- CIE L*a*b* (D65), CIEDE2000 and OKLab distances.
- Colour-vision simulation: Brettel, Vienot and Mollon 1997 (protan, deutan, tritan), Vienot, Brettel and
  Mollon 1999 (protan, deutan), and Machado, Oliveira and Fernandes 2009 (severity 0 to 1). All run in
  linear sRGB and clip to the gamut.
"""
from __future__ import annotations

import math
import re

# ------------------------------------------------------------------ sRGB

D65 = (0.95047, 1.0, 1.08883)
XYZ_FROM_LINEAR = ((0.4124564, 0.3575761, 0.1804375), (0.2126729, 0.7151522, 0.0721750), (0.0193339, 0.1191920, 0.9503041))


def hex_to_rgb(text):
    match = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(text).strip())
    if not match:
        raise ValueError(f"colour must be #rrggbb, got {text!r}")
    v = match.group(1)
    return tuple(int(v[i:i + 2], 16) for i in (0, 2, 4))


def rgb_to_hex(rgb):
    return "#%02x%02x%02x" % tuple(int(round(min(255, max(0, c)))) for c in rgb)


def decode(c):
    """One 0-255 sRGB channel (scalar or numpy array) to linear light."""
    import numpy as np
    c = np.asarray(c, dtype=np.float64) / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def encode(v):
    """Linear light to 0-255 sRGB (not rounded), clipped to the gamut."""
    import numpy as np
    v = np.clip(np.asarray(v, dtype=np.float64), 0.0, 1.0)
    return 255.0 * np.where(v <= 0.0031308, 12.92 * v, 1.055 * v ** (1 / 2.4) - 0.055)


def composite(fg, bg, alpha):
    """Blend in encoded sRGB, as browsers and most compositors do."""
    return tuple(alpha * f + (1 - alpha) * b for f, b in zip(fg, bg))


def luminance(rgb):
    r, g, b = (float(decode(c)) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def wcag_ratio(fg, bg):
    a, b = luminance(fg), luminance(bg)
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


def wcag_ratio_from_luminance(a, b):
    return (max(a, b) + 0.05) / (min(a, b) + 0.05)


# ------------------------------------------------------------------ APCA

APCA_VERSION = "APCA-W3 0.0.98G-4g"
APCA_LEVELS = (("body text, preferred", 90.0), ("body text, minimum", 75.0), ("content text", 60.0),
               ("headline or large text", 45.0), ("spot-readable text", 30.0), ("non-text element", 15.0))
APCA_USE_MINIMUM = {"body": 75.0, "content": 60.0, "headline": 45.0, "spot": 30.0, "non-text": 15.0}


def _apca_y(rgb):
    r, g, b = (c / 255.0 for c in rgb)
    y = 0.2126729 * r ** 2.4 + 0.7151522 * g ** 2.4 + 0.0721750 * b ** 2.4
    return y if y > 0.022 else y + (0.022 - y) ** 1.414


def apca_lc(text, background):
    """Signed Lc: positive for dark text on a light background, negative for light text on dark."""
    yt, yb = _apca_y(text), _apca_y(background)
    if abs(yb - yt) < 0.0005:
        return 0.0
    if yb > yt:
        sapc = (yb ** 0.56 - yt ** 0.57) * 1.14
        return 0.0 if sapc < 0.1 else (sapc - 0.027) * 100
    sapc = (yb ** 0.65 - yt ** 0.62) * 1.14
    return 0.0 if sapc > -0.1 else (sapc + 0.027) * 100


# ------------------------------------------------------------------ colour difference

def lab(rgb):
    """CIE L*a*b* (D65) of an encoded sRGB triple or an (..., 3) array."""
    import numpy as np
    lin = decode(np.asarray(rgb, dtype=np.float64))
    xyz = lin @ np.array(XYZ_FROM_LINEAR).T / np.array(D65)
    f = np.where(xyz > (6 / 29) ** 3, np.cbrt(xyz), xyz / (3 * (6 / 29) ** 2) + 4 / 29)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], axis=-1)


def delta_e2000(lab1, lab2):
    """CIEDE2000 (Sharma, Wu and Dalal 2005) for arrays of L*a*b* values."""
    import numpy as np
    l1, a1, b1 = (lab1[..., i] for i in range(3))
    l2, a2, b2 = (lab2[..., i] for i in range(3))
    c1, c2 = np.hypot(a1, b1), np.hypot(a2, b2)
    cbar7 = ((c1 + c2) / 2) ** 7
    g = 0.5 * (1 - np.sqrt(cbar7 / (cbar7 + 25.0 ** 7)))
    a1p, a2p = (1 + g) * a1, (1 + g) * a2
    c1p, c2p = np.hypot(a1p, b1), np.hypot(a2p, b2)
    h1p = np.degrees(np.arctan2(b1, a1p)) % 360
    h2p = np.degrees(np.arctan2(b2, a2p)) % 360
    dl, dc = l2 - l1, c2p - c1p
    dh = h2p - h1p
    dh = np.where(dh > 180, dh - 360, np.where(dh < -180, dh + 360, dh))
    dh = np.where((c1p * c2p) == 0, 0.0, dh)
    dhp = 2 * np.sqrt(c1p * c2p) * np.sin(np.radians(dh) / 2)
    lbar, cbar = (l1 + l2) / 2, (c1p + c2p) / 2
    hsum = h1p + h2p
    hbar = np.where((c1p * c2p) == 0, hsum,
                    np.where(np.abs(h1p - h2p) <= 180, hsum / 2, np.where(hsum < 360, (hsum + 360) / 2, (hsum - 360) / 2)))
    t = (1 - 0.17 * np.cos(np.radians(hbar - 30)) + 0.24 * np.cos(np.radians(2 * hbar))
         + 0.32 * np.cos(np.radians(3 * hbar + 6)) - 0.20 * np.cos(np.radians(4 * hbar - 63)))
    sl = 1 + 0.015 * (lbar - 50) ** 2 / np.sqrt(20 + (lbar - 50) ** 2)
    sc, sh = 1 + 0.045 * cbar, 1 + 0.015 * cbar * t
    dtheta = 30 * np.exp(-(((hbar - 275) / 25) ** 2))
    rc = 2 * np.sqrt(cbar ** 7 / (cbar ** 7 + 25.0 ** 7))
    rt = -np.sin(np.radians(2 * dtheta)) * rc
    return np.sqrt((dl / sl) ** 2 + (dc / sc) ** 2 + (dhp / sh) ** 2 + rt * (dc / sc) * (dhp / sh))


def oklab(rgb):
    import numpy as np
    lin = decode(np.asarray(rgb, dtype=np.float64))
    r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]
    l = np.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m = np.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s = np.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    return np.stack([0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
                     1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
                     0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s], axis=-1)


# ------------------------------------------------------------------ colour-vision simulation

# Smith and Pokorny (1975) cone fundamentals as an XYZ -> LMS matrix, and the CIE 1931 colour matching
# values at the Brettel anchor wavelengths.
LMS_FROM_XYZ = ((0.15514, 0.54312, -0.03286), (-0.15514, 0.45684, 0.03286), (0.0, 0.0, 0.01608))
ANCHOR_XYZ = {475: (0.1421, 0.1126, 1.0419), 575: (0.8425, 0.9154, 0.0018), 485: (0.05795, 0.1693, 0.6162), 660: (0.1649, 0.0610, 0.0)}
CONFUSION_AXIS = {"protan": (1.0, 0.0, 0.0), "deutan": (0.0, 1.0, 0.0), "tritan": (0.0, 0.0, 1.0)}


def _lms_from_linear():
    import numpy as np
    return np.array(LMS_FROM_XYZ) @ np.array(XYZ_FROM_LINEAR)


def _projection(normal, kind):
    n = normal
    if kind == "protan":
        return [[0.0, -n[1] / n[0], -n[2] / n[0]], [0, 1, 0], [0, 0, 1]]
    if kind == "deutan":
        return [[1, 0, 0], [-n[0] / n[1], 0, -n[2] / n[1]], [0, 0, 1]]
    return [[1, 0, 0], [0, 1, 0], [-n[0] / n[2], -n[1] / n[2], 0]]


def vienot_matrix(kind):
    """3x3 matrix in linear sRGB for Vienot, Brettel and Mollon (1999): one plane through black, white and the cone-space anchors."""
    import numpy as np
    to_lms = _lms_from_linear()
    if kind in ("protan", "deutan"):
        blue, yellow = to_lms @ np.array([0.0, 0.0, 1.0]), to_lms @ np.array([1.0, 1.0, 0.0])
        normal = np.cross(yellow, blue)
    elif kind == "tritan":
        red, cyan = to_lms @ np.array([1.0, 0.0, 0.0]), to_lms @ np.array([0.0, 1.0, 1.0])
        normal = np.cross(cyan, red)
    else:
        raise ValueError(f"unknown deficiency {kind!r}")
    return np.linalg.inv(to_lms) @ np.array(_projection(normal, kind)) @ to_lms


def brettel_planes(kind):
    """Projection matrices for the two half-planes of Brettel, Vienot and Mollon (1997) and the separating normal, in LMS."""
    import numpy as np
    to_lms = _lms_from_linear()
    lms = lambda w: np.array(LMS_FROM_XYZ) @ np.array(ANCHOR_XYZ[w])  # noqa: E731
    neutral = to_lms @ np.ones(3)
    wing1, wing2 = (lms(475), lms(575)) if kind in ("protan", "deutan") else (lms(485), lms(660))
    n1, n2 = np.cross(neutral, wing1), np.cross(neutral, wing2)
    separation = np.cross(neutral, np.array(CONFUSION_AXIS[kind]))
    if np.dot(separation, wing1) < 0:
        n1, n2 = n2, n1
    return np.array(_projection(n1, kind)), np.array(_projection(n2, kind)), separation


def _interp_machado(kind, severity):
    import numpy as np
    table = MACHADO_2009[kind]
    keys = sorted(table)
    severity = min(1.0, max(0.0, float(severity)))
    upper = next(k for k in keys if k >= severity - 1e-12)
    index = keys.index(upper)
    if abs(upper - severity) < 1e-12 or index == 0:
        return np.array(table[upper])
    lower = keys[index - 1]
    w = (severity - lower) / (upper - lower)
    return (1 - w) * np.array(table[lower]) + w * np.array(table[upper])


MODELS = ("brettel1997", "vienot1999", "machado2009")


def simulate_linear(linear, kind, model="brettel1997", severity=1.0):
    """Apply a colour-vision model to linear sRGB values of shape (..., 3). Returns linear values (not clipped)."""
    import numpy as np
    if kind not in CONFUSION_AXIS:
        raise ValueError(f"deficiency must be protan, deutan or tritan, not {kind!r}")
    linear = np.asarray(linear, dtype=np.float64)
    if model == "machado2009":
        return linear @ _interp_machado(kind, severity).T
    if model == "vienot1999":
        if kind == "tritan":
            raise ValueError("the Vienot 1999 simplification supports protan and deutan only; use brettel1997 for tritan")
        full = linear @ vienot_matrix(kind).T
    elif model == "brettel1997":
        to_lms = _lms_from_linear()
        h1, h2, sep = brettel_planes(kind)
        lms = linear @ to_lms.T
        projected = np.where((lms @ sep < 0)[..., None], lms @ h2.T, lms @ h1.T)
        full = projected @ np.linalg.inv(to_lms).T
    else:
        raise ValueError(f"model must be one of {MODELS}")
    severity = min(1.0, max(0.0, float(severity)))
    return full if severity >= 0.99999 else severity * full + (1 - severity) * linear


def simulate_rgb(rgb, kind, model="brettel1997", severity=1.0):
    """Encoded sRGB (0-255, scalar triple or array) through a colour-vision model; returns encoded values, clipped."""
    import numpy as np
    return encode(simulate_linear(decode(np.asarray(rgb, dtype=np.float64)), kind, model, severity))


# Machado, Oliveira and Fernandes (2009) matrices in linear sRGB, severity 0 to 1 in steps of 0.1 (published table;
# tritan is the authors' shift approximation, not a model of tritanopia: prefer brettel1997 for tritan).
MACHADO_2009 = {
    "protan": {
        0.0: ((1.000000, 0.000000, -0.000000), (0.000000, 1.000000, 0.000000), (-0.000000, -0.000000, 1.000000)),
        0.1: ((0.856167, 0.182038, -0.038205), (0.029342, 0.955115, 0.015544), (-0.002880, -0.001563, 1.004443)),
        0.2: ((0.734766, 0.334872, -0.069637), (0.051840, 0.919198, 0.028963), (-0.004928, -0.004209, 1.009137)),
        0.3: ((0.630323, 0.465641, -0.095964), (0.069181, 0.890046, 0.040773), (-0.006308, -0.007724, 1.014032)),
        0.4: ((0.539009, 0.579343, -0.118352), (0.082546, 0.866121, 0.051332), (-0.007136, -0.011959, 1.019095)),
        0.5: ((0.458064, 0.679578, -0.137642), (0.092785, 0.846313, 0.060902), (-0.007494, -0.016807, 1.024301)),
        0.6: ((0.385450, 0.769005, -0.154455), (0.100526, 0.829802, 0.069673), (-0.007442, -0.022190, 1.029632)),
        0.7: ((0.319627, 0.849633, -0.169261), (0.106241, 0.815969, 0.077790), (-0.007025, -0.028051, 1.035076)),
        0.8: ((0.259411, 0.923008, -0.182420), (0.110296, 0.804340, 0.085364), (-0.006276, -0.034346, 1.040622)),
        0.9: ((0.203876, 0.990338, -0.194214), (0.112975, 0.794542, 0.092483), (-0.005222, -0.041043, 1.046265)),
        1.0: ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    },
    "deutan": {
        0.0: ((1.000000, 0.000000, -0.000000), (0.000000, 1.000000, 0.000000), (-0.000000, -0.000000, 1.000000)),
        0.1: ((0.866435, 0.177704, -0.044139), (0.049567, 0.939063, 0.011370), (-0.003453, 0.007233, 0.996220)),
        0.2: ((0.760729, 0.319078, -0.079807), (0.090568, 0.889315, 0.020117), (-0.006027, 0.013325, 0.992702)),
        0.3: ((0.675425, 0.433850, -0.109275), (0.125303, 0.847755, 0.026942), (-0.007950, 0.018572, 0.989378)),
        0.4: ((0.605511, 0.528560, -0.134071), (0.155318, 0.812366, 0.032316), (-0.009376, 0.023176, 0.986200)),
        0.5: ((0.547494, 0.607765, -0.155259), (0.181692, 0.781742, 0.036566), (-0.010410, 0.027275, 0.983136)),
        0.6: ((0.498864, 0.674741, -0.173604), (0.205199, 0.754872, 0.039929), (-0.011131, 0.030969, 0.980162)),
        0.7: ((0.457771, 0.731899, -0.189670), (0.226409, 0.731012, 0.042579), (-0.011595, 0.034333, 0.977261)),
        0.8: ((0.422823, 0.781057, -0.203881), (0.245752, 0.709602, 0.044646), (-0.011843, 0.037423, 0.974421)),
        0.9: ((0.392952, 0.823610, -0.216562), (0.263559, 0.690210, 0.046232), (-0.011910, 0.040281, 0.971630)),
        1.0: ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
    },
    "tritan": {
        0.0: ((1.000000, 0.000000, -0.000000), (0.000000, 1.000000, 0.000000), (-0.000000, -0.000000, 1.000000)),
        0.1: ((0.926670, 0.092514, -0.019184), (0.021191, 0.964503, 0.014306), (0.008437, 0.054813, 0.936750)),
        0.2: ((0.895720, 0.133330, -0.029050), (0.029997, 0.945400, 0.024603), (0.013027, 0.104707, 0.882266)),
        0.3: ((0.905871, 0.127791, -0.033662), (0.026856, 0.941251, 0.031893), (0.013410, 0.148296, 0.838294)),
        0.4: ((0.948035, 0.089490, -0.037526), (0.014364, 0.946792, 0.038844), (0.010853, 0.193991, 0.795156)),
        0.5: ((1.017277, 0.027029, -0.044306), (-0.006113, 0.958479, 0.047634), (0.006379, 0.248708, 0.744913)),
        0.6: ((1.104996, -0.046633, -0.058363), (-0.032137, 0.971635, 0.060503), (0.001336, 0.317922, 0.680742)),
        0.7: ((1.193214, -0.109812, -0.083402), (-0.058496, 0.979410, 0.079086), (-0.002346, 0.403492, 0.598854)),
        0.8: ((1.257728, -0.139648, -0.118081), (-0.078003, 0.975409, 0.102594), (-0.003316, 0.501214, 0.502102)),
        0.9: ((1.278864, -0.125333, -0.153531), (-0.084748, 0.957674, 0.127074), (-0.000989, 0.601151, 0.399838)),
        1.0: ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900)),
    },
}

#!/usr/bin/env python3
"""Skills for Motion README widget, "+6 F": observe the repository, then draw the review strip.

    python tools/widget/build_widget.py observe --ci-results ci-results --observed-at 2026-11-29T18:26:43Z
    python tools/widget/build_widget.py observe --python python3.10 --python python3.13
    python tools/widget/build_widget.py render --out out/

observe  counts the skills and the self-test entry points, reads the version from both manifests,
         and reads self-test results per platform, either from the JSON files that
         tools/run_self_tests.py wrote in CI (--ci-results, searched recursively) or by running
         the runner once per interpreter given (--python). It writes values.json and receipt.json.
         A platform with no result is left empty and drawn as a hollow dot, never as a pass.
render   draws the loop from values.json and writes widget.webp (the animation), widget-still.png
         (the reduced-motion still) and VALUES.md (the text equivalent, with the date).

The story: a strip of the mark's frames plays on the beat; the mark lands six frames late, six
identical stalled frames are cut out one at a time and kept, and the replay presses the mark onto
paper exactly on the beat. The observed values are printed along the strip like film edge print,
with their observation date; the motion never stands in for freshness.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
FONT_DIR_CANDIDATES = [HERE / "fonts"]

FPS = 25
BEAT = 12  # frames per beat at 125 BPM, 25 fps (the launch film's tempo)
W, H = 800, 260  # CSS px

# grandtao ramp (the launch film's palette)
VOID, BLACK, GRAPHITE, SCAN, ALLOY, MIST, PAPER, WHITE = (
    "#0A0A0A", "#1F1F1F", "#3E3E3D", "#777773", "#B7B7B0", "#D9D9D4", "#F4F4F1", "#FFFFFF")


def _mix(a: str, b: str, t: float) -> tuple[int, int, int]:
    ca = tuple(int(a[i:i + 2], 16) for i in (1, 3, 5))
    cb = tuple(int(b[i:i + 2], 16) for i in (1, 3, 5))
    return tuple(round(x + (y - x) * t) for x, y in zip(ca, cb))


ROUTES = {
    # the film's void field; the press is the only large light event
    "dark": dict(field=VOID, band="#1B1B1A", cell="#262625", cell_mark=SCAN, cell_mark_near=ALLOY, paper=PAPER,
                 ink=VOID, chrome=SCAN, rule="#2A2A29", sprocket=VOID, edge_val=MIST, edge_lab=ALLOY,
                 note=WHITE, note_done=GRAPHITE, beat=SCAN, beat_hot=WHITE, playhead=MIST, counter=MIST,
                 monitor_edge=GRAPHITE, shadow_col="#171716"),
}


@dataclass
class Values:
    """What the widget prints: only what an observation run wrote into values.json."""
    skills: str
    scripts: str
    platforms: dict          # {"LINUX": "331/331", "WIN": None, "MAC": None}; None = no result observed
    version: str
    observed: str            # "29 NOV 2026"

    @classmethod
    def load(cls, path: Path) -> "Values":
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(skills=str(d["skills"]), scripts=str(d["scripts"]), platforms=d["platforms"],
                   version=str(d["version"]), observed=d["observed_label"])


# ------------------------------------------------------------------ fonts
_FONTS: dict = {}


def _font_dir() -> Path:
    for p in FONT_DIR_CANDIDATES:
        if (p / "Saira[wdth,wght].ttf").exists():
            return p
    raise SystemExit("fonts not found: expected Saira and JetBrains Mono in tools/widget/fonts")


def font(kind: str, px: float, ss: float, **ax):
    key = (kind, round(px * ss), tuple(sorted(ax.items())))
    if key in _FONTS:
        return _FONTS[key]
    d = _font_dir()
    if kind == "saira":
        f = ImageFont.truetype(str(d / "Saira[wdth,wght].ttf"), round(px * ss), layout_engine=ImageFont.Layout.BASIC)
        f.set_variation_by_axes([ax.get("wght", 640), ax.get("wdth", 125)])
    elif kind == "mono":
        f = ImageFont.truetype(str(d / "JetBrainsMono[wght].ttf"), round(px * ss), layout_engine=ImageFont.Layout.BASIC)
        f.set_variation_by_axes([ax.get("wght", 600)])
    else:
        raise ValueError(kind)
    _FONTS[key] = f
    return f


# ------------------------------------------------------------------ the house curve
def bez(t: float, p1=(0.35, 0.0), p2=(0.65, 1.0)) -> tuple[float, float]:
    u = 1 - t
    return (3 * u * u * t * p1[0] + 3 * u * t * t * p2[0] + t ** 3,
            3 * u * u * t * p1[1] + 3 * u * t * t * p2[1] + t ** 3)


def ease(x: float) -> float:
    """cubic-bezier(0.35, 0, 0.65, 1) as a timing function: y for a given x."""
    x = min(1.0, max(0.0, x))
    lo, hi = 0.0, 1.0
    for _ in range(40):
        mid = (lo + hi) / 2
        if bez(mid)[0] < x:
            lo = mid
        else:
            hi = mid
    return bez((lo + hi) / 2)[1]


def clamp01(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


# ------------------------------------------------------------------ the shot on the strip
# Late cut: approach 0-3, six identical stalled frames 4-9, contact 10, held after.
BEAT_CELL = 4
STALL = 6
N_CELLS = 13
APPROACH = [0.0, 0.34, 0.68, 0.9]  # mark's descent per approach frame (0 = high, 1 = contact)


def shot_frame(src: int) -> float:
    """Descent of the mark in source frame src of the *late* cut (>= 1.0 means pressed)."""
    if src < 0:
        return 0.0
    if src < len(APPROACH):
        return APPROACH[src]
    if src < len(APPROACH) + STALL:
        return APPROACH[-1]  # the stall: identical frames
    return 1.0


def strip_sources(cuts: int) -> list[int]:
    """Source frame of each visible cell after `cuts` stalled frames have been removed."""
    srcs, s = [], 0
    removed = set(range(len(APPROACH) + STALL - cuts, len(APPROACH) + STALL))
    while len(srcs) < N_CELLS + 2:
        if s not in removed:
            srcs.append(s)
        s += 1
    return srcs


# ------------------------------------------------------------------ timeline (frame indices at 25 fps)
T_PLAY1 = 32                    # playhead on cell 0; the beat cell (4) on frame 36 = beat 3; the press on 42
T_NOTE = 60                     # note starts typing on a beat
NOTE = "The mark lands 6 frames late."
T_FIND = 84                     # the six stalled cells light up, one every 2 frames
T_CUT = 96                      # six cuts, one per half beat
CUT_LEN = 6
T_RESET_PH = T_CUT + STALL * CUT_LEN          # 132: playhead scrubs back
T_PLAY2 = 140                   # replay: playhead at cell 0 on 140, beat cell (4) on 144 = 12 beats
T_PRESS = T_PLAY2 + BEAT_CELL   # 144
T_GHOST = T_PRESS + STALL       # 150: the late version arrives, in silence
T_HOLD = 156
T_REWIND = 252
REWIND_LEN = 18
LOOP = T_REWIND + REWIND_LEN    # 270 frames, 10.8 s


@dataclass
class State:
    playhead: float | None      # cell index under the playhead (None = parked off the strip)
    cuts: float                 # 0..6, fractional during a cut
    found: float                # 0..6 stalled cells highlighted
    note_chars: int
    note_done: float            # 0..1 stitch strike-through after the fix
    pulse: float                # beat marker intensity 0..1
    pulse_hot: bool             # the beat and the press coincide
    ghost: float                # 0..1 the late version in the monitor
    counter: str
    phase: str
    late_press_shown: bool      # the monitor has been pressed this pass


def beat_pulse(f: int, quiet: bool = False) -> float:
    k = f % BEAT
    v = {0: 1.0, 1: 0.6, 2: 0.3, 3: 0.12}.get(k, 0.0)
    return v * (0.35 if quiet else 1.0)


def state(f: int) -> State:
    f = f % LOOP
    pulse = beat_pulse(f)
    if f < T_PLAY1:
        return State(None, 0, 0, 0, 0, pulse, False, 0, "", "COUNT-IN", False)
    if f < T_NOTE:
        ph = min(N_CELLS - 1, f - T_PLAY1)
        lands = (ph >= BEAT_CELL + STALL)
        return State(ph, 0, 0, 0, 0, pulse, False, 0, "+6 F" if lands else "", "PLAYBACK", lands)
    if f < T_CUT:
        n = min(len(NOTE), max(0, f - T_NOTE))
        found = clamp01((f - T_FIND) / (2 * STALL)) * STALL if f >= T_FIND else 0.0
        return State(BEAT_CELL + STALL, 0, found, n, 0, pulse, False, 0, "+6 F", "NOTE", True)
    if f < T_RESET_PH:
        c = (f - T_CUT) / CUT_LEN
        done = int(c)
        return State(BEAT_CELL + STALL - done, c, STALL - c, len(NOTE), 0, pulse, False, 0,
                     f"+{STALL - done} F", f"CUT {min(STALL, done + 1)} / {STALL}", True)
    if f < T_PLAY2:
        # scrub back to the head of the strip
        k = clamp01((f - T_RESET_PH) / (T_PLAY2 - T_RESET_PH))
        return State((BEAT_CELL) * (1 - ease(k)), STALL, 0, len(NOTE), 0, pulse, False, 0, "0 F", "REPLAY", False)
    if f < T_HOLD:
        ph = min(N_CELLS - 1, f - T_PLAY2)
        g = 0.0
        if f >= T_GHOST:
            g = 1.0 - clamp01((f - T_GHOST) / 5)
        done = clamp01((f - T_PRESS - 2) / 6)
        return State(ph if f < T_PRESS + 3 else None, STALL, 0, len(NOTE), done, pulse,
                     f == T_PRESS or f == T_PRESS + 1, g, "0 F" if f >= T_PRESS else "",
                     "ON THE BEAT" if f >= T_PRESS else "REPLAY", f >= T_PRESS)
    if f < T_REWIND:
        return State(None, STALL, 0, len(NOTE), 1.0, beat_pulse(f, quiet=True), False, 0, "0 F", "ON THE BEAT", True)
    # rewind: the review tool runs everything back to the count-in
    k = clamp01((f - T_REWIND) / (REWIND_LEN - 2))
    cuts = STALL * (1 - ease(k))
    n = round(len(NOTE) * (1 - clamp01(k * 1.6)))
    return State(None, cuts, 0, n, max(0.0, 1 - 3 * k), 0.0, False, 0, f"+{round(STALL - cuts)} F", "REWIND", k < 0.25)


# ------------------------------------------------------------------ drawing
class Pen:
    def __init__(self, im: Image.Image, ss: float):
        self.im, self.ss = im, ss
        self.d = ImageDraw.Draw(im)

    def P(self, x, y):
        return (x * self.ss, y * self.ss)

    def rect(self, x0, y0, x1, y1, fill=None, outline=None, width=1.0, radius=0.0):
        box = [self.P(x0, y0), self.P(x1, y1)]
        if radius:
            self.d.rounded_rectangle(box, radius=radius * self.ss, fill=fill, outline=outline,
                                     width=max(1, round(width * self.ss)) if outline else 0)
        else:
            self.d.rectangle(box, fill=fill, outline=outline, width=max(1, round(width * self.ss)) if outline else 0)

    def line(self, pts, fill, width=1.0):
        self.d.line([self.P(*p) for p in pts], fill=fill, width=max(1, round(width * self.ss)), joint="curve")

    def text(self, x, y, s, f, fill, anchor="ls", tracking=0.0):
        if not tracking:
            self.d.text(self.P(x, y), s, font=f, fill=fill, anchor=anchor)
            return self.width(s, f)
        total = self.width(s, f, tracking)
        if anchor[0] == "m":
            x -= total / 2
        elif anchor[0] == "r":
            x -= total
        for c in s:
            self.d.text(self.P(x, y), c, font=f, fill=fill, anchor="l" + anchor[1])
            x += f.getlength(c) / self.ss + tracking
        return total

    def width(self, s, f, tracking=0.0):
        return sum(f.getlength(c) / self.ss + tracking for c in s) - (tracking if s else 0) if tracking else f.getlength(s) / self.ss

    def hollow(self, x, y, r, col, w=1.1):
        self.d.ellipse([self.P(x - r, y - r), self.P(x + r, y + r)], outline=col, width=max(1, round(w * self.ss)))

    def dot(self, x, y, r, col):
        self.d.ellipse([self.P(x - r, y - r), self.P(x + r, y + r)], fill=col)


def mark_path(cx, cy, size, n=48):
    return [(cx - size / 2 + bez(i / n)[0] * size, cy + size / 2 - bez(i / n)[1] * size) for i in range(n + 1)]


def draw_mark(pen: Pen, cx, cy, size, col, weight):
    """The mark as one round-capped stroke. Segments plus a disc at every vertex, because a wide
    PIL polyline leaves notches at its joints."""
    pts = mark_path(cx, cy, size, n=max(24, int(size * 0.9)))
    w = max(1, round(weight * pen.ss))
    pen.d.line([pen.P(*p) for p in pts], fill=col, width=w)
    r = weight / 2
    for x, y in pts:
        pen.dot(x, y, r, col)


# geometry (CSS px)
MON = (16, 40, 176, 200)          # monitor box
BAND = (196, 96, 788, 196)        # strip band
CELL_W, CELL_GAP = 40, 4
PITCH = CELL_W + CELL_GAP
CELL_Y0, CELL_Y1 = 110, 166
CELL_X0 = 204
OFF_Y = 214                        # offcut row top
NOTE_Y = 58


def cell_x(i: float) -> float:
    return CELL_X0 + i * PITCH


HELD = "#525250"  # a held frame: the same print again, in shade. Its luminance sits within 0.1 of the
                  # band and the ink, so a strip of holds sliding left never counts as flashing.


def draw_cell_content(pen: Pen, R: dict, x0, y0, w, h, descent: float, scale=1.0, held: bool = False):
    """One frame of the shot: in the dark until the mark meets the paper.

    The camera looks down at the paper, so a mark high in the air is larger and dimmer, with its
    shadow further off; the six stalled frames are identical, hovering just above the paper."""
    if descent >= 1.0:
        # the key: the one frame where the mark meets the paper is the only bright cell on the strip
        pen.rect(x0, y0, x0 + w, y0 + h, fill=HELD if held else R["paper"])
        draw_mark(pen, x0 + w / 2, y0 + h / 2 + 1, 22 * scale, R["ink"], 3.4 * scale)
        return
    pen.rect(x0, y0, x0 + w, y0 + h, fill=R["cell"])
    k = descent
    up = (1 - k) ** 1.1
    size = 22 * scale * (1.0 + 0.85 * up)
    cx, cy = x0 + w / 2, y0 + h / 2 + 1
    off = (1.6 + 7 * up) * scale
    draw_mark(pen, cx + off * 0.6, cy + off, 22 * scale * (1.0 + 0.25 * up), R["shadow_col"], 3.0 * scale)
    col = _mix(R["cell"], R["cell_mark_near"] if k > 0.85 else R["cell_mark"], 0.5 + 0.5 * k)
    draw_mark(pen, cx, cy - 2 * up * scale, size, col, (2.6 + 1.8 * up) * scale)


def draw_monitor(pen: Pen, R: dict, descent: float, ghost: float, ss: float, contact: bool = False):
    x0, y0, x1, y1 = MON
    w = x1 - x0
    if descent >= 1.0:
        pen.rect(x0, y0, x1, y1, fill=R["paper"])
    else:
        pen.rect(x0, y0, x1, y1, fill=R["cell"])
    # corner brackets: the viewer of the film's review bars
    L = 9
    for (x, y, sx, sy) in [(x0, y0, 1, 1), (x1, y0, -1, 1), (x0, y1, 1, -1), (x1, y1, -1, -1)]:
        pen.line([(x - sx * 5, y - sy * 5), (x - sx * 5 + sx * L, y - sy * 5)], R["monitor_edge"], 1)
        pen.line([(x - sx * 5, y - sy * 5), (x - sx * 5, y - sy * 5 + sy * L)], R["monitor_edge"], 1)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2 + 2
    if descent >= 1.0:
        if ghost > 0:
            # the late version arrives six frames after the press, in silence: a pale impression
            # beside the print (drawn under the ink, so the press stays untouched)
            draw_mark(pen, cx + 6, cy - 6, 92, _mix(R["paper"], SCAN, 0.5 * ghost), 10.5)
        draw_mark(pen, cx, cy, 92, R["ink"], 13.2 if contact else 11.5)
    else:
        k = descent
        size = 92 * (1.32 - 0.32 * k)
        yy = cy - (1 - k) * 18
        # the mark in the air: soft, larger, lighter; it sharpens as it nears the paper
        layer = Image.new("RGBA", pen.im.size, (0, 0, 0, 0))
        lp = Pen(layer, ss)
        col = _mix(R["cell"], R["cell_mark_near"], 0.35 + 0.6 * k)
        draw_mark(lp, cx, yy, size, col + (255,), 11 + 5 * (1 - k))
        box = tuple(int(v * ss) for v in (x0, y0, x1, y1))
        crop = layer.crop(box).filter(ImageFilter.GaussianBlur((1 - k) * 3.2 * ss + 0.01))
        base = pen.im.crop(box).convert("RGBA")
        base.alpha_composite(crop)
        pen.im.paste(base.convert("RGB"), box[:2])


def draw_strip(pen: Pen, R: dict, st: State, ss: float):
    bx0, by0, bx1, by1 = BAND
    pen.rect(bx0, by0, bx1, by1, fill=R["band"])
    # sprockets: the woven-label stitch as perforation
    x = bx0 + 5
    while x < bx1 - 8:
        for y in (by0 + 5, CELL_Y1 + 7):
            pen.rect(x, y, x + 6, y + 3.5, fill=R["sprocket"], radius=1.2)
        x += 11
    # frame ticks on the top edge and the beat code
    cuts_done = int(st.cuts)
    frac = st.cuts - cuts_done
    srcs_before = strip_sources(cuts_done)
    # the cell being cut (always the stalled cell just before the press) and the slide of the rest
    cut_idx = BEAT_CELL + STALL - cuts_done - 1 if frac > 0 and cuts_done < STALL else None
    slide = ease(clamp01((frac - 0.3) / 0.6)) if cut_idx is not None else 0.0
    # clip cells to the band window
    for i, src in enumerate(srcs_before):
        if cut_idx is not None and i == cut_idx:
            continue
        xi = i - (slide if cut_idx is not None and i > cut_idx else 0.0)
        x0 = cell_x(xi)
        if x0 > bx1 - 4 or x0 + CELL_W < bx0:
            continue
        held = shot_frame(src) >= 1.0 and i > 0 and shot_frame(srcs_before[i - 1]) >= 1.0
        draw_cell_content(pen, R, x0, CELL_Y0, CELL_W, CELL_Y1 - CELL_Y0, shot_frame(src), held=held)
    # band edges cover cells that slid outside
    pen.rect(bx1, by0, W, by1, fill=R["field"])
    # the found frames: a bracket around the stalled cells
    if st.found > 0:
        lit = int(math.ceil(st.found - 1e-6))
        first = BEAT_CELL + STALL - cuts_done - lit
        xa = cell_x(first) - 2
        xb = cell_x(BEAT_CELL + STALL - cuts_done) - CELL_GAP + 2
        if cut_idx is not None:
            xb -= slide * PITCH
        pen.rect(xa, CELL_Y0 - 3, xb, CELL_Y1 + 3, outline=R["note"], width=1.4)
    # beat marker and its edge code
    bxm = cell_x(BEAT_CELL) + CELL_W / 2
    hot = st.pulse_hot
    col = R["beat_hot"] if hot else _mix(R["field"], MIST, 0.32 + 0.68 * st.pulse)
    tip = by0 - 5
    pen.d.polygon([pen.P(bxm - 4.5, tip - 7), pen.P(bxm + 4.5, tip - 7), pen.P(bxm, tip)], fill=col)
    pen.text(bxm - 8, tip - 1, "28.1", font("saira", 7.2, ss, wght=660), col, "rs", 0.7)
    gx = cell_x(BEAT_CELL) - CELL_GAP / 2
    if st.pulse > 0.05 or hot:
        # the beat line breathes within 0.1 of the band's luminance (never a flash); only the press
        # landing on the beat lights it White, once
        lc = R["beat_hot"] if hot else _mix(R["band"], "#5C5C59", st.pulse)
        pen.line([(gx, by0 + 1), (gx, CELL_Y1 + 12)], lc, 1.6 if hot else 1.1)
    if st.found > 0:
        lit = int(math.ceil(st.found - 1e-6))
        xa = cell_x(BEAT_CELL + STALL - cuts_done - lit) - 2
        xb = cell_x(BEAT_CELL + STALL - cuts_done) - CELL_GAP + 2 - (slide * PITCH if cut_idx is not None else 0)
        pen.text(max(xb + 5, bxm + 10), tip - 1, f"+{lit} F", font("mono", 8.4, ss, wght=700), R["note"], "ls")
    # playhead: the current frame; White when the press meets the beat
    if st.playhead is not None:
        px = cell_x(st.playhead)
        pen.rect(px - 2, CELL_Y0 - 3, px + CELL_W + 2, CELL_Y1 + 3, outline=R["beat_hot"] if hot else R["playhead"],
                 width=2.0 if hot else 1.2)


def draw_offcuts(pen: Pen, R: dict, st: State, ss: float):
    """The cut frames, kept. Each lies in its own slot below the strip, slightly askew."""
    n_full = int(st.cuts)
    frac = st.cuts - n_full
    slots = []
    for k in range(STALL):
        sx = 330 + k * 30
        slots.append((sx, OFF_Y + (k % 2) * 2, (-3, 2, -1, 3, -2, 1)[k]))

    def one(x, y, rot, w=26.0, h=36.0, scale=0.66):
        layer = Image.new("RGBA", (round((w + 8) * ss), round((h + 8) * ss)), (0, 0, 0, 0))
        lp = Pen(layer, ss)
        draw_cell_content(lp, R, 4, 4, w, h, APPROACH[-1], scale=scale)
        layer = layer.rotate(rot, resample=Image.Resampling.BICUBIC, expand=False)
        base = pen.im.convert("RGBA") if pen.im.mode != "RGBA" else pen.im
        base.alpha_composite(layer, (round((x - 4) * ss), round((y - 4) * ss)))
        pen.im.paste(base.convert("RGB"))

    for k in range(min(n_full, STALL)):
        one(*slots[k])
    if 0 < frac and n_full < STALL:
        # the cell in flight: it drops out of the strip, shrinking to an offcut, then slides along the
        # bench into its slot and stops dead (the rewind runs the same path backwards)
        src_x = cell_x(BEAT_CELL + STALL - n_full - 1)
        sx, sy, srot = slots[n_full]
        ky = ease(clamp01(frac / 0.55))
        kx = ease(clamp01((frac - 0.25) / 0.65))
        one(src_x + (sx - src_x) * kx, CELL_Y0 + (sy - CELL_Y0) * ky, srot * kx,
            w=CELL_W + (26 - CELL_W) * ky, h=(CELL_Y1 - CELL_Y0) + (36 - (CELL_Y1 - CELL_Y0)) * ky, scale=1 + (0.66 - 1) * ky)
    if n_full > 0:
        lab = font("saira", 7.0, ss, wght=660)
        pen.text(330 + STALL * 30 + 6, OFF_Y + 30, f"{min(STALL, n_full)} F OUT", lab, R["edge_lab"], "ls", 0.8)


def draw_edge_print(pen: Pen, R: dict, v: Values, ss: float):
    """Film edge print: the observed values, printed along the strip like latent edge numbers.
    If longer values (three platform results, a longer version) would overrun the band, the gaps
    tighten first and the type steps down a little; nothing is dropped."""
    y = BAND[3] - 9
    limit = BAND[2] - 10
    for gap, vsize, lsize in ((11, 8.0, 6.8), (8, 8.0, 6.8), (6, 7.4, 6.3), (5, 6.9, 5.9)):
        val = font("mono", vsize, ss, wght=650)
        lab = font("saira", lsize, ss, wght=660)
        runs = []  # (kind, text) kinds: v value, l label, o hollow dot, g gap
        for value, label in ((v.skills, "SKILLS"), (v.scripts, "SCRIPTS")):
            runs += [("v", value), ("s", 4), ("l", label), ("g", gap)]
        runs += [("l", "SELF-TESTS"), ("s", 5)]
        for name, res in v.platforms.items():
            runs += ([("v", res), ("s", 4)] if res else [("o", None)]) + [("l", name), ("s", 8)]
        runs += [("s", 3), ("v", v.version), ("g", gap), ("l", "OBSERVED"), ("s", 4), ("v", v.observed)]

        def measure(kind, t):
            return {"v": lambda: pen.width(t, val), "l": lambda: pen.width(t, lab, 0.8), "o": lambda: 9.0,
                    "s": lambda: float(t), "g": lambda: float(t)}[kind]()
        if CELL_X0 + sum(measure(k, t) for k, t in runs) <= limit:
            break
    x = CELL_X0
    for kind, t in runs:
        if kind == "v":
            pen.text(x, y, t, val, R["edge_val"])
        elif kind == "l":
            pen.text(x, y, t, lab, R["edge_lab"], tracking=0.8)
        elif kind == "o":
            pen.hollow(x + 3, y - 2.9, 2.7, R["edge_lab"])
        x += measure(kind, t)


def draw_chrome(pen: Pen, R: dict, st: State, ss: float):
    lab = font("saira", 7.2, ss, wght=640)
    pen.text(16, 16, "SKILLS-FOR-MOTION / REVIEW", lab, R["chrome"], "ls", 1.0)
    pen.text(W / 2 + 96, 16, st.phase, lab, R["edge_lab"], "ms", 1.0)
    if st.counter:
        pen.text(W - 16, 16, st.counter, font("mono", 8.4, ss, wght=700), R["counter"], "rs")
    pen.line([(16, 23), (W - 16, 23)], R["rule"], 1)


def draw_note(pen: Pen, R: dict, st: State, ss: float):
    if st.note_chars <= 0:
        return
    f = font("mono", 11.0, ss, wght=600)
    s = "› " + NOTE[: st.note_chars]
    col = R["note"] if st.note_done < 1 else R["note_done"]
    if 0 < st.note_done < 1:
        col = _mix(R["note"], R["note_done"], st.note_done)
    w = pen.text(CELL_X0, NOTE_Y, s, f, col)
    if st.note_chars < len(NOTE):
        pen.rect(CELL_X0 + w + 2, NOTE_Y - 10, CELL_X0 + w + 8, NOTE_Y + 2, fill=R["note"])
    if st.note_done > 0:
        # resolved: a running stitch through the note, sewn left to right
        x0 = CELL_X0 + pen.width("› ", f)
        x1 = x0 + (CELL_X0 + w - x0) * st.note_done
        x = x0
        while x < x1:
            pen.line([(x, NOTE_Y - 4), (min(x + 4, x1), NOTE_Y - 4)], MIST, 1.2)
            x += 7


def draw_monitor_caption(pen: Pen, R: dict, st: State, ss: float):
    lab = font("saira", 7.0, ss, wght=660)
    mono = font("mono", 8.4, ss, wght=700)
    y = MON[3] + 16
    if st.late_press_shown and st.cuts < 0.5:
        x = pen.text(MON[0], y, "LANDED 28.1", lab, R["edge_lab"], "ls", 0.8)
        pen.text(MON[0] + x + 6, y, "+6 F LATE", mono, R["counter"])
    elif st.late_press_shown and st.cuts >= STALL:
        x = pen.text(MON[0], y, "LANDED 28.1", lab, R["edge_lab"], "ls", 0.8)
        pen.text(MON[0] + x + 6, y, "0 F LATE", mono, R["counter"])


def monitor_contact(st: State) -> bool:
    """True on the frame where the mark first meets the paper (the ink spreads, then settles)."""
    if st.playhead is None:
        return False
    srcs = strip_sources(int(st.cuts))
    i = int(round(st.playhead))
    return 0 < i < len(srcs) and shot_frame(srcs[i]) >= 1.0 and shot_frame(srcs[i - 1]) < 1.0


def monitor_descent(st: State) -> float:
    if st.playhead is not None:
        srcs = strip_sources(int(st.cuts))
        return shot_frame(srcs[min(len(srcs) - 1, int(round(st.playhead)))])
    return 1.0 if st.late_press_shown else 0.0


def render(f: int, values: Values, scale: int = 2, ss_mult: int = 2, still: bool = False) -> Image.Image:
    R = ROUTES["dark"]
    ss = scale * ss_mult
    im = Image.new("RGB", (round(W * ss), round(H * ss)), R["field"])
    pen = Pen(im, ss)
    st = state(f)
    if still:
        # the reduced-motion still is the hold with the late version left in the monitor, so the
        # one image carries before and after: the press on the beat and its pale late impression
        st.ghost = 0.75
    draw_chrome(pen, R, st, ss)
    draw_monitor(pen, R, monitor_descent(st), st.ghost, ss, monitor_contact(st))
    draw_monitor_caption(pen, R, st, ss)
    draw_strip(pen, R, st, ss)
    draw_edge_print(pen, R, values, ss)
    draw_note(pen, R, st, ss)
    draw_offcuts(pen, R, st, ss)
    return im.resize((W * scale, H * scale), Image.Resampling.BOX) if ss_mult > 1 else im


# ------------------------------------------------------------------ observe
MONTHS = ("JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC")
MONTHS_LONG = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
               "October", "November", "December")
PLATFORM_NAMES = {"linux": "LINUX", "win32": "WIN", "darwin": "MAC"}
PLATFORM_LONG = {"LINUX": "Linux", "WIN": "Windows", "MAC": "macOS"}
MANIFESTS = (".claude-plugin/marketplace.json", "plugins/skills-for-motion/.claude-plugin/plugin.json")


def _parse_time(s: str | None) -> dt.datetime:
    if not s:
        return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(dt.timezone.utc)


def _runner_reports(ci_dir: Path | None, pythons: list[str], workers: int) -> list[dict]:
    reports = []
    if ci_dir:
        for js in sorted(Path(ci_dir).rglob("*.json")):
            try:
                d = json.loads(js.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if isinstance(d, dict) and {"counts", "platform", "python"} <= d.keys():
                d["_locator"] = str(js.relative_to(ci_dir))
                reports.append(d)
    for py in pythons:
        js = HERE / f".selftest-{Path(py).name}.json"
        subprocess.run([py, str(REPO / "tools" / "run_self_tests.py"), "--workers", str(workers), "--json", str(js),
                        "--quiet", "--skip-known"], capture_output=True, text=True)
        if js.exists():
            d = json.loads(js.read_text(encoding="utf-8"))
            js.unlink()
            d["_locator"] = f"python tools/run_self_tests.py on {py}"
            reports.append(d)
    return reports


def observe(a) -> None:
    skills = sorted(p.parent.name for p in (REPO / "plugins" / "skills-for-motion" / "skills").glob("*/SKILL.md"))
    listed = subprocess.run([sys.executable, str(REPO / "tools" / "run_self_tests.py"), "--list"],
                            capture_output=True, text=True, check=True).stdout
    scripts = [ln for ln in listed.splitlines() if ln.strip().endswith(".py")]
    versions = {p: re.search(r'"version":\s*"([^"]+)"', (REPO / p).read_text(encoding="utf-8")).group(1) for p in MANIFESTS}
    version = next(iter(versions.values())) if len(set(versions.values())) == 1 else "CONFLICT"

    reports = _runner_reports(a.ci_results, a.python or [], a.workers)
    platforms: dict = {name: None for name in ("LINUX", "WIN", "MAC")}
    evidence = []
    by_platform: dict = {}
    for r in reports:
        name = PLATFORM_NAMES.get(r["platform"])
        if not name:
            continue
        total = len(r["results"]) if r.get("results") else sum(r["counts"].values())
        passed = r["counts"].get("pass", 0)
        by_platform.setdefault(name, []).append((passed, total, r["python"]))
        evidence.append({"kind": "self-test-run", "locator": r["_locator"],
                         "observed_value": {"python": r["python"], "platform": r["platform"], "counts": r["counts"],
                                            "partial": r.get("partial", 0), "flaky": r.get("flaky", 0),
                                            "not_passing": [x["script"] for x in r["results"] if x["status"] != "pass"]
                                            if r.get("results") else r.get("not_passing", [])}})
    for name, runs in by_platform.items():
        worst = min(runs)                       # the worst interpreter decides what is printed
        platforms[name] = f"{worst[0]}/{worst[1]}"

    t = _parse_time(a.observed_at)
    values = {
        "skills": len(skills), "scripts": len(scripts), "platforms": platforms, "version": version,
        "observed_at": t.isoformat(), "observed_label": f"{t.day} {MONTHS[t.month - 1]} {t.year}",
        "pythons": {name: sorted({p for _, _, p in runs}) for name, runs in by_platform.items()},
        "source": {"run": a.source_url, "commit": a.commit},
    }
    receipt = {
        "schema_version": "shitty-badges.evidence-receipt.v2", "claim_id": "readme-widget", "claim_version": "1",
        "result_state": values, "evidence_state": "current" if reports else "partial",
        "clocks": {"event_at": None, "observed_at": t.isoformat(),
                   "generated_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat(),
                   "delivered_at": None, "expires_at": None},
        "evidence": [{"kind": "directory-listing", "locator": "plugins/skills-for-motion/skills/*/SKILL.md",
                      "observed_value": len(skills)},
                     {"kind": "runner-listing", "locator": "python tools/run_self_tests.py --list",
                      "observed_value": len(scripts)}]
                    + [{"kind": "manifest", "locator": p, "observed_value": v} for p, v in versions.items()] + evidence,
        "verification": {"status": "unverified",
                         "notes": "Self-tests: the worst interpreter per platform is printed; a platform with no "
                                  "runner report is printed as a hollow dot, not as a pass."},
    }
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "values.json").write_text(json.dumps(values, indent=1) + "\n", encoding="utf-8")
    (a.out / "receipt.json").write_text(json.dumps(receipt, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: values[k] for k in ("skills", "scripts", "platforms", "version", "observed_label")}))


# ------------------------------------------------------------------ render and encode
STILL_FRAME = 200


def values_md(d: dict) -> str:
    t = _parse_time(d["observed_at"])
    tests = []
    for name, res in d["platforms"].items():
        long = PLATFORM_LONG[name]
        if res:
            p, n = res.split("/")
            py = ", ".join(d.get("pythons", {}).get(name, []))
            tests.append(f"{long} {p} of {n}" + (f" (Python {py})" if py else ""))
        else:
            tests.append(f"{long} not observed")
    src = d.get("source") or {}
    lines = [
        "# Skills for Motion: observed values",
        "",
        f"Observed {t.day} {MONTHS_LONG[t.month - 1]} {t.year}"
        + (f" from [this self-test run]({src['run']})" if src.get("run") else "")
        + (f" at commit `{src['commit'][:12]}`" if src.get("commit") else "") + ".",
        "",
        f"- Skills: {d['skills']}",
        f"- Scripts (self-test entry points): {d['scripts']}",
        f"- Self-tests passing: {'; '.join(tests)}",
        f"- Version: {d['version']} (as declared in both plugin manifests)",
        "",
        "The README widget is drawn from these values by `tools/widget/build_widget.py`, run by "
        "`.github/workflows/widget.yml` after each self-test run on main. Evidence: `receipt.json`.",
        "",
    ]
    return "\n".join(lines)


def encode_webp(frames: list[Image.Image], path: Path, ms: int = 1000 // FPS) -> None:
    """Animated WebP, lossless (the banner's format): exact greys, about a third of the GIF."""
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=ms, loop=0, lossless=True, method=4)


def encode_gif(frames: list[Image.Image], path: Path, ms: int = 1000 // FPS) -> None:
    """One shared palette for the whole loop (the art is a dozen warm greys and their edges),
    no dithering, so flat fields stay flat and identical frames merge into holds."""
    step = max(1, len(frames) // 40)
    sample = frames[::step]
    w, h = sample[0].size
    mosaic = Image.new("RGB", (w, h * len(sample)))
    for i, fr in enumerate(sample):
        mosaic.paste(fr, (0, i * h))
    pal = mosaic.quantize(colors=96, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    q = [fr.quantize(palette=pal, dither=Image.Dither.NONE) for fr in frames]
    q[0].save(path, save_all=True, append_images=q[1:], duration=ms, loop=0, optimize=False, disposal=1)


def render_all(a) -> None:
    d = json.loads(Path(a.values).read_text(encoding="utf-8"))
    v = Values.load(a.values)
    a.out.mkdir(parents=True, exist_ok=True)
    frames = [render(i, v, a.scale) for i in range(LOOP)]
    encode_webp(frames, a.out / "widget.webp")
    if a.gif:
        encode_gif(frames, a.out / "widget.gif")
    render(STILL_FRAME, v, a.scale, still=True).save(a.out / "widget-still.png", optimize=True)
    (a.out / "VALUES.md").write_text(values_md(d), encoding="utf-8")
    if a.frames:
        a.frames.mkdir(parents=True, exist_ok=True)
        for i, fr in enumerate(frames):
            fr.save(a.frames / f"frame-{i:04d}.png")
    print(json.dumps({"frames": LOOP, "fps": FPS, "seconds": LOOP / FPS,
                      "webp_bytes": (a.out / "widget.webp").stat().st_size,
                      "still_bytes": (a.out / "widget-still.png").stat().st_size}))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    o = sub.add_parser("observe", help="count, read and collect self-test results into values.json")
    o.add_argument("--ci-results", type=Path, help="folder holding run_self_tests.py JSON files (searched recursively)")
    o.add_argument("--python", action="append", help="interpreter to run the self-tests with here (repeatable)")
    o.add_argument("--workers", type=int, default=2)
    o.add_argument("--observed-at", help="ISO time of the observation (default: now)")
    o.add_argument("--source-url", help="link to the run the results came from")
    o.add_argument("--commit", help="commit the results belong to")
    o.add_argument("--out", type=Path, default=HERE / "out")
    r = sub.add_parser("render", help="draw widget.webp, widget-still.png and VALUES.md from values.json")
    r.add_argument("--values", type=Path, default=HERE / "out" / "values.json")
    r.add_argument("--out", type=Path, default=HERE / "out")
    r.add_argument("--scale", type=int, default=2, help="pixels per CSS px (the box is 800x260)")
    r.add_argument("--frames", type=Path, help="also write every frame as PNG here")
    r.add_argument("--gif", action="store_true", help="also write widget.gif (larger; for hosts without WebP)")
    a = ap.parse_args()
    {"observe": observe, "render": render_all}[a.cmd](a)


if __name__ == "__main__":
    main()

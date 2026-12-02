#!/usr/bin/env python3
"""Audit how colour travels from input to viewer: the transform graph, mismatches seen on screen, print
proofs, and the viewing conditions an image will meet.

Subcommands
  graph     check a pipeline graph (assets/colour-pipeline-graph.schema.json): structure (cycles, unreachable
            stages, display targets), and every edge for silent reinterpretation (primaries, white, transfer,
            range or alpha changing with no conversion), double or missing encoding, compositing, light, blur
            or resampling at a stage that is not linear light, scene-referred values reaching a display with
            no view transform, non-linear work on premultiplied colour, linear light in 8 bits, and HDR
            outputs without peak or metadata. Also measures an optional luminance series.
  trace     an intended image and the image actually observed (screenshot, export re-read, review grab):
            rank the common interpretation and display mismatches (gamma 2.2/2.4 vs sRGB, P3 or Rec. 2020
            values shown as sRGB and the reverse, legal/full range, linear shown as encoded, double encoding,
            D50/D65 white, BT.709 video decoded with the BT.601 matrix and the reverse) by how well each
            reproduces the observation, and fit the residual tone curve and a linear 3x3 matrix.
  diff      two versions of a picture (before/after a stage, two renders, a re-export): optionally register
            them, map their CIEDE2000 difference as a heat map, and list the changed regions with boxes.
  print     prepare a print: effective and required resolution for the print size and viewing distance,
            aspect fit, and, with the press or paper ICC profile, a soft proof, an out-of-gamut map from a
            colorimetric round trip, and total ink coverage for CMYK profiles (Pillow ImageCms / LittleCMS).
  viewing   simulate a display in a lit room: peak and black level, ambient light reflected by the screen
            (optionally coloured, e.g. 3000K), the effective contrast ratio, which dark code values stop
            being distinguishable, the chroma lost, and the contrast of named colour pairs under that light.
  series    exposure steadiness of a luminance series or a folder of frames (stops per frame).
  --self-test
The earlier form `colour_pipeline_audit.py graph.json` still runs `graph`.
Requires numpy; Pillow for images and ICC work.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

import _colour_core as cc
from _colour_io import emit_json, finding, finite, list_frames, overall, parse_hex, read_image, write_image
from _schema_check import require_valid

LUMA = np.array([0.2126, 0.7152, 0.0722])
NONLINEAR_TRANSFERS = ("srgb", "rec709", "gamma2.2", "gamma2.4", "pq", "hlg", "log")
LINEAR_LIGHT_OPERATIONS = ("composite", "light", "blur", "resample")   # only physically correct in linear light


# ---------------------------------------------------------------- graph audit
def _transfer_kind(node):
    transfer = str(node.get("transfer", "")).lower()
    if transfer.startswith("log"):
        return "log"
    return transfer


def graph_audit(data):
    nodes = data.get("nodes")
    edges = data.get("edges")
    if not isinstance(nodes, list) or not isinstance(edges, list):
        raise ValueError("a pipeline graph needs 'nodes' and 'edges' lists")
    by_id = {}
    found = []
    for node in nodes:
        if "id" not in node or "role" not in node:
            raise ValueError("every node needs an id and a role")
        if node["id"] in by_id:
            found.append(finding("FAIL", "duplicate-node", f"node id {node['id']!r} appears twice"))
        by_id[node["id"]] = node
    indegree = {i: 0 for i in by_id}
    adjacent = {i: [] for i in by_id}
    for edge in edges:
        a, b = edge.get("from"), edge.get("to")
        if a not in by_id or b not in by_id:
            found.append(finding("FAIL", "unknown-endpoint", f"edge {a!r} -> {b!r} names a node that does not exist"))
            continue
        adjacent[a].append(b)
        indegree[b] += 1
    queue = sorted(i for i, d in indegree.items() if d == 0)
    order, remaining = [], dict(indegree)
    while queue:
        node = queue.pop(0)
        order.append(node)
        for nxt in adjacent[node]:
            remaining[nxt] -= 1
            if remaining[nxt] == 0:
                queue.append(nxt)
    if len(order) != len(by_id):
        found.append(finding("FAIL", "cycle", "the transform graph contains a cycle; colour would be transformed "
                             "by its own output", nodes=sorted(set(by_id) - set(order))))
    inputs = [i for i, n in by_id.items() if n["role"] == "input"] or [i for i, d in indegree.items() if d == 0]
    reached, stack = set(), list(inputs)
    while stack:
        node = stack.pop()
        if node not in reached:
            reached.add(node)
            stack.extend(adjacent[node])
    for node_id in sorted(set(by_id) - reached):
        found.append(finding("WARN", "unreachable", f"node {node_id!r} cannot be reached from any input"))
    roles = {n["role"] for n in by_id.values()}
    if "display" not in roles and "output" not in roles:
        found.append(finding("FAIL", "no-display", "no display or output stage is declared, so nothing says how "
                             "the result is meant to be seen"))
    if "scene_linear" not in roles and any(e.get("transform") in LINEAR_LIGHT_OPERATIONS for e in edges):
        found.append(finding("WARN", "no-scene-linear", "compositing, light or resampling operations run with no "
                             "scene-linear stage; those operations are only physically correct in linear light"))
    edge_rows = [edge_findings(by_id[e["from"]], by_id[e["to"]], e, found)
                 for e in edges if e.get("from") in by_id and e.get("to") in by_id]
    for node in by_id.values():
        node_findings(node, found)
    for target in data.get("display_targets", []):
        node = by_id.get(target.get("node"))
        if node is None:
            found.append(finding("FAIL", "target-missing", f"display target {target.get('name')!r} points to an "
                                 "unknown node"))
            continue
        mastering = data.get("hdr", {}).get("mastering_peak_nits")
        if mastering and target.get("peak_nits") and target["peak_nits"] < mastering:
            found.append(finding("WARN", "display-tone-maps", f"target {target.get('name')!r} peaks at "
                                 f"{target['peak_nits']} nits below the {mastering}-nit master; the display's own "
                                 "tone mapping will decide the highlights unless a trim is delivered"))
    gamut_rows = []
    spaces = {"srgb": "srgb", "p3": "display-p3", "rec2020": "rec2020"}
    for case in data.get("gamut_cases", []):
        values, space, _ = cc.colour_from_spec(case)
        for node in by_id.values():
            target = spaces.get(str(node.get("primaries", "")).lower())
            if node["role"] not in ("display", "output") or target is None:
                continue
            inside = bool(cc.in_gamut(cc.convert(values, space, target), target, 1e-4))
            gamut_rows.append({"case": case, "node": node["id"], "in_gamut": inside})
            if not inside:
                found.append(finding("WARN", "gamut-case-outside", f"{case} is outside {node['id']}'s "
                                     f"{node['primaries']} gamut; decide its mapping instead of letting the "
                                     "conversion clip it", node=node["id"]))
    return {"topological_order": order, "edges": edge_rows, "gamut_cases": gamut_rows, "findings": found}


def edge_findings(a, b, edge, found):
    """What one edge changes, and whether the declared transform accounts for it."""
    transform = str(edge.get("transform", "none")).lower()
    label = f"{a['id']} -> {b['id']}"
    changes = [key for key in ("primaries", "white", "transfer", "range", "alpha", "referred")
               if a.get(key) and b.get(key) and str(a[key]).lower() != str(b[key]).lower()]
    if transform == "none" and changes:
        found.append(finding("FAIL", "silent-reinterpretation", f"{label} changes {', '.join(changes)} with no "
                             "conversion: the same numbers will be read as different colours", edge=label))
    a_kind, b_kind = _transfer_kind(a), _transfer_kind(b)
    if transform == "encode" and a_kind in NONLINEAR_TRANSFERS:
        found.append(finding("FAIL", "double-encode", f"{label} encodes values that are already encoded "
                             f"({a.get('transfer')}); mid-tones will wash out", edge=label))
    if transform == "decode" and a_kind == "linear":
        found.append(finding("FAIL", "double-decode", f"{label} decodes values that are already linear; "
                             "mid-tones will darken", edge=label))
    encoded_ends = [f"{n['id']} is {n.get('transfer')}" for n, kind in ((a, a_kind), (b, b_kind))
                    if kind in NONLINEAR_TRANSFERS]
    if transform in LINEAR_LIGHT_OPERATIONS and encoded_ends:
        found.append(finding("FAIL", "nonlinear-light-operation", f"{label} runs '{transform}' where colour is not "
                             f"linear light ({', '.join(encoded_ends)}); on encoded values soft edges and blurred "
                             "highlights darken, added light overshoots and mixed hues shift. Decode to a linear "
                             f"stage, run '{transform}' there, then encode on an edge of its own", edge=label))
    if str(a.get("referred", "")).lower() == "scene" and b["role"] in ("display", "output") and \
            transform not in ("view", "tone-map", "odt"):
        found.append(finding("WARN", "no-view-transform", f"{label} takes scene-referred light to a display with "
                             f"'{transform}'; values above display white will clip instead of rolling off",
                             edge=label))
    if str(a.get("alpha", "")).lower() == "premultiplied" and transform in ("grade", "tone-map", "view", "curve"):
        found.append(finding("WARN", "nonlinear-on-premultiplied", f"{label} applies a non-linear '{transform}' to "
                             "premultiplied colour; unpremultiply first or edges will darken or fringe", edge=label))
    if "range" in changes and transform not in ("convert", "range"):
        found.append(finding("FAIL", "range-mismatch", f"{label} moves between {a.get('range')} and "
                             f"{b.get('range')} range without a range conversion: blacks lift or crush", edge=label))
    return {"edge": label, "transform": transform, "changes": changes}


def node_findings(node, found):
    kind = _transfer_kind(node)
    depth = str(node.get("bit_depth", "")).lower()
    if kind == "linear" and depth in ("8", "8bit", "8-bit"):
        found.append(finding("WARN", "linear-8bit", f"{node['id']} stores linear light in 8 bits; shadows will "
                             "band. Use half float, or encode before quantising", node=node["id"]))
    if kind in ("pq", "hlg") and node["role"] in ("display", "output"):
        if not node.get("peak_nits"):
            found.append(finding("WARN", "hdr-peak-missing", f"{node['id']} is {kind.upper()} but declares no peak "
                                 "luminance", node=node["id"]))
        if kind == "pq" and not node.get("metadata"):
            found.append(finding("WARN", "hdr-metadata-missing", f"{node['id']} is PQ with no HDR metadata "
                                 "(mastering display, MaxCLL/MaxFALL); players will guess", node=node["id"]))


def series_stats(values):
    values = np.asarray(values, float)
    if values.size < 2:
        return {}
    if np.any(values < 0):
        raise ValueError("luminance values must not be negative")
    stops = np.abs(np.log2((values[1:] + 1e-6) / (values[:-1] + 1e-6)))
    return {"samples": int(values.size), "max_luminance_delta": round(float(np.abs(np.diff(values)).max()), 6),
            "max_stop_delta": round(float(stops.max()), 4), "mean_stop_delta": round(float(stops.mean()), 4),
            "largest_step_at": int(stops.argmax()) + 1}


def run_graph(args):
    data = json.loads(Path(args.input).read_text(encoding="utf-8"))
    require_valid(data, "colour-pipeline-graph.schema.json")
    result = graph_audit(data)
    if data.get("luminance_series"):
        result["temporal"] = series_stats(data["luminance_series"])
        if result["temporal"].get("max_stop_delta", 0) > args.max_stops:
            result["findings"].append(finding("WARN", "exposure-jump", f"the luminance series jumps "
                                              f"{result['temporal']['max_stop_delta']} stops between samples"))
    found = result["findings"]
    result["findings"] = found or [finding("PASS", "graph-consistent", "every edge accounts for what it changes")]
    result["status"] = overall(result["findings"])
    result["ok"] = result["status"] != "FAIL"
    return result


def run_series(args):
    if args.frames:
        values = []
        for path in list_frames(args.frames, args.pattern):
            array, info = read_image(path)
            rgb = array[..., :3] if array.shape[-1] >= 3 else np.repeat(array[..., :1], 3, -1)
            lin = rgb if info["format"] in ("hdr",) or args.encoding == "linear" else cc.srgb_decode(rgb)
            values.append(float((lin @ LUMA).mean()))
    else:
        data = json.loads(Path(args.input).read_text(encoding="utf-8"))
        values = data.get("luminance_series", data) if isinstance(data, dict) else data
    stats = series_stats(values)
    found = []
    if stats and stats["max_stop_delta"] > args.max_stops:
        found.append(finding("WARN", "exposure-jump", f"mean luminance jumps {stats['max_stop_delta']} stops at "
                             f"sample {stats['largest_step_at']}", sample=stats["largest_step_at"]))
    return {"series": [round(v, 6) for v in values], "temporal": stats,
            "findings": found or [finding("PASS", "steady", "no step exceeds the limit")],
            "status": overall(found) if found else "PASS"}


# ---------------------------------------------------------------- trace a mismatch
def _adapt(ref, source, destination):
    lin = cc.srgb_decode(ref)
    xyz = cc.apply_matrix(cc.rgb_matrices("srgb-linear")[0], lin)
    xyz = cc.apply_matrix(cc.adaptation_matrix(source, destination), xyz)
    return cc.srgb_encode(cc.apply_matrix(cc.rgb_matrices("srgb-linear")[1], xyz))


def _ycbcr_swap(v, encode_k, decode_k):
    """Encode R'G'B' to Y'CbCr with one matrix (Kr, Kb) and decode with another: a player using the wrong
    video matrix (BT.601 for BT.709 content, or the reverse) shifts greens, reds and skin tones."""
    kr, kb = encode_k
    r, g, b = v[..., 0], v[..., 1], v[..., 2]
    y = kr * r + (1 - kr - kb) * g + kb * b
    cb, cr = (b - y) / (2 * (1 - kb)), (r - y) / (2 * (1 - kr))
    kr, kb = decode_k
    r2, b2 = y + 2 * (1 - kr) * cr, y + 2 * (1 - kb) * cb
    return np.stack([r2, (y - kr * r2 - kb * b2) / (1 - kr - kb), b2], -1)


BT709_K, BT601_K = (0.2126, 0.0722), (0.299, 0.114)

# Each maps the intended picture (encoded sRGB codes) to what a viewer would show if the named mistake happened.
HYPOTHESES = {
    "as intended": lambda v: v,
    "sRGB file shown with a pure 2.2 display gamma": lambda v: cc.convert(v, "srgb-gamma2.2", "srgb"),
    "2.2-gamma file treated as sRGB": lambda v: cc.convert(v, "srgb", "srgb-gamma2.2"),
    "video (BT.1886, gamma 2.4) shown on an sRGB path": lambda v: cc.convert(v, "rec709-gamma2.4", "srgb"),
    "sRGB treated as gamma 2.4 video (washed-out gamma shift)": lambda v: cc.convert(v, "srgb", "rec709-gamma2.4"),
    "Display P3 values shown as sRGB (profile ignored)": lambda v: cc.convert(v, "srgb", "display-p3"),
    "sRGB values shown unmanaged on a P3 display": lambda v: cc.convert(v, "display-p3", "srgb"),
    "Rec. 2020 values shown as sRGB": lambda v: cc.convert(v, "srgb", "rec2020"),
    "legal-range video not expanded to full range": lambda v: 16 / 255 + v * 219 / 255,
    "full-range values expanded again as if legal": lambda v: (v - 16 / 255) * 255 / 219,
    "linear-light values shown as if encoded": lambda v: cc.srgb_decode(v),
    "encoded values encoded a second time": lambda v: cc.srgb_encode(np.clip(v, 0, 1)),
    "D65 picture adapted to D50 by mistake (warm cast)": lambda v: _adapt(v, cc.D65, cc.D50),
    "D50 picture adapted to D65 by mistake (cool cast)": lambda v: _adapt(v, cc.D50, cc.D65),
    "BT.709 video decoded with the BT.601 matrix": lambda v: _ycbcr_swap(v, BT709_K, BT601_K),
    "BT.601 video decoded with the BT.709 matrix": lambda v: _ycbcr_swap(v, BT601_K, BT709_K),
}


def _lab(srgb):
    return cc.xyz_to_lab(cc.to_xyz65(np.clip(srgb, 0, 1), "srgb"), cc.D65)


def _resize(array, shape):
    from PIL import Image
    return np.stack([np.asarray(Image.fromarray(array[..., c].astype(np.float32)).resize(
        (shape[1], shape[0]), Image.BILINEAR), dtype=np.float64) for c in range(array.shape[-1])], -1)


def _rgb_codes(path):
    array, info = read_image(path)
    rgb = array[..., :3] if array.shape[-1] >= 3 else np.repeat(array[..., :1], 3, -1)
    if info["format"] in ("hdr", "npy"):
        raise ValueError("trace compares encoded pictures (PNG, JPEG, TIFF): what a viewer actually showed")
    return rgb


def sample_pairs(ref, obs, count=40000, seed=0):
    """The same random pixels from two equally sized pictures, as (N, 3) arrays."""
    flat_ref, flat_obs = ref.reshape(-1, 3), obs.reshape(-1, 3)
    pick = np.random.default_rng(seed).choice(len(flat_ref), size=min(len(flat_ref), count), replace=False)
    return flat_ref[pick], flat_obs[pick]


def rank_mismatches(ref_s, obs_s):
    """Each listed mistake applied to the intended pixels, ranked by mean dE2000 to the observed ones."""
    lab_obs = _lab(obs_s)
    ranking = []
    for name, mapping in HYPOTHESES.items():
        de = cc.delta_e2000(_lab(np.clip(mapping(ref_s), 0, 1)), lab_obs)
        ranking.append({"hypothesis": name, "mean_delta_e2000": round(float(de.mean()), 3),
                        "p95_delta_e2000": round(float(np.percentile(de, 95)), 3)})
    ranking.sort(key=lambda r: r["mean_delta_e2000"])
    return ranking


def trace(args):
    ref = _rgb_codes(args.intended)
    obs = _rgb_codes(args.observed)
    resized = obs.shape != ref.shape
    if resized:
        obs = np.clip(_resize(obs, ref.shape), 0, 1)
    ref_s, obs_s = sample_pairs(ref, obs)
    ranking = rank_mismatches(ref_s, obs_s)
    baseline = next(r for r in ranking if r["hypothesis"] == "as intended")["mean_delta_e2000"]
    fits = []
    usable = np.all((ref_s > 0.05) & (ref_s < 0.95) & (obs_s > 0.02) & (obs_s < 0.98), axis=1)
    for c, channel in enumerate("RGB"):
        if usable.sum() > 20:
            slope, intercept = np.polyfit(np.log(ref_s[usable, c]), np.log(obs_s[usable, c]), 1)
            fits.append({"channel": channel, "exponent": round(float(slope), 4), "gain": round(float(math.exp(intercept)), 4)})
    lin_ref, lin_obs = cc.srgb_decode(ref_s), cc.srgb_decode(obs_s)
    matrix = np.linalg.lstsq(lin_ref, lin_obs, rcond=None)[0].T
    off_diagonal = float(np.abs(matrix - np.diag(np.diag(matrix))).sum())
    best = ranking[0]
    found = []
    if baseline < args.tolerance:
        found.append(finding("PASS", "matches", f"the observed picture is within {baseline} dE2000 of the intended one"))
    elif best["hypothesis"] != "as intended" and best["mean_delta_e2000"] < 0.5 * baseline:
        found.append(finding("WARN", "mismatch-explained", f"most likely: {best['hypothesis']} (mean dE2000 "
                             f"{best['mean_delta_e2000']} against {baseline} as intended); check that stage of the "
                             "pipeline before changing the grade"))
    else:
        found.append(finding("WARN", "mismatch-unexplained", f"observed differs by {baseline} dE2000 and no listed "
                             "mistake accounts for it; read the tone-curve and matrix fits, then compare grades, "
                             "display settings or compression"))
    return {"intended": str(args.intended), "observed": str(args.observed), "observed_resized": resized,
            "ranking": ranking, "tone_curve_fit": fits,
            "linear_matrix_fit": np.round(matrix, 4).tolist(), "matrix_off_diagonal_sum": round(off_diagonal, 4),
            "reading": "exponents above 1 darken mid-tones; a near-diagonal matrix is a white-balance or exposure "
                       "change, large off-diagonal terms a primaries (gamut) change",
            "findings": found, "status": overall(found)}


# ---------------------------------------------------------------- local differences between two versions
def heat(values, threshold):
    """dE map -> RGB: black below a fifth of the threshold, rising through blue and yellow to red at 4x."""
    t = np.clip(values / (4 * threshold), 0, 1)
    stops = np.array([[0.0, 0.0, 0.0], [0.1, 0.2, 0.8], [1.0, 0.9, 0.1], [1.0, 0.1, 0.05]])
    pos = t * (len(stops) - 1)
    i = np.minimum(pos.astype(int), len(stops) - 2)
    f = (pos - i)[..., None]
    return np.where((values < threshold / 5)[..., None], 0.0, stops[i] * (1 - f) + stops[i + 1] * f)


def diff(args):
    """Register two versions of a picture (optionally), map their CIEDE2000 difference, and list where it is."""
    from capture_merge import _shift, _ward_grey, mtb_shift, refine_shift
    from light_pass_mix import label_components
    a, b = _rgb_codes(args.a), _rgb_codes(args.b)
    if a.shape != b.shape:
        if not args.resize:
            raise ValueError("the two pictures differ in size; pass --resize to resample the second")
        b = np.clip(_resize(b, a.shape), 0, 1)
    shift = [0, 0]
    if args.align:
        dx, dy = mtb_shift(_ward_grey(a), _ward_grey(b))
        dx, dy, _ = refine_shift(_ward_grey(a), _ward_grey(b), dx, dy)
        b = _shift(b, dx, dy)
        shift = [dx, dy]
    de = cc.delta_e2000(_lab(a), _lab(b))
    compared = np.ones(de.shape, bool)
    if shift != [0, 0]:                                  # the strip uncovered by the shift is not compared
        compared[:] = False
        compared[max(0, shift[1]):de.shape[0] + min(0, shift[1]), max(0, shift[0]):de.shape[1] + min(0, shift[0])] = True
        de = np.where(compared, de, 0.0)
    changed = de > args.threshold
    labels, count = label_components(changed)
    regions = []
    if count:
        flat = labels.ravel()
        where = np.nonzero(flat)[0]
        idx = flat[where]
        ys, xs = np.divmod(where, de.shape[1])
        area = np.bincount(idx, minlength=count + 1)
        total = np.bincount(idx, weights=de.ravel()[where], minlength=count + 1)
        x0, y0 = np.full(count + 1, de.shape[1]), np.full(count + 1, de.shape[0])
        x1, y1 = np.full(count + 1, -1), np.full(count + 1, -1)
        np.minimum.at(x0, idx, xs), np.minimum.at(y0, idx, ys), np.maximum.at(x1, idx, xs), np.maximum.at(y1, idx, ys)
        for k in np.nonzero(area >= args.min_area)[0]:
            if k:
                regions.append({"area_px": int(area[k]), "box_xywh": [int(x0[k]), int(y0[k]), int(x1[k] - x0[k] + 1),
                                                                       int(y1[k] - y0[k] + 1)],
                                "mean_delta_e2000": round(float(total[k] / area[k]), 2)})
    regions.sort(key=lambda r: -r["area_px"])
    written = write_image(args.out, heat(de, args.threshold), force=args.force, sources=[args.a, args.b])
    inside = de[compared]
    found = []
    if changed.any():
        found.append(finding("WARN", "changed", f"{changed.sum() / inside.size:.2%} of compared pixels changed by "
                             f"more than {args.threshold} dE2000: {len(regions)} regions of at least {args.min_area} "
                             f"px (of {count}); confirm each was intended, then judge the pictures themselves"))
    return {"a": str(args.a), "b": str(args.b), "alignment_shift_dx_dy": shift,
            "compared_fraction": round(float(compared.mean()), 5),
            "delta_e2000": {"mean": round(float(inside.mean()), 3), "p95": round(float(np.percentile(inside, 95)), 3),
                            "max": round(float(inside.max()), 3)},
            "changed_fraction": round(float(changed.sum() / inside.size), 5), "threshold": args.threshold,
            "regions_total": count, "regions": regions[:20], "map": written,
            "reading": "the map finds what changed and where; it does not say whether the change is better",
            "findings": found or [finding("PASS", "unchanged", "no pixel changed beyond the threshold")],
            "status": overall(found) if found else "PASS"}


# ---------------------------------------------------------------- print preparation and soft proof
def parse_size(text):
    """'210x297mm', '8x10in', '20x30cm' -> (width_in, height_in)."""
    text = str(text).strip().lower()
    for unit, per_inch in (("mm", 25.4), ("cm", 2.54), ("in", 1.0)):
        if text.endswith(unit):
            w, h = (float(v) for v in text[: -len(unit)].split("x"))
            return finite(w, "width", 1e-3) / per_inch, finite(h, "height", 1e-3) / per_inch
    raise ValueError("print size is WxH with mm, cm or in, e.g. 210x297mm")


INTENTS = {"perceptual": 0, "relative": 1, "saturation": 2, "absolute": 3}


def print_check(args):
    from PIL import Image, ImageCms
    import io
    with Image.open(args.input) as image:
        embedded = image.info.get("icc_profile")
        rgb = image.convert("RGB")
    px_w, px_h = rgb.size
    width_in, height_in = parse_size(args.size)
    ppi = min(px_w / width_in, px_h / height_in)
    report = {"input": str(args.input), "pixels": [px_w, px_h], "print_inches": [round(width_in, 3), round(height_in, 3)],
              "effective_ppi": round(ppi, 1), "target_ppi": args.ppi}
    found = []
    if args.viewing_distance:
        distance_in = finite(args.viewing_distance, "viewing_distance", 1) / 2.54
        needed = 1 / (distance_in * math.tan(math.radians(1 / 60)))
        report["acuity_ppi_at_distance"] = round(needed, 1)
        if ppi < needed:
            found.append(finding("WARN", "visible-pixels", f"{ppi:.0f} PPI is below the {needed:.0f} PPI a viewer "
                                 f"resolves at {args.viewing_distance} cm; render larger or view from further"))
    if ppi < 0.8 * args.ppi:
        found.append(finding("WARN", "under-target", f"{ppi:.0f} PPI is under 80% of the {args.ppi} PPI target; "
                             f"render at {math.ceil(width_in * args.ppi)}x{math.ceil(height_in * args.ppi)} px"))
    aspect_gap = abs((px_w / px_h) / (width_in / height_in) - 1)
    report["aspect_mismatch"] = round(aspect_gap, 4)
    if aspect_gap > 0.01:
        found.append(finding("WARN", "aspect", f"the image and the print differ in aspect by {aspect_gap:.1%}; decide "
                             "the crop or border instead of letting the print driver choose"))
    if not args.profile:
        found.append(finding("WARN", "no-proof", "no output ICC profile was given, so no soft proof or gamut check ran; "
                             "get the press or paper profile from the printer"))
        report.update({"findings": found, "status": overall(found)})
        return report
    source = ImageCms.ImageCmsProfile(io.BytesIO(embedded)) if embedded else ImageCms.createProfile("sRGB")
    display = ImageCms.createProfile("sRGB")
    output = ImageCms.getOpenProfile(args.profile)
    space = output.profile.xcolor_space.strip().upper()
    out_mode = {"CMYK": "CMYK", "RGB": "RGB", "GRAY": "L"}.get(space)
    if out_mode is None:
        raise ValueError(f"output profile colour space {space} is not CMYK, RGB or grey")
    flags = ImageCms.Flags.BLACKPOINTCOMPENSATION if args.bpc else ImageCms.Flags.NONE
    intent = ImageCms.Intent(INTENTS[args.intent])
    display_intent = ImageCms.Intent.ABSOLUTE_COLORIMETRIC if args.simulate_paper else ImageCms.Intent.RELATIVE_COLORIMETRIC
    proof = ImageCms.buildProofTransform(source, display, output, "RGB", "RGB", display_intent, intent,
                                         flags | ImageCms.Flags.SOFTPROOFING)
    proofed = ImageCms.applyTransform(rgb, proof)
    to_out = ImageCms.buildTransform(source, output, "RGB", out_mode, ImageCms.Intent.RELATIVE_COLORIMETRIC)
    back = ImageCms.buildTransform(output, display, out_mode, "RGB", ImageCms.Intent.RELATIVE_COLORIMETRIC)
    round_trip = ImageCms.applyTransform(ImageCms.applyTransform(rgb, to_out), back)
    original = np.asarray(rgb, dtype=np.float64) / 255
    if embedded:
        original = np.asarray(ImageCms.applyTransform(rgb, ImageCms.buildTransform(source, display, "RGB", "RGB")),
                              dtype=np.float64) / 255
    proof_arr = np.asarray(proofed, dtype=np.float64) / 255
    rt_arr = np.asarray(round_trip, dtype=np.float64) / 255
    de_proof = cc.delta_e2000(_lab(original), _lab(proof_arr))
    de_gamut = cc.delta_e2000(_lab(original), _lab(rt_arr))
    outside = de_gamut > args.gamut_threshold
    stem = Path(args.out_prefix)
    written = [write_image(f"{stem}_proof.png", proof_arr, force=args.force, sources=[args.input]),
               write_image(f"{stem}_gamut.png", np.where(outside[..., None], np.array([1.0, 0.0, 1.0]), original * 0.5 + 0.25),
                           force=args.force, sources=[args.input])]
    report.update({"profile": str(args.profile), "profile_space": space, "intent": args.intent, "bpc": args.bpc,
                   "paper_simulated": args.simulate_paper,
                   "proof_delta_e2000": {"mean": round(float(de_proof.mean()), 3),
                                         "p95": round(float(np.percentile(de_proof, 95)), 3),
                                         "max": round(float(de_proof.max()), 3)},
                   "out_of_gamut_fraction": round(float(outside.mean()), 5), "outputs": written})
    if out_mode == "CMYK":
        ink = np.asarray(ImageCms.applyTransform(rgb, ImageCms.buildTransform(source, output, "RGB", "CMYK", intent, flags)),
                         dtype=np.float64).sum(axis=-1) / 255 * 100
        report["total_ink_percent"] = {"max": round(float(ink.max()), 1), "p99": round(float(np.percentile(ink, 99)), 1),
                                       "over_limit_fraction": round(float(np.mean(ink > args.tac_limit)), 5),
                                       "limit": args.tac_limit}
        if report["total_ink_percent"]["over_limit_fraction"] > 0:
            found.append(finding("WARN", "ink-limit", f"{report['total_ink_percent']['over_limit_fraction']:.2%} of "
                                 f"pixels exceed {args.tac_limit}% total ink; the profile's own limit may differ, so "
                                 "confirm with the printer"))
    if outside.mean() > 0.01:
        found.append(finding("WARN", "out-of-gamut", f"{outside.mean():.1%} of pixels move more than "
                             f"{args.gamut_threshold} dE2000 through the print gamut; see the _gamut map and choose "
                             "the intent or adjust those colours before printing"))
    report.update({"findings": found or [finding("PASS", "print-ready", "resolution, aspect, gamut and ink are "
                                                 "within limits")], "status": overall(found) if found else "PASS"})
    return report


# ---------------------------------------------------------------- viewing conditions
def ambient_rgb(spec):
    text = str(spec).strip()
    if text.upper().endswith("K"):
        locus = "daylight" if text.upper().startswith("D") else "planckian"
        rgb = cc.kelvin_to_linear_srgb(float(text.strip("DdKk")), locus)
    else:
        rgb = cc.srgb_decode(np.asarray(parse_hex(text)[0]))
    return rgb / max(float(rgb @ LUMA), 1e-9)


def shadow_merge(peak, black, reflected, threshold):
    """Highest 8-bit code below which every step up is under `threshold` Weber contrast (dark detail lost)."""
    codes = np.arange(256) / 255
    lum = black + (peak - black) * cc.srgb_decode(codes) + reflected
    weber = np.diff(lum) / np.maximum(lum[:-1], 1e-9)
    below = np.flatnonzero(weber >= threshold)
    return int(below[0]) if below.size else 255


def viewing(args):
    array, info = read_image(args.input)
    rgb = array[..., :3] if array.shape[-1] >= 3 else np.repeat(array[..., :1], 3, -1)
    lin = cc.srgb_decode(rgb)
    peak, black = finite(args.peak, "peak", 1), finite(args.black, "black", 0)
    reflected = finite(args.reflectance, "reflectance", 0, 1) * finite(args.ambient_lux, "ambient_lux", 0) / math.pi
    tint = ambient_rgb(args.ambient_colour)
    seen = black + (peak - black) * lin + reflected * tint
    white = peak + reflected
    simulated = np.clip(seen / white, 0, 1)
    written = write_image(args.out, cc.srgb_encode(simulated), force=args.force, sources=[args.input])
    dark_merge = shadow_merge(peak, black, 0.0, args.weber)
    lit_merge = shadow_merge(peak, black, reflected, args.weber)
    def chroma(x):
        lab = cc.linear_srgb_to_oklab(np.clip(x, 0, None))
        return float(np.hypot(lab[..., 1], lab[..., 2]).mean())
    reference = np.clip((black + (peak - black) * lin) / peak, 0, 1)
    pairs = []
    for spec in args.pair or []:
        fg_hex, bg_hex = spec.split("/")
        fg, bg = (float(cc.srgb_decode(np.asarray(parse_hex(c)[0])) @ LUMA) for c in (fg_hex, bg_hex))
        dark = (black + (peak - black) * max(fg, bg)) / (black + (peak - black) * min(fg, bg))
        lit = (black + (peak - black) * max(fg, bg) + reflected) / (black + (peak - black) * min(fg, bg) + reflected)
        pairs.append({"pair": spec, "wcag_ratio": round(float(cc.wcag_ratio(np.asarray(parse_hex(fg_hex)[0]),
                                                                           np.asarray(parse_hex(bg_hex)[0]))), 2),
                      "luminance_ratio_dark_room": round(dark, 2), "luminance_ratio_in_room": round(lit, 2)})
    report = {"input": str(args.input), "peak_nits": peak, "black_nits": black, "ambient_lux": args.ambient_lux,
              "reflectance": args.reflectance, "reflected_nits": round(reflected, 4), "ambient_colour": args.ambient_colour,
              "contrast_ratio": {"dark_room": round(peak / max(black, 1e-6), 1),
                                 "in_room": round((peak + reflected) / max(black + reflected, 1e-6), 1)},
              "dark_codes_merged": {"dark_room": dark_merge, "in_room": lit_merge, "weber_threshold": args.weber,
                                    "meaning": "8-bit codes from 0 up to this value are not distinguishable step to step"},
              "chroma_kept": round(chroma(simulated) / max(chroma(reference), 1e-9), 3), "pairs": pairs,
              "simulation": written, "model": "additive screen reflection, then scaling to the adapted white; not "
                                              "an appearance model and blind to panel smearing or viewing angle"}
    found = []
    if lit_merge > dark_merge + 10:
        found.append(finding("WARN", "shadows-lost", f"in this room codes 0-{lit_merge} merge (0-{dark_merge} in the "
                             "dark); lift essential dark detail or test on the real display"))
    if report["chroma_kept"] < 0.8:
        found.append(finding("WARN", "washed-out", f"reflected light leaves {report['chroma_kept']:.0%} of the "
                             "chroma; saturated cues may stop separating"))
    for p in pairs:
        if p["luminance_ratio_in_room"] < 3 <= p["luminance_ratio_dark_room"]:
            found.append(finding("WARN", "pair-collapses", f"{p['pair']} falls to {p['luminance_ratio_in_room']}:1 "
                                 "in this light", pair=p["pair"]))
    report["findings"] = found or [finding("PASS", "holds-up", "dark detail, chroma and pairs survive these conditions")]
    report["status"] = overall(report["findings"])
    return report


# ---------------------------------------------------------------- command line
COMMANDS = ("graph", "trace", "diff", "print", "viewing", "series")


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--self-test", action="store_true")
    sub = parser.add_subparsers(dest="command")

    def common(p):
        p.add_argument("--report")
        p.add_argument("--force", action="store_true")

    p = sub.add_parser("graph")
    p.add_argument("--input", required=True, help="pipeline graph JSON")
    p.add_argument("--max-stops", type=float, default=1.0, help="largest acceptable step in a luminance series")
    common(p)

    p = sub.add_parser("trace")
    p.add_argument("--intended", required=True, help="the picture as it should look (encoded sRGB)")
    p.add_argument("--observed", required=True, help="the picture as it was actually seen or exported")
    p.add_argument("--tolerance", type=float, default=1.5, help="mean dE2000 treated as a match")
    common(p)

    p = sub.add_parser("diff")
    p.add_argument("--a", required=True, help="the earlier or reference version (encoded picture)")
    p.add_argument("--b", required=True, help="the later version to compare against it")
    p.add_argument("--align", action="store_true", help="register b onto a first (whole-pixel translation)")
    p.add_argument("--resize", action="store_true", help="resample b to a's size when they differ")
    p.add_argument("--threshold", type=float, default=2.0, help="dE2000 counted as changed")
    p.add_argument("--min-area", type=int, default=9, help="smallest region listed, pixels")
    p.add_argument("--out", required=True, help="difference heat map PNG")
    common(p)

    p = sub.add_parser("print")
    p.add_argument("--input", required=True)
    p.add_argument("--size", required=True, help="print size, e.g. 210x297mm, 8x10in")
    p.add_argument("--ppi", type=float, default=300.0, help="target resolution")
    p.add_argument("--viewing-distance", type=float, help="cm, for the acuity check")
    p.add_argument("--profile", help="output ICC profile (press, printer + paper)")
    p.add_argument("--intent", choices=tuple(INTENTS), default="relative")
    p.add_argument("--bpc", action="store_true", help="black point compensation")
    p.add_argument("--simulate-paper", action="store_true", help="absolute colorimetric proof: paper white and ink black")
    p.add_argument("--gamut-threshold", type=float, default=2.0, help="dE2000 round-trip change counted as out of gamut")
    p.add_argument("--tac-limit", type=float, default=300.0, help="total ink limit, percent")
    p.add_argument("--out-prefix", default="print", help="writes <prefix>_proof.png and <prefix>_gamut.png")
    common(p)

    p = sub.add_parser("viewing")
    p.add_argument("--input", required=True)
    p.add_argument("--peak", type=float, default=250.0, help="display white, cd/m2")
    p.add_argument("--black", type=float, default=0.25, help="display black, cd/m2")
    p.add_argument("--ambient-lux", type=float, default=300.0, help="illuminance on the screen")
    p.add_argument("--reflectance", type=float, default=0.04, help="screen reflectance (glossy about 0.04-0.05)")
    p.add_argument("--ambient-colour", default="D6500K", help="#hex or kelvin of the room light")
    p.add_argument("--weber", type=float, default=0.02, help="step contrast treated as visible")
    p.add_argument("--pair", action="append", help="#fg/#bg colour pair to test, repeatable")
    p.add_argument("--out", required=True, help="simulated view PNG")
    common(p)

    p = sub.add_parser("series")
    p.add_argument("--input", help="JSON list or {luminance_series: [...]}")
    p.add_argument("--frames", help="folder of frames instead")
    p.add_argument("--pattern", default="*")
    p.add_argument("--encoding", choices=("srgb", "linear"), default="srgb")
    p.add_argument("--max-stops", type=float, default=1.0)
    common(p)
    return parser


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] not in COMMANDS and not argv[0].startswith("-"):
        argv = ["graph", "--input"] + argv                  # the earlier positional form
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    handlers = {"graph": run_graph, "trace": trace, "diff": diff, "print": print_check, "viewing": viewing,
                "series": run_series}
    if args.command not in handlers:
        parser.error("choose graph, trace, diff, print, viewing or series, or pass --self-test")
    try:
        if args.command == "series" and not (args.input or args.frames):
            raise ValueError("series needs --input or --frames")
        result = handlers[args.command](args)
    except (ValueError, KeyError, FileExistsError, FileNotFoundError, OSError, json.JSONDecodeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
    emit_json(result, args.report, args.force)
    return 0 if result["status"] != "FAIL" else 1


# ---------------------------------------------------------------- self-test
def self_test():
    import tempfile
    parser = build_parser()
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        simple = {"nodes": [{"id": "lin", "role": "scene_linear"}, {"id": "disp", "role": "display"}],
                  "edges": [{"from": "lin", "to": "disp"}], "luminance_series": [1, 2, 1]}
        (root / "simple.json").write_text(json.dumps(simple), encoding="utf-8")
        result = run_graph(parser.parse_args(["graph", "--input", str(root / "simple.json")]))
        assert result["ok"] and result["topological_order"] == ["lin", "disp"] and result["temporal"]["max_stop_delta"] == 1.0
        broken = {"nodes": [
            {"id": "plate", "role": "input", "primaries": "p3", "transfer": "srgb", "range": "full", "alpha": "none"},
            {"id": "work", "role": "scene_linear", "primaries": "srgb", "transfer": "linear", "bit_depth": 8,
             "referred": "scene", "alpha": "premultiplied"},
            {"id": "graded", "role": "working", "primaries": "srgb", "transfer": "srgb", "alpha": "premultiplied"},
            {"id": "hdr", "role": "output", "primaries": "rec2020", "transfer": "pq", "referred": "display"},
            {"id": "web", "role": "display", "primaries": "srgb", "transfer": "srgb", "range": "legal"}],
            "edges": [{"from": "plate", "to": "work", "transform": "none"},
                      {"from": "work", "to": "graded", "transform": "grade"},
                      {"from": "graded", "to": "web", "transform": "encode"},
                      {"from": "work", "to": "hdr", "transform": "convert"}]}
        (root / "broken.json").write_text(json.dumps(broken), encoding="utf-8")
        codes = {f["code"] for f in run_graph(parser.parse_args(["graph", "--input", str(root / "broken.json")]))["findings"]}
        expected = {"silent-reinterpretation", "nonlinear-on-premultiplied", "double-encode", "no-view-transform",
                    "linear-8bit", "hdr-peak-missing", "hdr-metadata-missing"}
        assert expected <= codes, expected - codes

        # linear-light operations: the plate composite runs in scene-linear light and passes; titles composited
        # over the encoded grade fail, even though the graph has a scene-linear stage
        plate = {"id": "plate", "role": "input", "primaries": "srgb", "transfer": "srgb"}
        lin = {"id": "lin", "role": "scene_linear", "primaries": "srgb", "transfer": "linear"}
        comp = {"id": "comp", "role": "scene_linear", "primaries": "srgb", "transfer": "linear"}
        web = {"id": "web", "role": "display", "primaries": "srgb", "transfer": "srgb"}
        titles_encoded = {"nodes": [plate, lin, comp, web,
                                    {"id": "graded", "role": "working", "primaries": "srgb", "transfer": "srgb"},
                                    {"id": "titled", "role": "working", "primaries": "srgb", "transfer": "srgb"}],
                          "edges": [{"from": "plate", "to": "lin", "transform": "decode"},
                                    {"from": "lin", "to": "comp", "transform": "composite"},
                                    {"from": "comp", "to": "graded", "transform": "encode"},
                                    {"from": "graded", "to": "titled", "transform": "composite"},
                                    {"from": "titled", "to": "web", "transform": "none"}]}
        (root / "titles_encoded.json").write_text(json.dumps(titles_encoded), encoding="utf-8")
        result = run_graph(parser.parse_args(["graph", "--input", str(root / "titles_encoded.json")]))
        light_ops = [f["details"]["edge"] for f in result["findings"] if f["code"] == "nonlinear-light-operation"]
        assert light_ops == ["graded -> titled"] and result["status"] == "FAIL" and not result["ok"], result
        assert "no-scene-linear" not in {f["code"] for f in result["findings"]}
        titles_linear = {"nodes": [plate, lin, comp, web,
                                   {"id": "titled", "role": "scene_linear", "primaries": "srgb", "transfer": "linear"}],
                         "edges": [{"from": "plate", "to": "lin", "transform": "decode"},
                                   {"from": "lin", "to": "comp", "transform": "composite"},
                                   {"from": "comp", "to": "titled", "transform": "composite"},
                                   {"from": "titled", "to": "web", "transform": "encode"}]}
        (root / "titles_linear.json").write_text(json.dumps(titles_linear), encoding="utf-8")
        result = run_graph(parser.parse_args(["graph", "--input", str(root / "titles_linear.json")]))
        assert result["status"] == "PASS" and result["ok"], result["findings"]
        # a blur between linear working stages, with no stage marked scene_linear: the graph-level WARN only
        unmarked = {"nodes": [{"id": "src", "role": "input", "transfer": "srgb"},
                              {"id": "a", "role": "working", "transfer": "linear"},
                              {"id": "b", "role": "working", "transfer": "linear"},
                              {"id": "out", "role": "display", "transfer": "srgb"}],
                    "edges": [{"from": "src", "to": "a", "transform": "decode"},
                              {"from": "a", "to": "b", "transform": "blur"},
                              {"from": "b", "to": "out", "transform": "encode"}]}
        found = graph_audit(unmarked)["findings"]
        assert [(f["status"], f["code"]) for f in found] == [("WARN", "no-scene-linear")], found

        cyclic = {"nodes": [{"id": "a", "role": "input"}, {"id": "b", "role": "display"}],
                  "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "a"}]}
        assert any(f["code"] == "cycle" for f in graph_audit(cyclic)["findings"])
        wide = {"nodes": [{"id": "web", "role": "display", "primaries": "srgb"},
                          {"id": "tv", "role": "output", "primaries": "rec2020"}], "edges": [],
                "gamut_cases": [{"space": "display-p3", "values": [0, 1, 0]}]}
        assert [r["in_gamut"] for r in graph_audit(wide)["gamut_cases"]] == [False, True]
        example = json.loads((Path(__file__).resolve().parent.parent / "assets" /
                              "colour-pipeline-graph.schema.json").read_text(encoding="utf-8"))["examples"][0]
        assert not [f for f in graph_audit(example)["findings"] if f["status"] == "FAIL"]

        # trace: an observation made by a known mistake is attributed to that mistake
        yy, xx = np.mgrid[0:64, 0:96]
        intended = np.stack([xx / 95, yy / 63, 0.5 + 0.4 * np.sin(xx / 9)], -1)
        write_image(root / "intended.png", intended)
        for mistake in ("video (BT.1886, gamma 2.4) shown on an sRGB path",
                        "Display P3 values shown as sRGB (profile ignored)",
                        "legal-range video not expanded to full range",
                        "BT.709 video decoded with the BT.601 matrix"):
            write_image(root / "observed.png", np.clip(HYPOTHESES[mistake](np.round(intended * 255) / 255), 0, 1), force=True)
            result = trace(parser.parse_args(["trace", "--intended", str(root / "intended.png"), "--observed",
                                              str(root / "observed.png")]))
            assert result["ranking"][0]["hypothesis"] == mistake, (mistake, result["ranking"][:3])
        assert np.allclose(_ycbcr_swap(intended, BT709_K, BT709_K), intended)

        # diff: identical pictures pass; a moved, retouched version is registered and the retouch is located
        from image_tone_ops import gaussian_blur
        rng = np.random.default_rng(5)
        big = sum(gaussian_blur(rng.random((84, 116)), s) * s for s in (1.5, 4.0, 12.0))
        big = (np.argsort(np.argsort(big.ravel())).reshape(big.shape) + 0.5) / big.size
        big = np.stack([big, 0.9 * big ** 0.8, 0.3 + 0.5 * big], -1)
        write_image(root / "a.png", big[10:74, 10:106])
        moved = big[13:77, 5:101].copy()                     # content moved by (-5, +3) relative to a
        moved[20:30, 40:60] = [0.95, 0.05, 0.1]
        write_image(root / "b.png", moved)
        same = diff(parser.parse_args(["diff", "--a", str(root / "a.png"), "--b", str(root / "a.png"),
                                       "--out", str(root / "same.png")]))
        assert same["status"] == "PASS" and same["delta_e2000"]["max"] == 0, same
        result = diff(parser.parse_args(["diff", "--a", str(root / "a.png"), "--b", str(root / "b.png"), "--align",
                                         "--out", str(root / "heat.png")]))
        assert result["alignment_shift_dx_dy"] == [-5, 3], result["alignment_shift_dx_dy"]
        assert result["regions"][0]["box_xywh"] == [35, 23, 20, 10] and result["regions_total"] == 1, result["regions"]
        assert read_image(root / "heat.png")[0].shape[:2] == (64, 96)

        # print: sizing without a profile, and an identity proof through an RGB profile written here
        write_image(root / "art.png", np.clip(intended, 0, 1))
        result = print_check(parser.parse_args(["print", "--input", str(root / "art.png"), "--size", "100x60mm",
                                                "--viewing-distance", "30", "--out-prefix", str(root / "p")]))
        codes = {f["code"] for f in result["findings"]}
        assert {"under-target", "visible-pixels", "no-proof"} <= codes and result["effective_ppi"] < 30
        from PIL import ImageCms
        (root / "srgb.icc").write_bytes(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
        result = print_check(parser.parse_args(["print", "--input", str(root / "art.png"), "--size", "8.13x5.42mm",
                                                "--ppi", "300", "--profile", str(root / "srgb.icc"),
                                                "--out-prefix", str(root / "q")]))
        assert result["out_of_gamut_fraction"] == 0 and result["proof_delta_e2000"]["p95"] < 1.0, result

        # viewing: a bright room swallows dark codes and chroma
        result = viewing(parser.parse_args(["viewing", "--input", str(root / "intended.png"), "--ambient-lux", "2000",
                                            "--pair", "#555555/#333333", "--out", str(root / "room.png")]))
        assert result["dark_codes_merged"]["in_room"] > result["dark_codes_merged"]["dark_room"]
        assert result["chroma_kept"] < 0.9 and result["contrast_ratio"]["in_room"] < result["contrast_ratio"]["dark_room"]
        assert result["pairs"][0]["luminance_ratio_in_room"] < result["pairs"][0]["luminance_ratio_dark_room"]

        (root / "series.json").write_text(json.dumps([0.2, 0.2, 0.8, 0.8]), encoding="utf-8")
        result = run_series(parser.parse_args(["series", "--input", str(root / "series.json")]))
        assert result["status"] == "WARN" and result["temporal"]["max_stop_delta"] == 2.0
    print("colour_pipeline_audit self-test: PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())

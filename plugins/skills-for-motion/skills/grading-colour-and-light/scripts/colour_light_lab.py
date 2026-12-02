#!/usr/bin/env python3
"""Colour and light calculations for a decision in hand: convert, map into a gamut, predict appearance under
other viewing conditions, estimate chromatic brightness, simulate colour-vision deficiency, and work in stops.

  convert     one colour into any of: srgb, srgb-linear, display-p3, rec2020, acescg, xyz-d65, xyz-d50,
              lab-d50, lab-d65, lch-d50, lch-d65, oklab, oklch, cam16 (J, C, h, M, s, Q under --viewing)
              and hct (hue, chroma, tone as Material uses them). An hct input solves back to sRGB.
  gamut       an out-of-gamut colour mapped into a destination by clip, chroma-strict, css4 and adaptive-l,
              with the lightness, chroma and hue each method gives up.
  appearance  the corresponding colour: hold CAM16 J, C and h from source viewing conditions and solve
              for the colour that looks the same under destination conditions (adapting luminance,
              background, surround, white).
  hk          Helmholtz-Kohlrausch estimates for one or more colours, so saturated and neutral colours of
              equal luminance can be compared for apparent brightness: Nayatani (1997) L*_HK for object
              colours, and the Hellwig-Fairchild (2022) CAM16 revision's J_HK under --viewing conditions.
  cvd         Brettel 1997, Viénot 1999 or Machado 2009 (with severity) for a set of colours (with the
              OKLab distance of every pair, normal and simulated) or for a whole image.
  exposure    ratio and stops between two light values, or the ratio for a number of stops.

Usage:
  colour_light_lab.py convert "#3a86ff" [--from srgb] [--to oklch,hct,cam16] [--viewing v.json]
  colour_light_lab.py convert "40,48,60" --from hct
  colour_light_lab.py gamut "0.7,0.35,145" --from oklch [--to srgb]
  colour_light_lab.py appearance "#d4a373" --source-viewing dim.json --destination-viewing office.json
  colour_light_lab.py hk "#ff0000,#00a0ff,#808080" [--adapting-luminance 64] [--method VCC] [--viewing v.json]
  colour_light_lab.py cvd "#d73027,#1a9850,#fee08b" [--model brettel|vienot|machado] [--severity 0.6]
  colour_light_lab.py cvd --image frame.png --out sim.png --kind deutan [--model machado --severity 0.8]
  colour_light_lab.py exposure --a 4 --b 1 | --stops 1.5
  colour_light_lab.py --self-test
Viewing conditions JSON: {"white": "D65" | [X, Y, Z], "adapting_luminance": 16, "background_y": 20,
                         "surround": "average" | "dim" | "dark" | 0..2, "discount": false}
Add --output r.json [--force] to save the result. Requires numpy (Pillow for images).
"""
from __future__ import annotations

import argparse
import itertools
import math
import sys

import numpy as np

import _colour_core as cc
from _colour_io import emit_json, finite, load_json, read_image, to_hex, write_image

SPACES = sorted(cc.RGB_SPACES) + list(cc.OTHER_SPACES) + ["cam16", "hct"]


def parse_colour(text, space):
    """'#hex' or comma-separated numbers in `space` -> XYZ D65 (Y = 1)."""
    text = text.strip()
    if text.startswith("#"):
        values, sp, _ = cc.colour_from_spec(text)
        return cc.to_xyz65(values, sp)
    numbers = [finite(float(v), "colour component") for v in text.split(",")]
    if len(numbers) != 3:
        raise ValueError("give a #hex colour or three comma-separated numbers")
    if space == "hct":
        rgb, _, _ = cc.hct_to_srgb(*numbers)
        return cc.to_xyz65(rgb, "srgb")
    return cc.to_xyz65(np.array(numbers), space)


def viewing(spec):
    spec = spec or {}
    white = spec.get("white", "D65")
    white_xyz = cc.white_xyz(white) * 100 if isinstance(white, str) else np.asarray(white, float)
    return cc.ViewingConditions(white=white_xyz,
                                adapting_luminance=finite(spec.get("adapting_luminance", 64 / math.pi * 0.2),
                                                          "adapting_luminance", 0.0001),
                                background_y=finite(spec.get("background_y", 20), "background_y", 0.1, 100),
                                surround=spec.get("surround", "average"), discount=bool(spec.get("discount", False)))


def _round(values, digits=5):
    return [round(float(v), digits) for v in np.atleast_1d(values)]


def convert_mode(colour, source, targets, view):
    xyz = parse_colour(colour, source)
    out = {"input": colour, "from": source, "xyz_d65": _round(xyz, 6)}
    srgb = cc.from_xyz65(xyz, "srgb")
    out["srgb_in_gamut"] = bool(cc.in_gamut(srgb, "srgb"))
    out["hex"] = to_hex(np.clip(srgb, 0, 1)) + ("" if out["srgb_in_gamut"] else " (clipped)")
    for target in targets:
        if target == "cam16":
            cam = cc.cam16_forward(xyz * 100, view)
            out["cam16"] = {k: round(float(v), 4) for k, v in cam.items()}
            out["cam16"]["viewing"] = view.describe()
        elif target == "hct":
            out["hct"] = _round(cc.srgb_to_hct(np.clip(srgb, 0, 1)), 4)
        else:
            values = cc.from_xyz65(xyz, target)
            out[target] = _round(values)
            if target in cc.RGB_SPACES:
                out[f"{target}_in_gamut"] = bool(cc.in_gamut(values, target))
    return out


def gamut_mode(colour, source, destination):
    lch = cc.from_xyz65(parse_colour(colour, source), "oklch")
    results = {}
    for method in ("clip", "chroma-strict", "css4", "adaptive-l"):
        mapped, note = cc.gamut_map(lch, destination, method)
        values = np.clip(cc.convert(mapped, "oklch", destination), 0, 1)
        results[method] = {"oklch": _round(mapped), "values": _round(values),
                           "hex": to_hex(values) if destination == "srgb" else None,
                           "delta_L": round(float(mapped[0] - lch[0]), 5), "delta_C": round(float(mapped[1] - lch[1]), 5),
                           "delta_h": round(float(((mapped[2] - lch[2] + 180) % 360) - 180), 3),
                           "deltaEOK": round(float(cc.delta_eok(cc.from_polar(mapped), cc.from_polar(lch))), 5),
                           "note": note}
    return {"input": colour, "oklch": _round(lch), "destination": destination,
            "already_in_gamut": bool(cc.in_gamut(cc.convert(lch, "oklch", destination), destination)), "methods": results}


def appearance_mode(colour, source, source_vc, destination_vc):
    xyz100 = parse_colour(colour, source) * 100
    cam = cc.cam16_forward(xyz100, source_vc)
    match = cc.cam16_inverse(cam["J"], cam["C"], cam["h"], destination_vc)
    out = {"input": colour, "source": source_vc.describe(), "destination": destination_vc.describe(),
           "appearance": {k: round(float(cam[k]), 4) for k in ("J", "C", "h", "M", "Q")},
           "corresponding_xyz": _round(match, 4)}
    if np.allclose(destination_vc.white / destination_vc.white[1], cc.D65, atol=2e-3):
        srgb = cc.from_xyz65(match / 100, "srgb")
        out["corresponding_srgb"] = to_hex(np.clip(srgb, 0, 1))
        out["corresponding_in_srgb_gamut"] = bool(cc.in_gamut(srgb, "srgb"))
    back = cc.cam16_forward(match, destination_vc)
    out["check"] = {k: round(float(back[k]), 4) for k in ("J", "C", "h")}
    return out


def hk_mode(colours, adapting, method, view=None):
    """Two models side by side: Nayatani (1997) L*_HK for object colours, and the Hellwig-Fairchild (2022)
    CAM16 revision with its H-K extension (J_HK) under stated viewing conditions."""
    view = view or viewing({"adapting_luminance": adapting})
    rows = []
    for colour in colours:
        xyz = parse_colour(colour, "srgb")
        hk, lstar = cc.nayatani_hk_lightness(xyz, cc.D65, adapting, method)
        hf = cc.hellwig2022_forward(xyz * 100, view)
        rows.append({"colour": colour, "relative_luminance": round(float(xyz[1]), 5), "L*": round(float(lstar), 3),
                     "L*_HK": round(float(hk), 3), "brightness_factor": round(float(hk / lstar), 4) if lstar else None,
                     "hellwig2022": {"J": round(float(hf["J"]), 3), "J_HK": round(float(hf["J_HK"]), 3),
                                     "hk_increment": round(float(hf["J_HK"] - hf["J"]), 3), "C": round(float(hf["C"]), 3)}})
    return {"method": method, "adapting_luminance": adapting, "viewing": view.describe(), "colours": rows,
            "brightest_by_nayatani": max(rows, key=lambda r: r["L*_HK"])["colour"],
            "brightest_by_hellwig2022": max(rows, key=lambda r: r["hellwig2022"]["J_HK"])["colour"],
            "note": "Model estimates; equal luminance is not equal apparent brightness for saturated colours, and "
                    "the two models can disagree. Confirm on the target display, in the real surround."}


def cvd_mode(colours, model, severity, kinds=("protan", "deutan", "tritan")):
    srgb = np.array([np.clip(cc.from_xyz65(parse_colour(c, "srgb"), "srgb"), 0, 1) for c in colours])
    out = {"model": model, "severity": severity if model == "machado" else 1.0, "colours": colours, "simulated": {}, "pairs": []}
    normal_ok = cc.convert(srgb, "srgb", "oklab")
    sims = {}
    for kind in kinds:
        sim = cc.simulate_cvd(srgb, kind, model, severity)
        sims[kind] = cc.convert(sim, "srgb", "oklab")
        out["simulated"][kind] = [to_hex(s) for s in sim]
    for i, j in itertools.combinations(range(len(colours)), 2):
        row = {"pair": [colours[i], colours[j]], "normal": round(float(cc.delta_eok(normal_ok[i], normal_ok[j])), 4)}
        for kind in kinds:
            row[kind] = round(float(cc.delta_eok(sims[kind][i], sims[kind][j])), 4)
        out["pairs"].append(row)
    out["note"] = ("A simulation is a model of one kind of colour vision, not a viewer. Pairs whose simulated distance "
                   "falls near or below about 0.05 deltaEOK need a second cue (shape, label, position, pattern).")
    return out


def cvd_image(path, out_path, kind, model, severity, force):
    image, info = read_image(path)
    rgb = np.clip(image[..., :3], 0, 1)
    sim = cc.simulate_cvd(rgb, kind, model, severity)
    if image.shape[-1] == 4:
        sim = np.concatenate([sim, image[..., 3:4]], axis=-1)
    written = write_image(out_path, sim, bits=16 if info.get("bits") == 16 else 8, force=force, sources=[path])
    return {"input": str(path), "output": written, "kind": kind, "model": model,
            "severity": severity if model == "machado" else 1.0}


def exposure_mode(a=None, b=None, stops=None):
    if stops is not None:
        s = finite(stops, "stops")
        return {"stops": s, "ratio": 2 ** s}
    a, b = finite(a, "a"), finite(b, "b")
    if a <= 0 or b <= 0:
        raise ValueError("light values must be positive")
    return {"ratio": a / b, "stops": math.log2(a / b)}


def legacy(mode, data):
    """The earlier --mode interface: convert {"rgb"}, interpolate {"a", "b", "samples", "space"}, exposure {"a", "b"}."""
    if mode == "convert":
        lab = cc.convert(np.asarray(data["rgb"], float), "srgb", "oklab")
        return {"oklab": _round(lab, 6), "oklch": _round(cc.to_polar(lab), 6)}
    if mode == "interpolate":
        from colour_interpolate import path
        keys = [{"t": 0, "values": np.asarray(data["a"], float), "space": "srgb", "alpha": 1.0},
                {"t": 1, "values": np.asarray(data["b"], float), "space": "srgb", "alpha": 1.0}]
        n = int(data.get("samples", 9))
        space = data.get("space", "oklab")
        values, _ = path(keys, space, "shorter", True, None, np.linspace(0, 1, n))
        rgb = cc.convert(values, space, "srgb")
        return {"samples": [{"rgb": _round(r, 6), "in_gamut": bool(cc.in_gamut(r, "srgb"))} for r in rgb]}
    return exposure_mode(data["a"], data["b"])


def _self_test():
    import tempfile
    from pathlib import Path
    red = convert_mode("#ff0000", "srgb", ["oklch", "hct", "lab-d65", "cam16", "display-p3"], viewing(None))
    assert abs(red["oklch"][0] - 0.62796) < 1e-4 and abs(red["oklch"][2] - 29.234) < 0.01, red["oklch"]
    assert abs(red["hct"][1] - 113.36) < 0.05 and abs(red["hct"][2] - 53.24) < 0.01, red["hct"]
    back = convert_mode(",".join(str(v) for v in red["hct"]), "hct", ["srgb"], viewing(None))
    assert back["hex"] == "#ff0000", back
    vivid = gamut_mode("0.7,0.35,145", "oklch", "srgb")
    m = vivid["methods"]
    assert not vivid["already_in_gamut"] and abs(m["chroma-strict"]["delta_L"]) < 1e-9 and abs(m["chroma-strict"]["delta_h"]) < 1e-6
    assert m["css4"]["oklch"][1] >= m["chroma-strict"]["oklch"][1] - 1e-4
    office = {"adapting_luminance": 64, "background_y": 20, "surround": "average"}
    cinema = {"adapting_luminance": 4, "background_y": 10, "surround": "dark"}
    same = appearance_mode("#7f9fbf", "srgb", viewing(office), viewing(office))
    assert same["corresponding_srgb"] == "#7f9fbf", same
    moved = appearance_mode("#7f9fbf", "srgb", viewing(office), viewing(cinema))
    assert moved["corresponding_srgb"] != "#7f9fbf" and abs(moved["check"]["J"] - moved["appearance"]["J"]) < 1e-6
    hk = hk_mode(["#ff0000", "#777777"], 63.66, "VCC")
    assert hk["colours"][0]["brightness_factor"] > 1.2 and abs(hk["colours"][1]["brightness_factor"] - 1) < 1e-6
    # A grey keeps a trace of chroma under incomplete adaptation (D < 1), so its increment is small, not zero.
    assert hk["colours"][0]["hellwig2022"]["hk_increment"] > 5 and hk["colours"][1]["hellwig2022"]["hk_increment"] < 1
    cvd = cvd_mode(["#d73027", "#1a9850"], "brettel", 1.0)
    assert cvd["pairs"][0]["deutan"] < cvd["pairs"][0]["normal"] / 3, cvd["pairs"]
    graded = [cvd_mode(["#d73027", "#1a9850"], "machado", s)["pairs"][0]["deutan"] for s in (0.2, 0.6, 1.0)]
    assert graded[0] > graded[1] > graded[2], graded
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "in.png"
        write_image(src, np.dstack([np.linspace(0, 1, 32)[None, :].repeat(8, 0)] * 3))
        info = cvd_image(src, Path(tmp) / "out.png", "tritan", "brettel", 1.0, False)
        assert Path(info["output"]).exists()
    assert exposure_mode(4, 1)["stops"] == 2 and exposure_mode(stops=-1)["ratio"] == 0.5
    old = legacy("convert", {"rgb": [1, 0, 0]})
    assert abs(old["oklab"][0] - 0.627955) < 1e-5
    return {"status": "PASS", "red_oklch": red["oklch"], "red_hct": red["hct"], "deutan_distance_by_severity": graded,
            "cinema_match": moved["corresponding_srgb"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--self-test", action="store_true")
    parser.add_argument("--mode", choices=["convert", "interpolate", "exposure"], help="earlier interface, with --input")
    parser.add_argument("--input")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    sub = parser.add_subparsers(dest="command")
    p = sub.add_parser("convert")
    p.add_argument("colour")
    p.add_argument("--from", dest="source", default="srgb", choices=SPACES)
    p.add_argument("--to", default="oklch,lab-d65,hct")
    p.add_argument("--viewing")
    p = sub.add_parser("gamut")
    p.add_argument("colour")
    p.add_argument("--from", dest="source", default="oklch", choices=SPACES)
    p.add_argument("--to", dest="destination", default="srgb", choices=sorted(cc.RGB_SPACES))
    p = sub.add_parser("appearance")
    p.add_argument("colour")
    p.add_argument("--from", dest="source", default="srgb", choices=SPACES)
    p.add_argument("--source-viewing", dest="source_viewing", required=True)
    p.add_argument("--destination-viewing", dest="destination_viewing", required=True)
    p = sub.add_parser("hk")
    p.add_argument("colours")
    p.add_argument("--adapting-luminance", type=float, default=63.66)
    p.add_argument("--method", choices=["VCC", "VAC"], default="VCC")
    p.add_argument("--viewing", help="viewing conditions JSON for the Hellwig-Fairchild estimate")
    p = sub.add_parser("cvd")
    p.add_argument("colours", nargs="?")
    p.add_argument("--model", choices=["brettel", "vienot", "machado"], default="brettel")
    p.add_argument("--severity", type=float, default=1.0)
    p.add_argument("--image")
    p.add_argument("--out")
    p.add_argument("--kind", choices=["protan", "deutan", "tritan"], default="deutan")
    p = sub.add_parser("exposure")
    p.add_argument("--a", type=float)
    p.add_argument("--b", type=float)
    p.add_argument("--stops", type=float)
    args = parser.parse_args()
    if args.self_test:
        emit_json(_self_test())
        return 0
    try:
        if args.mode:
            result = legacy(args.mode, load_json(args.input) if args.input else json_from_stdin())
        elif args.command == "convert":
            result = convert_mode(args.colour, args.source, [t.strip() for t in args.to.split(",") if t.strip()],
                                  viewing(load_json(args.viewing) if args.viewing else None))
        elif args.command == "gamut":
            result = gamut_mode(args.colour, args.source, args.destination)
        elif args.command == "appearance":
            result = appearance_mode(args.colour, args.source, viewing(load_json(args.source_viewing)),
                                     viewing(load_json(args.destination_viewing)))
        elif args.command == "hk":
            result = hk_mode([c for c in args.colours.split(",") if c], args.adapting_luminance, args.method,
                             viewing(load_json(args.viewing)) if args.viewing else None)
        elif args.command == "cvd":
            if args.image:
                if not args.out:
                    parser.error("cvd --image needs --out")
                result = cvd_image(args.image, args.out, args.kind, args.model, args.severity, args.force)
            else:
                result = cvd_mode([c for c in (args.colours or "").split(",") if c], args.model, args.severity)
        elif args.command == "exposure":
            result = exposure_mode(args.a, args.b, args.stops)
        else:
            parser.error("choose a command, --mode with --input, or --self-test")
    except (ValueError, KeyError, TypeError, FileExistsError) as exc:
        emit_json({"tool": "colour_light_lab", "status": "FAIL", "error": str(exc)})
        return 2
    emit_json({"tool": "colour_light_lab", "status": "PASS", **result}, args.output, args.force)
    return 0


def json_from_stdin():
    import json
    return json.load(sys.stdin)


if __name__ == "__main__":
    sys.exit(main())

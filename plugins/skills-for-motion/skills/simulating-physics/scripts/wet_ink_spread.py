#!/usr/bin/env python3
"""Evolve a bounded 2D wet-ink concentration/wetness field for controllable bleed studies."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from _safe_output import emit_json_text


def finite(value, label):
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} must be finite")
    return number


def positive_integer(value, label):
    number = finite(value, label)
    if not number.is_integer() or number < 1:
        raise ValueError(f"{label} must be an integer >= 1")
    return int(number)


def field(value, label, shape=None):
    if not isinstance(value, list) or not value or not all(isinstance(row, list) and row for row in value):
        raise ValueError(f"{label} must be a non-empty rectangular 2D array")
    width = len(value[0])
    if any(len(row) != width for row in value):
        raise ValueError(f"{label} must be rectangular")
    parsed = [[finite(x, f"{label}[{r}][{c}]") for c, x in enumerate(row)] for r, row in enumerate(value)]
    if any(x < 0 for row in parsed for x in row):
        raise ValueError(f"{label} values must be non-negative")
    if shape is not None and (len(parsed), width) != shape:
        raise ValueError(f"{label} must match the ink field shape")
    return parsed


def zeros(height, width):
    return [[0.0 for _ in range(width)] for _ in range(height)]


def copy_grid(grid):
    return [row[:] for row in grid]


def total(grid):
    return sum(sum(row) for row in grid)


def diffuse_conservative(grid, mobility, coefficient, bias=(1.0, 1.0)):
    """Exchange material across each shared cell edge; bias weights row-direction and column-direction edges."""
    height, width = len(grid), len(grid[0])
    out = copy_grid(grid)
    for row in range(height):
        for column in range(width):
            for (dr, dc), weight in (((1, 0), bias[0]), ((0, 1), bias[1])):
                rr, cc = row + dr, column + dc
                if rr >= height or cc >= width:
                    continue
                edge_mobility = 0.5 * (mobility[row][column] + mobility[rr][cc])
                amount = coefficient * weight * edge_mobility * (grid[rr][cc] - grid[row][column])
                out[row][column] += amount
                out[rr][cc] -= amount
    return out


def edge_drift(mobile, wetness, coefficient, threshold, bias):
    """Upwind capillary drift of mobile pigment from wetter to less-wet cells that are still wet.

    Pigment moves down the wetness gradient but never into cells below the wetness threshold, so it
    accumulates at the drying rim of a wet region (edge darkening). Conservative and, with the
    substep limit used by simulate(), positivity-preserving.
    """
    height, width = len(mobile), len(mobile[0])
    out = copy_grid(mobile)
    for row in range(height):
        for column in range(width):
            for (dr, dc), weight in (((1, 0), bias[0]), ((0, 1), bias[1])):
                rr, cc = row + dr, column + dc
                if rr >= height or cc >= width:
                    continue
                wi, wj = wetness[row][column], wetness[rr][cc]
                if wi > wj and wj >= threshold:
                    amount = coefficient * weight * (wi - wj) * mobile[row][column]
                    out[row][column] -= amount
                    out[rr][cc] += amount
                elif wj > wi and wi >= threshold:
                    amount = coefficient * weight * (wj - wi) * mobile[rr][cc]
                    out[rr][cc] -= amount
                    out[row][column] += amount
    return out


def step(mobile_ink, fixed_ink, wetness, dt, dx, ink_diffusion, wet_diffusion, absorption, evaporation,
         bias=(1.0, 1.0), edge_flow=0.0, edge_threshold=0.1):
    scale = dt / (dx * dx)
    mobile = diffuse_conservative(mobile_ink, wetness, ink_diffusion * scale, bias)
    if edge_flow > 0:
        mobile = edge_drift(mobile, wetness, edge_flow * dt / dx, edge_threshold, bias)
    water_mobility = [[1.0 for _ in row] for row in wetness]
    water = diffuse_conservative(wetness, water_mobility, wet_diffusion * scale, bias)
    fixed = copy_grid(fixed_ink)
    for row in range(len(mobile)):
        for column in range(len(mobile[0])):
            deposited = min(max(0.0, mobile[row][column]), absorption * dt * max(0.0, mobile[row][column]))
            mobile[row][column] = max(0.0, mobile[row][column] - deposited)
            fixed[row][column] += deposited
            water[row][column] = max(0.0, water[row][column] * max(0.0, 1.0 - evaporation * dt))
    return mobile, fixed, water


def simulate(spec):
    mobile = field(spec.get("ink"), "ink")
    shape = (len(mobile), len(mobile[0]))
    wetness = field(spec.get("wetness"), "wetness", shape)
    fixed = field(spec.get("fixed_ink", zeros(*shape)), "fixed_ink", shape)
    dt = finite(spec.get("dt", 1 / 24), "dt")
    dx = finite(spec.get("cell_size", 1.0), "cell_size")
    steps = positive_integer(spec.get("steps", 1), "steps")
    ink_diffusion = finite(spec.get("ink_diffusion", 0.15), "ink_diffusion")
    wet_diffusion = finite(spec.get("wetness_diffusion", 0.1), "wetness_diffusion")
    absorption = finite(spec.get("absorption_rate", 0.05), "absorption_rate")
    evaporation = finite(spec.get("evaporation_rate", 0.02), "evaporation_rate")
    if dt <= 0 or dx <= 0 or min(ink_diffusion, wet_diffusion, absorption, evaporation) < 0:
        raise ValueError("dt/cell_size must be positive and rates non-negative")
    # vertical weights exchange between vertically adjacent cells (across rows);
    # horizontal weights exchange between horizontally adjacent cells (along a row).
    raw_bias = spec.get("fibre_bias", {"vertical": 1.0, "horizontal": 1.0})
    if not isinstance(raw_bias, dict) or set(raw_bias) - {"vertical", "horizontal"}:
        raise ValueError("fibre_bias must be an object with vertical and/or horizontal weights")
    bias = (finite(raw_bias.get("vertical", 1.0), "fibre_bias.vertical"),
            finite(raw_bias.get("horizontal", 1.0), "fibre_bias.horizontal"))
    if min(bias) <= 0:
        raise ValueError("fibre_bias weights must be positive")
    edge_flow = finite(spec.get("edge_flow", 0.0), "edge_flow")
    edge_threshold = finite(spec.get("edge_wetness_threshold", 0.1), "edge_wetness_threshold")
    if edge_flow < 0 or edge_threshold < 0:
        raise ValueError("edge_flow and edge_wetness_threshold must be non-negative")

    max_wetness = max(max(row) for row in wetness)
    diffusion_ratio = max(ink_diffusion * max_wetness, wet_diffusion) * max(bias) * dt / (dx * dx)
    drift_ratio = edge_flow * max_wetness * max(bias) * dt / dx
    reaction_ratio = max(absorption, evaporation) * dt
    internal_substeps = max(1, math.ceil(diffusion_ratio / 0.24), math.ceil(drift_ratio / 0.24),
                            math.ceil(reaction_ratio / 0.25))
    sub_dt = dt / internal_substeps
    initial_pigment = total(mobile) + total(fixed)
    include_snapshots = bool(spec.get("include_snapshots", True))
    snapshots = []
    states = [(0, 0.0, copy_grid(mobile), copy_grid(fixed))]
    for outer in range(steps):
        for _ in range(internal_substeps):
            mobile, fixed, wetness = step(
                mobile, fixed, wetness, sub_dt, dx,
                ink_diffusion, wet_diffusion, absorption, evaporation, bias,
                edge_flow, edge_threshold,
            )
        states.append((outer + 1, (outer + 1) * dt, copy_grid(mobile), copy_grid(fixed)))
        if include_snapshots:
            snapshots.append({
                "step": outer + 1,
                "time": (outer + 1) * dt,
                "mobile_ink": copy_grid(mobile),
                "fixed_ink": copy_grid(fixed),
                "wetness": copy_grid(wetness),
            })

    final_pigment = total(mobile) + total(fixed)
    return {
        "steps": steps,
        "dt": dt,
        "cell_size": dx,
        "fibre_bias": {"vertical": bias[0], "horizontal": bias[1]},
        "edge_flow": edge_flow,
        "edge_wetness_threshold": edge_threshold,
        "internal_substeps": internal_substeps,
        "snapshots": snapshots,
        "_frame_states": states,
        "final_mobile_ink": mobile,
        "final_fixed_ink": fixed,
        "final_wetness": wetness,
        "initial_total_pigment": initial_pigment,
        "final_total_pigment": final_pigment,
        "pigment_conservation_error": final_pigment - initial_pigment,
        "model_scope": "Engineering synthesis: conservative four-neighbour pigment diffusion modulated by wetness and paper-fibre bias, optional upwind capillary drift toward the drying rim of the wet region, pigment absorption into a fixed stain, wetness diffusion and evaporation.",
        "interpretation_boundary": "The source supports controllable wet-ink bleeding as a motion treatment, not this particular numerical model. Use this bounded model for painterly bleed studies, not as a calibrated porous-media or pigment-chemistry simulator.",
    }


def colour(value, label):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{label} must be [r,g,b]")
    rgb = [finite(x, label) for x in value]
    if any(x < 0 or x > 255 for x in rgb):
        raise ValueError(f"{label} channels must lie in 0..255")
    return rgb


def _replace(temp, target, attempts=6, delay=0.05):
    """os.replace, retried briefly on Windows, where a virus scanner or indexer can hold a file just written."""
    import os
    import time
    for attempt in range(attempts):
        try:
            os.replace(temp, target)
            return
        except PermissionError:
            if os.name != "nt" or attempt == attempts - 1:
                raise
            time.sleep(delay * (attempt + 1))


def write_frames(states, directory, prefix, render, force):
    """Render each pigment state as a paper/ink PNG frame; refuses to replace frames unless force."""
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Pillow is required for --frames-dir; install it or omit frame output") from exc
    import hashlib
    import os
    import tempfile
    render = render or {}
    if not isinstance(render, dict):
        raise ValueError("render must be an object")
    paper = colour(render.get("paper_rgb", [246, 241, 230]), "render.paper_rgb")
    ink = colour(render.get("ink_rgb", [22, 26, 44]), "render.ink_rgb")
    density_scale = finite(render.get("density_scale", 1.0), "render.density_scale")
    mobile_weight = finite(render.get("mobile_weight", 0.6), "render.mobile_weight")
    scale = finite(render.get("pixels_per_cell", 8), "render.pixels_per_cell")
    if density_scale <= 0 or mobile_weight < 0 or not scale.is_integer() or scale < 1:
        raise ValueError("render density_scale must be positive, mobile_weight non-negative, pixels_per_cell a positive integer")
    height, width = len(states[0][2]), len(states[0][2][0])
    out_w, out_h = int(width * scale), int(height * scale)
    if out_w > 8192 or out_h > 8192:
        raise ValueError("rendered frame would exceed 8192 pixels; lower pixels_per_cell")
    folder = Path(directory).expanduser().resolve()
    targets = [folder / f"{prefix}_{index:04d}.png" for index, *_ in states]
    existing = [str(path) for path in targets if path.exists()]
    if existing and not force:
        raise FileExistsError(f"{len(existing)} frame(s) already exist, e.g. {existing[0]}; pass --force to replace them")
    folder.mkdir(parents=True, exist_ok=True)
    rows = []
    for (index, time, mobile, fixed), target in zip(states, targets):
        pixels = []
        for r in range(height):
            for c in range(width):
                density = min(1.0, max(0.0, (fixed[r][c] + mobile_weight * mobile[r][c]) * density_scale))
                pixels.append(tuple(int(round(paper[k] + (ink[k] - paper[k]) * density)) for k in range(3)))
        image = Image.new("RGB", (width, height))
        image.putdata(pixels)
        if scale > 1:
            image = image.resize((out_w, out_h), Image.BILINEAR)
        handle, temp_name = tempfile.mkstemp(prefix=target.name + ".", suffix=".tmp", dir=folder)
        os.close(handle)
        try:
            image.save(temp_name, format="PNG")
            with Image.open(temp_name) as check:
                if check.size != (out_w, out_h):
                    raise RuntimeError(f"frame {target.name} decoded at {check.size}, expected {(out_w, out_h)}")
            _replace(temp_name, target)
        except Exception:
            Path(temp_name).unlink(missing_ok=True)
            raise
        rows.append({"step": index, "time": time, "path": str(target),
                     "sha256": hashlib.sha256(target.read_bytes()).hexdigest()})
    return {"directory": str(folder), "size": [out_w, out_h], "count": len(rows), "frames": rows}


def self_test():
    result = simulate({
        "ink": [[0,0,0], [0,1,0], [0,0,0]],
        "wetness": [[1,1,1], [1,1,1], [1,1,1]],
        "dt": 0.1,
        "steps": 4,
        "ink_diffusion": 0.5,
        "wetness_diffusion": 0.1,
        "absorption_rate": 0.2,
        "evaporation_rate": 0.1,
    })
    assert result["final_mobile_ink"][1][0] > 0
    assert result["final_fixed_ink"][1][1] > 0
    assert abs(result["pigment_conservation_error"]) < 1e-9
    assert result["final_wetness"][1][1] < 1
    # Fibre bias: stronger horizontal wicking (fibres running along the row) spreads the bleed further sideways.
    drop = [[0.0] * 9 for _ in range(9)]
    drop[4][4] = 1.0
    biased = simulate({"ink": drop, "wetness": [[1.0] * 9 for _ in range(9)], "dt": 0.1, "steps": 6,
                       "ink_diffusion": 0.4, "absorption_rate": 0.0, "evaporation_rate": 0.0,
                       "fibre_bias": {"vertical": 0.25, "horizontal": 1.0}, "include_snapshots": False})
    final = biased["final_mobile_ink"]
    assert final[4][6] > final[6][4] and abs(biased["pigment_conservation_error"]) < 1e-9
    # Edge flow: a wet disc whose wetness falls toward its rim collects pigment at the rim.
    size, centre = 15, 7
    disc_wet = [[0.0] * size for _ in range(size)]
    disc_ink = [[0.0] * size for _ in range(size)]
    for r in range(size):
        for c in range(size):
            radius = math.hypot(r - centre, c - centre)
            if radius <= 6:
                disc_wet[r][c] = 1.0 - 0.1 * radius
                disc_ink[r][c] = 0.1
    def rim_to_centre(edge_flow):
        run = simulate({"ink": disc_ink, "wetness": disc_wet, "dt": 0.1, "steps": 30,
                        "ink_diffusion": 0.05, "wetness_diffusion": 0.0, "absorption_rate": 0.02,
                        "evaporation_rate": 0.0, "edge_flow": edge_flow, "include_snapshots": False})
        assert abs(run["pigment_conservation_error"]) < 1e-9
        amount = [[run["final_mobile_ink"][r][c] + run["final_fixed_ink"][r][c] for c in range(size)] for r in range(size)]
        return amount[centre][centre + 6] / amount[centre][centre]
    assert rim_to_centre(2.0) > 1.5 * rim_to_centre(0.0)
    frames = "NOT RUN (Pillow absent)"
    try:
        import PIL  # noqa: F401
    except ImportError:
        pass
    else:
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            written = write_frames(biased["_frame_states"], folder, "ink", {"pixels_per_cell": 4}, False)
            assert written["count"] == 7 and written["size"] == [36, 36]
            try:
                write_frames(biased["_frame_states"], folder, "ink", {"pixels_per_cell": 4}, False)
            except FileExistsError:
                pass
            else:
                raise AssertionError("existing frames were replaced without force")
        frames = "PASS"
    return {"status": "PASS", "internal_substeps": result["internal_substeps"], "frame_output": frames}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON wet-ink simulation specification")
    parser.add_argument("--output", help="JSON result path; refuses to replace an existing file unless --force")
    parser.add_argument("--frames-dir", help="also write one paper/ink PNG per state (initial + each step); requires Pillow")
    parser.add_argument("--frame-prefix", default="wet_ink", help="frame filename prefix (default wet_ink)")
    parser.add_argument("--force", action="store_true", help="replace existing output file or frames")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        result = self_test()
    elif args.input:
        spec = json.loads(Path(args.input).read_text(encoding="utf-8"))
        result = simulate(spec)
        states = result.pop("_frame_states")
        if args.frames_dir:
            result["frames"] = write_frames(states, args.frames_dir, args.frame_prefix,
                                            spec.get("render"), args.force)
    else:
        parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    emit_json_text(text, args.output, args.input, args.force)


if __name__ == "__main__":
    main()

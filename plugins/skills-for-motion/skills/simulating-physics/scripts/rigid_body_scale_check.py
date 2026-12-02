#!/usr/bin/env python3
"""Compute gravity/size timescales and density cues, and rescale dimensional simulation parameters between scene scales."""
from __future__ import annotations
import argparse, json, math
from pathlib import Path
from _safe_output import emit_json_text

# Dimensions as exponents of (L)ength, (M)ass and (T)ime.
QUANTITIES = {
    "length": (1, 0, 0), "thickness": (1, 0, 0), "radius": (1, 0, 0), "cell_size": (1, 0, 0),
    "particle_spacing": (1, 0, 0), "collision_margin": (1, 0, 0), "support_radius": (1, 0, 0),
    "area": (2, 0, 0), "volume": (3, 0, 0),
    "time": (0, 0, 1), "timestep": (0, 0, 1), "duration": (0, 0, 1),
    "frequency": (0, 0, -1), "angular_velocity": (0, 0, -1), "rate_per_second": (0, 0, -1),
    "velocity": (1, 0, -1), "acceleration": (1, 0, -2), "gravity": (1, 0, -2),
    "mass": (0, 1, 0), "density": (-3, 1, 0), "moment_of_inertia": (2, 1, 0),
    "force": (1, 1, -2), "impulse": (1, 1, -1), "momentum": (1, 1, -1), "energy": (2, 1, -2),
    "spring_stiffness": (0, 1, -2), "damping_coefficient": (0, 1, -1),
    "youngs_modulus": (-1, 1, -2), "shear_modulus": (-1, 1, -2), "bulk_modulus": (-1, 1, -2),
    "pressure": (-1, 1, -2), "stress": (-1, 1, -2), "yield_stress": (-1, 1, -2),
    "dynamic_viscosity": (-1, 1, -1), "kinematic_viscosity": (2, 0, -1), "diffusivity": (2, 0, -1),
    "surface_tension": (0, 1, -2), "distance_compliance": (0, -1, 2),
    "poisson_ratio": (0, 0, 0), "restitution": (0, 0, 0), "friction_coefficient": (0, 0, 0),
    "strain": (0, 0, 0), "cfl": (0, 0, 0), "damping_ratio": (0, 0, 0),
}


def finite(value,label):
    try: number=float(value)
    except (TypeError,ValueError) as exc: raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(number): raise ValueError(f"{label} must be finite")
    return number


def analyse(spec):
    gravity=abs(finite(spec.get("gravity",9.81),"gravity")); height=finite(spec.get("reference_height"),"reference_height")
    size=finite(spec.get("object_size"),"object_size"); mass=finite(spec.get("mass"),"mass")
    if height<0 or size<=0 or mass<=0: raise ValueError("reference_height must be non-negative; object_size/mass positive")
    volume=spec.get("volume"); volume=None if volume is None else finite(volume,"volume")
    if volume is not None and volume<=0: raise ValueError("volume must be positive")
    fall=None if gravity==0 else math.sqrt(2*height/gravity)
    gravity_time=None if gravity==0 else math.sqrt(size/gravity)
    return {"gravity_magnitude":gravity,"reference_height":height,"object_size":size,"mass":mass,
            "free_fall_time_from_rest":fall,"characteristic_sqrt_length_over_gravity_time":gravity_time,
            "mass_per_size_cubed_proxy":mass/(size**3),"density":None if volume is None else mass/volume,
            "interpretation_boundary":"mass/object_size^3 is only a scale proxy unless object_size^3 is the actual volume. Zero gravity is valid but has no gravity-derived fall timescale."}


def dimension_of(name, entry):
    if "dimension" in entry:
        dims = entry["dimension"]
        if not isinstance(dims, dict) or set(dims) - {"L", "M", "T"}:
            raise ValueError(f"{name}.dimension must be an object with L, M and/or T exponents")
        return tuple(finite(dims.get(axis, 0), f"{name}.dimension.{axis}") for axis in ("L", "M", "T"))
    quantity = str(entry.get("quantity", name))
    if quantity not in QUANTITIES:
        raise ValueError(f"{name}: unknown quantity {quantity!r}; give quantity from {sorted(QUANTITIES)} or an explicit dimension")
    return QUANTITIES[quantity]


def rescale(spec):
    """Scale dimensional parameters when a scene changes length/mass/time scale, instead of multiplying every number alike."""
    if not isinstance(spec, dict):
        raise ValueError("rescale must be an object")
    s = finite(spec.get("length_factor"), "rescale.length_factor")
    if s <= 0:
        raise ValueError("rescale.length_factor must be positive")
    mass_policy = str(spec.get("mass_policy", "preserve_density"))
    if mass_policy == "preserve_density":
        m = s ** 3
    elif mass_policy == "explicit":
        m = finite(spec.get("mass_factor"), "rescale.mass_factor")
        if m <= 0:
            raise ValueError("rescale.mass_factor must be positive")
    else:
        raise ValueError("rescale.mass_policy must be preserve_density or explicit")
    time_policy = str(spec.get("time_policy", "froude"))
    if time_policy == "froude":
        t = math.sqrt(s)
    elif time_policy == "same_time":
        t = 1.0
    elif time_policy == "explicit":
        t = finite(spec.get("time_factor"), "rescale.time_factor")
        if t <= 0:
            raise ValueError("rescale.time_factor must be positive")
    else:
        raise ValueError("rescale.time_policy must be froude, same_time or explicit")
    parameters = spec.get("parameters", {})
    if not isinstance(parameters, dict):
        raise ValueError("rescale.parameters must be an object")
    rows = {}
    for name, entry in parameters.items():
        if not isinstance(entry, dict):
            raise ValueError(f"parameter {name} must be an object with value and quantity or dimension")
        value = finite(entry.get("value"), f"{name}.value")
        a, b, c = dimension_of(name, entry)
        factor = (s ** a) * (m ** b) * (t ** c)
        rows[name] = {"value": value, "dimension": {"L": a, "M": b, "T": c},
                      "factor": factor, "rescaled_value": value * factor,
                      "dimensionless": a == 0 and b == 0 and c == 0}
    return {
        "length_factor": s, "mass_factor": m, "time_factor": t,
        "mass_policy": mass_policy, "time_policy": time_policy,
        "gravity_factor_for_same_look": s / (t * t),
        "parameters": rows,
        "notes": [
            "froude keeps gravity unchanged and stretches event time by sqrt(length_factor), so a scaled-up scene moves with the same apparent weight but takes longer",
            "same_time keeps durations fixed; gravity and accelerations must then scale by length_factor to preserve the look",
            "dimensionless parameters (Poisson ratio, restitution, friction, CFL, damping ratio) do not change with scale",
            "numerical settings tied to resolution (substeps, iterations) are not dimensional; recheck them with the solver after rescaling",
        ],
    }


def run(spec):
    result = {}
    if any(key in spec for key in ("reference_height", "object_size", "mass")):
        result["scale_check"] = analyse(spec)
    if "rescale" in spec:
        result["rescale"] = rescale(spec["rescale"])
    if not result:
        raise ValueError("supply reference_height/object_size/mass for a scale check and/or a rescale object")
    if set(result) == {"scale_check"}:
        return result["scale_check"]
    return result


def self_test():
    result=analyse({"gravity":9.81,"reference_height":2,"object_size":.2,"mass":1,"volume":.001})
    assert abs(result["density"]-1000)<1e-9 and result["free_fall_time_from_rest"]>0
    zero=analyse({"gravity":0,"reference_height":2,"object_size":.2,"mass":1}); assert zero["free_fall_time_from_rest"] is None
    # Rebuilding a 1 m prop at 10 cm, keeping gravity: lengths x0.1, density unchanged, Froude time x sqrt(0.1).
    scaled = rescale({"length_factor": 0.1, "parameters": {
        "collision_margin": {"value": 0.01, "quantity": "collision_margin"},
        "youngs_modulus": {"value": 1e6, "quantity": "youngs_modulus"},
        "density": {"value": 500, "quantity": "density"},
        "poisson_ratio": {"value": 0.3, "quantity": "poisson_ratio"},
        "gravity": {"value": 9.81, "quantity": "gravity"},
        "custom": {"value": 2.0, "dimension": {"L": 2, "T": -1}}}})
    p = scaled["parameters"]
    assert abs(p["collision_margin"]["rescaled_value"] - 0.001) < 1e-15
    assert abs(p["density"]["rescaled_value"] - 500) < 1e-9
    assert abs(p["poisson_ratio"]["rescaled_value"] - 0.3) < 1e-15 and p["poisson_ratio"]["dimensionless"]
    assert abs(p["gravity"]["rescaled_value"] - 9.81) < 1e-9
    assert abs(p["youngs_modulus"]["rescaled_value"] - 1e5) < 1e-6
    assert abs(scaled["time_factor"] - math.sqrt(0.1)) < 1e-15
    assert abs(p["custom"]["rescaled_value"] - 2.0 * 0.01 / math.sqrt(0.1)) < 1e-12
    same = rescale({"length_factor": 0.1, "time_policy": "same_time"})
    assert abs(same["gravity_factor_for_same_look"] - 0.1) < 1e-15
    return {"status":"PASS","froude_time_factor":scaled["time_factor"]}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",nargs="?",help="JSON scale-check and/or rescale specification")
    parser.add_argument("--output",help="JSON result path; refuses to replace an existing file unless --force")
    parser.add_argument("--force",action="store_true",help="replace an existing output file")
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args(); result=self_test() if args.self_test else run(json.loads(Path(args.input).read_text(encoding="utf-8"))) if args.input else parser.error("input required unless --self-test")
    emit_json_text(json.dumps(result,indent=2,sort_keys=True)+"\n",args.output,args.input,args.force)


if __name__=="__main__": main()

#!/usr/bin/env python3
"""Run optional LPIPS or DISTS image comparison with explicit dependency and input semantics."""
from __future__ import annotations

import argparse
import importlib.metadata
import importlib.util
import json
from pathlib import Path


def available(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def dependency_report(metric: str) -> dict:
    modules = ["PIL", "torch", "lpips" if metric == "lpips" else "DISTS_pytorch"]
    return {name: available(name) for name in modules}


def package_version(name: str) -> str | None:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return None


def load_rgb_tensor(path: Path):
    from PIL import Image
    import torch
    with Image.open(path) as image:
        rgb = image.convert("RGB")
        width, height = rgb.size
        values = list(rgb.getdata())
    tensor = torch.tensor(values, dtype=torch.float32).view(height, width, 3)
    tensor = tensor.permute(2, 0, 1).unsqueeze(0) / 255.0
    return tensor, (width, height)

def analyse(args: argparse.Namespace) -> dict:
    if args.metric not in {"lpips", "dists"}:
        raise ValueError("metric must be lpips or dists")
    reference, candidate = Path(args.reference), Path(args.candidate)
    if not reference.is_file() or not candidate.is_file():
        raise ValueError("reference and candidate must be existing image files")
    dependencies = dependency_report(args.metric)
    missing = [name for name, present in dependencies.items() if not present]
    if missing:
        return {"status": "NOT RUN", "operation": "image-similarity", "metric": args.metric,
                "reference": str(reference.resolve()), "candidate": str(candidate.resolve()),
                "dependencies": dependencies, "missing_dependencies": missing,
                "interpretation": "The requested learned metric was not executed because its real optional dependencies are unavailable."}
    a, size_a = load_rgb_tensor(reference)
    b, size_b = load_rgb_tensor(candidate)
    if size_a != size_b:
        raise ValueError(f"image dimensions differ: {size_a} vs {size_b}; align/resize explicitly before comparison")
    if args.metric == "lpips":
        import lpips
        if args.net not in {"alex", "vgg", "squeeze"}:
            raise ValueError("LPIPS net must be alex, vgg or squeeze")
        model = lpips.LPIPS(net=args.net)
        value = float(model(a * 2.0 - 1.0, b * 2.0 - 1.0).item())
        implementation = {"package": "lpips", "version": package_version("lpips"),
                          "net": args.net, "input_range": "[-1,1] RGB NCHW"}
    else:
        from DISTS_pytorch import DISTS
        model = DISTS()
        value = float(model(a, b).item())
        implementation = {"package": "DISTS-pytorch", "version": package_version("DISTS-pytorch"),
                          "input_range": "[0,1] RGB NCHW"}
    return {"status": "PASS", "operation": "image-similarity", "metric": args.metric,
            "distance": value, "reference": str(reference.resolve()), "candidate": str(candidate.resolve()),
            "size": list(size_a), "implementation": implementation,
            "interpretation": "Lower distance means more similar under this implementation; semantic fidelity still requires task-specific checks."}


def self_test() -> dict:
    lpips_deps = dependency_report("lpips")
    dists_deps = dependency_report("dists")
    checks = {"lpips_dependency_keys": set(lpips_deps) == {"PIL", "torch", "lpips"},
              "dists_dependency_keys": set(dists_deps) == {"PIL", "torch", "DISTS_pytorch"}}
    optional = {"lpips": "AVAILABLE" if all(lpips_deps.values()) else "NOT RUN",
                "dists": "AVAILABLE" if all(dists_deps.values()) else "NOT RUN"}
    return {"status": "PASS" if all(checks.values()) else "FAIL", "operation": "self-test",
            "checks": checks, "optional_execution": optional}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metric", choices=["lpips", "dists"])
    parser.add_argument("--reference")
    parser.add_argument("--candidate")
    parser.add_argument("--net", default="alex", help="LPIPS backbone: alex, vgg or squeeze")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    try:
        if args.self_test:
            result = self_test()
        else:
            if not args.metric or not args.reference or not args.candidate:
                parser.error("--metric, --reference and --candidate are required unless --self-test is used")
            result = analyse(args)
        rendered = json.dumps(result, indent=2, sort_keys=True) + "\n"
        if args.output:
            output = Path(args.output)
            if output.exists() and not args.force:
                raise ValueError(f"output exists; use --force to replace: {output}")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(rendered, encoding="utf-8")
        print(rendered, end="")
        return 0 if result.get("status") in {"PASS", "NOT RUN"} else 1
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "FAIL", "operation": "image-similarity", "error": str(exc)},
                         indent=2, sort_keys=True))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

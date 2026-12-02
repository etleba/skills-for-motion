#!/usr/bin/env python3
"""Audit persistent 3D tracks with explicit lifetimes and correct uneven-sample kinematics."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

from _safe_output import emit_json_text
from _schema_check import require_valid


def finite(value, label):
    try:
        out = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric") from exc
    if not math.isfinite(out):
        raise ValueError(f"{label} must be finite")
    return out


def integer(value, label):
    number = finite(value, label)
    if not number.is_integer():
        raise ValueError(f"{label} must be an integer frame")
    return int(number)

def vec3(value, label):
    if not isinstance(value, list) or len(value) != 3:
        raise ValueError(f"{label} must be [x,y,z]")
    return [finite(x, label) for x in value]


def sub(a, b): return [x - y for x, y in zip(a, b)]
def magnitude(v): return math.sqrt(sum(x * x for x in v))


def parse(spec):
    fps = finite(spec.get("fps", 24), "fps")
    frame_start = integer(spec["frame_start"], "frame_start")
    frame_end = integer(spec["frame_end"], "frame_end")
    if fps <= 0 or frame_end < frame_start:
        raise ValueError("fps and frame range are invalid")
    raw_tracks = spec.get("tracks")
    if not isinstance(raw_tracks, dict) or not raw_tracks:
        raise ValueError("tracks must be a non-empty object")
    track_ranges = spec.get("track_ranges", {})
    if not isinstance(track_ranges, dict):
        raise ValueError("track_ranges must be an object")
    parsed = {}
    for track_id, samples in raw_tracks.items():
        if not isinstance(track_id, str) or not track_id or not isinstance(samples, list) or not samples:
            raise ValueError("track ids and sample arrays must be non-empty")
        seen = set()
        rows = []
        for i, sample in enumerate(samples):
            frame = integer(sample["frame"], f"{track_id}[{i}].frame")
            if frame in seen:
                raise ValueError(f"{track_id}: duplicate frame {frame}")
            if frame < frame_start or frame > frame_end:
                raise ValueError(f"{track_id}: frame {frame} outside global range")
            seen.add(frame)
            rows.append((frame, vec3(sample["position"], f"{track_id}[{i}].position")))
        parsed[track_id] = sorted(rows)
    return fps, frame_start, frame_end, parsed, track_ranges


def expected_range(track_id, samples, global_start, global_end, ranges):
    declared = ranges.get(track_id)
    if declared is None:
        return global_start, global_end
    if not isinstance(declared, list) or len(declared) != 2:
        raise ValueError(f"track_ranges.{track_id} must be [start,end]")
    start = integer(declared[0], f"track_ranges.{track_id}[0]")
    end = integer(declared[1], f"track_ranges.{track_id}[1]")
    if start < global_start or end > global_end or end < start:
        raise ValueError(f"track_ranges.{track_id} is outside the global interval")
    if samples[0][0] < start or samples[-1][0] > end:
        raise ValueError(f"{track_id}: samples fall outside declared active range")
    return start, end


def kinematics(samples, fps):
    velocity_rows = []
    for (f0, p0), (f1, p1) in zip(samples, samples[1:]):
        dt = (f1 - f0) / fps
        velocity = [(p1[i] - p0[i]) / dt for i in range(3)]
        velocity_rows.append({"mid_frame": (f0 + f1) / 2.0,
                              "from_frame": f0, "to_frame": f1,
                              "velocity": velocity, "speed": magnitude(velocity)})
    acceleration_rows = []
    for left, right in zip(velocity_rows, velocity_rows[1:]):
        dt = (right["mid_frame"] - left["mid_frame"]) / fps
        acceleration = [(right["velocity"][i] - left["velocity"][i]) / dt for i in range(3)]
        acceleration_rows.append({"at_frame": (left["mid_frame"] + right["mid_frame"]) / 2.0,
                                  "acceleration": acceleration,
                                  "magnitude": magnitude(acceleration)})
    return velocity_rows, acceleration_rows


def audit(spec):
    require_valid(spec, "dynamic-scene-track-audit.schema.json")
    fps, global_start, global_end, tracks, ranges = parse(spec)
    jump_threshold = finite(spec.get("jump_threshold", float("inf")), "jump_threshold")
    if jump_threshold < 0:
        raise ValueError("jump_threshold must be non-negative")
    output = {}
    jumps = []
    for track_id, samples in tracks.items():
        start, end = expected_range(track_id, samples, global_start, global_end, ranges)
        expected_frames = set(range(start, end + 1))
        observed_frames = {frame for frame, _ in samples}
        missing = sorted(expected_frames - observed_frames)
        velocities, accelerations = kinematics(samples, fps)
        for (f0, p0), (f1, p1) in zip(samples, samples[1:]):
            distance = math.dist(p0, p1)
            if distance > jump_threshold:
                jumps.append({"track": track_id, "from_frame": f0, "to_frame": f1,
                              "distance": distance})
        output[track_id] = {
            "active_range": [start, end],
            "sample_count": len(samples),
            "coverage_fraction": len(observed_frames & expected_frames) / len(expected_frames),
            "missing_frames": missing,
            "internal_gaps": [[a + 1, b - 1] for a, b in zip(sorted(observed_frames), sorted(observed_frames)[1:]) if b - a > 1],
            "max_speed": max((row["speed"] for row in velocities), default=0.0),
            "max_acceleration": max((row["magnitude"] for row in accelerations), default=0.0),
            "velocities": velocities,
            "accelerations": accelerations,
        }
    camera_track = spec.get("camera_track")
    camera_relative = {}
    if camera_track is not None:
        camera_track = str(camera_track)
        if camera_track not in tracks:
            raise ValueError("camera_track must name one of the supplied tracks")
        camera_positions = dict(tracks[camera_track])
        for track_id, samples in tracks.items():
            if track_id == camera_track:
                continue
            relative = [(frame, sub(point, camera_positions[frame]))
                        for frame, point in samples if frame in camera_positions]
            world_length = sum(math.dist(a[1], b[1]) for a, b in zip(samples, samples[1:]))
            relative_length = sum(math.dist(a[1], b[1]) for a, b in zip(relative, relative[1:]))
            camera_relative[track_id] = {
                "shared_samples": len(relative),
                "world_path_length": world_length,
                "camera_relative_path_length": relative_length,
            }
    return {
        "frame_range": [global_start, global_end],
        "tracks": output,
        "jumps": jumps,
        "camera_track": camera_track,
        "camera_relative": camera_relative,
        "interpretation_boundary": "Coverage and kinematics are geometric diagnostics. Smooth tracks can still swap semantic identity, and camera-relative path comparison does not by itself prove camera/object disentanglement."
    }


def self_test():
    result = audit({"fps": 10, "frame_start": 0, "frame_end": 6,
                    "track_ranges": {"short": [2, 4]}, "jump_threshold": 2,
                    "tracks": {
                        "camera": [{"frame": i, "position": [i, 0, 0]} for i in range(7)],
                        "object": [{"frame": i, "position": [i + 2, 0, 0]} for i in range(7)],
                        "short": [{"frame": i, "position": [0, i, 0]} for i in range(2, 5)],
                    }, "camera_track": "camera"})
    assert result["tracks"]["short"]["coverage_fraction"] == 1.0
    assert abs(result["tracks"]["object"]["max_acceleration"]) < 1e-12
    assert result["camera_relative"]["object"]["camera_relative_path_length"] == 0.0
    return {"status": "PASS", "short_coverage": result["tracks"]["short"]["coverage_fraction"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", nargs="?", help="JSON track specification")
    parser.add_argument("--output")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    result = self_test() if args.self_test else audit(
        json.loads(Path(args.input).read_text(encoding="utf-8"))
    ) if args.input else parser.error("input required unless --self-test")
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    emit_json_text(text, args.output, args.input, args.force)


if __name__ == "__main__":
    main()

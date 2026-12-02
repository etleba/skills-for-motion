# Immersive and Virtual Production Direction

Use this reference when the art direction depends on tracked camera/viewer position, physical display geometry, in-camera VFX, LED volumes, projection surfaces, spatial audio, or a world whose appearance changes with the real viewing site.

## Direct the embodied frame

Define camera/audience freedom, physical scale, stable orientation cues, field of view, parallax, depth, stereoscopy where relevant, and how events can attract attention outside a fixed central frame.

A viewer may choose gaze. Use spatial composition, light, sound, motion, landmarks, occlusion, and event timing rather than assuming a single 16:9 composition remains authoritative.

Keep strong camera/self-motion cues intentional and provide a reduced or more stable route when the experience requires it.

## Couple physical and virtual conditions

Record the measured/declared physical context and the virtual context in compatible units and coordinate assumptions. Coordinate tracked frustum, display/surface geometry, content resolution, latency, colour/light calibration, real/virtual lighting, and the seam where practical and rendered elements meet.

Separate what must be final in-camera from what can be repaired in post. A desktop previs can answer composition questions but cannot prove real scale, tracking, moiré, colour, comfort, or edge-view behaviour.

## Prototype representative seams and views

Choose views that can falsify the direction: hero camera, edge view, close parallax, occluded view, low-light or high-contrast condition, tracking degradation, and fallback tier as relevant.

For each view ask:
- does scale and horizon remain believable?
- does physical/virtual light agree enough for the intended treatment?
- do seams, display edges, scan/moiré, or frustum limits become visible?
- does the focal event still read outside the hero position?
- does latency or degraded performance change the motion character or interaction?

Use `assets/immersive-virtual-production-review.schema.json` for the review contract. Use `scripts/venue_context_matrix.py` only to check that the declared representative conditions were actually marked reviewed. It does not inspect coordinates, calibration, latency, or visual quality.

## Recovery and tiering

Define a target treatment and at least the fallback needed for known performance/tracking failure where that branch exists. State which perceptual function must survive the downgrade: orientation, identity, hierarchy, continuity, or interaction feedback.

If the fallback changes the creative premise rather than merely implementation, treat it as another direction and review it accordingly.

Stop when representative physical/view conditions and failure/fallback states have been reviewed at the fidelity available, and remaining unknowns are explicit rather than hidden behind desktop approval.

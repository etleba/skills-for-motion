# Production Feasibility and Context

Use this reference when a direction must survive real assets, renderer/runtime limits, delivery surfaces, accessibility conditions, budget, or permitted asset use.

## Capture the conditions that can change the concept

Identify only production facts that can alter the visible or temporal result:

- duration, aspect ratio, resolution, frame/time base, crop and delivery size;
- renderer/runtime and supported motion, type, colour, alpha, audio, and interaction features;
- source asset resolution, editability, geometry, rights/use restrictions, and missing dependencies;
- performance, memory, render, network, or encoded-size constraints;
- localisation and actual content extremes;
- reduced-motion, sensory, input, or environment conditions that require an alternate path;
- physical venue, display, camera, tracking, or calibration constraints when relevant.

Separate concept-shaping constraints from implementation details. Do not weaken the visual thesis because a preferred technique is expensive until a cheaper way to preserve the same perceptual function has been tested.

## Prove the risky mechanism

Build the smallest representative feasibility proof for the mechanism most likely to fail. A tiny proxy is insufficient when the risk appears only at real scale, content density, camera distance, render quality, or playback load.

Test the difficult condition and the actual downstream treatment. Record which result is observed and which remains assumed.

Retain at least one lower-cost or lower-complexity implementation when it can preserve the required perception. Compare implementations in the actual composite or sequence, not in isolation.
## Build ability and environment scenarios from actual mismatches

When access or context can change the direction, describe the mismatch rather than a demographic category. Include permanent, temporary, and situational forms where they produce different design requirements.

Examples include a silent venue, occupied hand, interrupted reading, enlarged text, unavailable haptics, movement sensitivity, glare, small display, low bandwidth, or an input mode that cannot perform a drag.

For each relevant mismatch:

1. state what meaning or action the current treatment depends on;
2. build the alternate or reduced treatment that preserves that outcome;
3. test it under the relevant physical, sensory, attentional, and content conditions;
4. verify that fallback state, focus, labels, and completion remain understandable.

Do not infer that a static alternative is equivalent merely because it contains the same nouns. Preserve state, hierarchy, and actionable consequence.

## Treat asset-use constraints as production facts

For fonts, marks, footage, audio, likenesses, generated media, and other third-party material, distinguish inspiration from an asset intended for delivery. If actual usage rights or restrictions are unresolved, substitute an authorised asset or keep that delivery branch blocked.

Use `scripts/reference_ledger.py` when a finite set of project-facing source assets needs mechanical checking for source locator, intended use, declared rights status, or delivery compatibility. That ledger covers the references and assets the project actually uses, with their intended use and rights status; mechanism research that only inspired the work stays out of it.

Credits or attribution that must appear in the delivered work are part of the production constraint.

## Map service truth before animating it

When a visible sequence represents actions across several services or systems, use `references/subject-research-and-language.md` to align user-visible stages with underlying actions, delays, unknowns, failures, and recoveries. Do not animate inferred backend success or make a decorative progress state look determinate.
## Allocate quality by identity and salience

When schedule or compute is constrained, spend fidelity where it carries recognition, meaning, difficult deformation, or a focal event. Simplify low-salience regions by reuse, caching, baking, modular construction, procedural generation, or lower-detail representations only after checking that the governing cues survive.

Do not reduce every quality dimension evenly. A strong direction often depends on a few expensive relationships and many inexpensive supporting ones.

## Review in the real surface

Inspect the work in the context where it will appear: feed, UI, broadcast, encoded media, installation, headset, stage, or tracked camera environment. Include surrounding content, repetition frequency, user control, ambient conditions, crop/aspect variants, and audio availability where material.

Revalidate after format adaptation. A correct master can fail after crop, scale, colour transformation, compression, loading, or host rendering.

Use `scripts/art_direction_builder.py` when the decision benefits from an actual territory board, style-frame contact sheet, or hierarchy stress sheet. Inspect the produced image rather than treating successful execution as visual approval.

## Stop condition

Production feasibility is sufficient when the defining mechanism has been exercised under its representative failure condition, required alternates retain the intended communication, asset restrictions are compatible with the chosen delivery, and the selected implementation can be handed off without relying on an untested hero-case assumption.
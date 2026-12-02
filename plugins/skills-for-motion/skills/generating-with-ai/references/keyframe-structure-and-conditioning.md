# Keyframe Structure and Conditioning

Use this reference when start/end states, intermediate events, pose/depth tracks or reference images must give a generator explicit temporal structure.

## Anchor meaningful state changes

Choose anchors from the motion, not from equal spacing by habit. Useful anchors include:
- start and final required states;
- contacts, releases, impacts or direction changes;
- pose or expression changes that carry performance;
- object-count or topology changes;
- camera pivots, occlusion reveals or important identity views;
- text/state changes that must be exact;
- loop seam states;
- the first point where an unconstrained generation tends to drift.

`scripts/keyframe_anchor_planner.py` can rank authored change/risk scores while enforcing temporal separation. It proposes anchors; it does not decide their narrative importance. Give each frame you might anchor a non-negative score for `motion_change`, `semantic_change`, `identity_risk` and `camera_change` (0 for none, all on one scale, because the planner adds them as a weighted sum and the input's `weights` object defaults each to 1), and raise `identity_risk` at the drift points listed above. `--min-gap` (default 1) is the fewest frames allowed between any two chosen anchors, the first and last frame included, so set it to the shortest span over which two anchors would not overconstrain the generator, and `--max-anchors` (default 8) caps the total with the endpoints counted, so start low and raise it only when an inspected span between anchors fails.
## Declare what each anchor owns

For each key state record:
- frame/time on the generation timebase;
- reference or authored state;
- the properties it constrains;
- invariants that must match previous/next anchors;
- properties allowed or required to change;
- camera relationship;
- confidence or flexibility only when the production actually uses it.

A composition reference should not silently become identity authority. A pose reference should not overwrite the target costume/material. Separate roles when one image contains useful and unwanted signals.

## Use the right conditioning channel

Start/end images define broad appearance or state boundaries. Intermediate keyframes constrain non-monotonic events. Pose/skeleton can constrain body configuration; depth/normals/segmentation can constrain spatial structure; point or object tracks can constrain trajectories; camera paths can constrain viewpoint.

Use the minimum control set that protects the important relationship. More controls can conflict or overconstrain the generator.

Choose authorship mode deliberately. Use anchor-first generation when storytelling states, contacts, text, composition or end conditions are hard requirements. Use sequential/continuation generation when discovering evolving motion is more important than predetermined poses, while watching accumulated identity/shape/timing drift. Use a hybrid when the motion should evolve freely between a few non-negotiable states. Do not regenerate changing detail in held regions merely to create activity; preserve intentional holds or reusable static parts when the beat does not require new motion. Give new generated detail to the part that performs the action: when the beat is carried by one part (a mouth, a hand, a prop), regenerate or draw only that part through a mask or layer and reuse the rest from a held frame, and when face, mouth and body change on different beats give each its own mask so one can change while the others hold. Decide how many frames each state is held rather than leaving it to the generator. Step through the result frame by frame: a held or swapped part must stay in register with the rest (no jump in position, size or lighting at the swap) and each change must land on the beat that needs it. If a swap jumps, regenerate that part from the held frame with its position locked; if the beat feels dead, add a state at that beat rather than everywhere.

## Inspect the intervals between anchors

Passing keyframes do not prove the generated path between them. Review the whole transition for:
- identity or material drift;
- geometry collapse or object duplication;
- wrong interpolation of a required contact;
- camera detours;
- temporal reversal or acceleration that changes the action;
- text/glyph mutation;
- abrupt control handoff near an anchor.

If failure occurs between anchors, add or move an anchor near the first divergence, narrow the generated range, or introduce the specific spatial control that is missing. Do not add anchors everywhere without knowing which variable they are stabilising.

`scripts/keyframe_consistency.py` compares caller-declared invariant attributes at authored anchors. It cannot inspect unrepresented pixels or infer whether an invariant should exist.

## Character and performance handoff

For generated people/characters, preserve phrase intention, stressed speech anchors, gaze, contacts, weight transfer and deliberate asymmetry. AI can identify generated drift against those relationships; Character owns coarticulation, contact-preserving retargeting and event-sensitive cleanup when editable performance work is required. Hand articulation over when the mouth changes pose for every detected sound or the jaw and lips ignore phrase stress, so the shape of each word is lost; hand retargeting over when a planted hand or foot slides after proportions or root motion change; hand cleanup over when smoothing would flatten a deliberate accent, asymmetry or timing beat. When editable work is not required, keep those anchors fixed and regenerate only the span that failed.

## Editorial and loop handoff

Tie anchors to stable shot/event ownership, not only absolute frame numbers. After an editorial reconform, remap affected generated ranges against the exact cut/version and regenerate or revalidate boundaries that moved. For loops, check the generated path near both ends rather than copying frame zero to the last frame and assuming the approach is continuous.
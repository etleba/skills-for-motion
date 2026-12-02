# Transitions, reveals and morphs

> **Load when:** designing how one state becomes another: a morph, a wipe, an iris, a draw-on, a shared-element move, a match cut, a trail or a displacement; deciding which mechanism a transition needs; checking midpoints, arrival and reversal.

## Contents
- Choose the relationship first
- Pair the elements
- Build the morph
- Control the intermediate states
- Reveals
- Other mechanisms
- Arrival and reversal
- Failure signatures
- Completion checks

## Choose the relationship first

A transition either preserves attention, redirects it or deliberately breaks it; it should never exist only to conceal a cut. Decide which relationship it expresses, then pick the mechanism that carries it:

| Relationship | Mechanism that fits |
|---|---|
| identity kept, position changes | shared-axis move or shared-element transition |
| identity kept, form changes | morph with correspondence |
| one entity replaced by another | crossfade, cut, or substitution on a shared anchor |
| hidden content appears | mask, wipe, iris, draw-on |
| layout changes | move with preserved anchors (baseline, column, centre, source region) |
| scale or context changes | camera move or scale handoff |
| deliberate discontinuity | cut |

Choose a transition by the property it preserves or changes: shape, position, colour or value, transformation, masking, camera passage, action, accumulation, typographic substitution or a change of medium. A transition picked because the library offers it, or a different family for every scene, has no attention logic. A transition can break several properties if at least one strong continuity anchor remains: position, shape, colour, texture, movement vector, semantic identity, typographic alignment or a sound-implied beat.

Test the change itself when it matters: does the viewer notice it and relate it to the prior state? Compare a cut, an animated correspondence and a non-motion cue. Preserve identity where the same thing changed and signal replacement where it did not. Change blindness is real; a swap at the moment of a cut goes unseen.

## Pair the elements

Name the pairs before interpolating anything. `python scripts/transition_correspondence.py pairs.json` takes two states (`source` and `target` lists of elements, each with `id`, an outline as `d`, `points` or `box`, and optional `role`, `fill`, `text`, `parent`), an optional explicit `mapping` and checks it against `assets/transition-pairs.schema.json`. It pairs by explicit mapping first (one source to several targets is a split, several to one a merge), then equal ids, then an optimal assignment on a cost made of centroid distance, area change, shape difference (circularity, solidity, aspect, holes), role and fill; pairs costlier than `--max-cost` stay unmatched and enter or leave. Each pair reports which identity carriers persist (position, shape, colour, label), whether a geometry morph is valid (corner counts, midpoint self-intersections) and a mechanism: hold, move, morph, crossfade or staged replacement. It also flags a role change (the meaning changes with the shape), a child whose parent maps elsewhere, and split or merge area ratios outside 0.6 to 1.6.

The assignment is a proposal from geometry. Whether two things are the same object is a design decision: put it in `mapping`. A transition between states described only as named states and edges is a different question (are the endpoints known); the tool accepts that old form but labels it a reference check, not a correspondence.

## Build the morph

A morph needs purposeful correspondence between source and destination parts, so important contours, holes, landmarks and identity stay readable through intermediate states. Equal point counts do not give correspondence, and two outlines may need a staged topology change instead of a continuous one.

1. **Check compatibility**: `python scripts/svg_path_morph.py compat --source "d:M5 0 L10 10 L0 10 Z" --target svg:icons.svg#round --points 64`. Sources are `d:` path data, `points:x,y;x,y;...` or `svg:file.svg#id` (ancestor transforms applied). It reports subpath count (unmatched subpaths mean a topology change), closure (an open path cannot become a closed one), winding on screen (opposite windings are reversed by the alignment so the morph does not turn inside out), the area ratio, corner counts and whether landmark matching was possible, start-point displacement, and what happens at 25, 50 and 75 per cent: self-intersections and collapse below a quarter of the smaller end area.
2. **Read the recommendation**: morph, morph with landmarks, stage it (move and scale first, then change shape), stage the topology change (grow or remove the extra subpaths separately), or another transition.
3. **Align**: `svg_path_morph.py align` returns equal-count point sets and path data. With the same number of corners on both outlines each corner maps to a corner and the spans between are resampled with matching counts (landmark mode, `--corner-degrees` sets what counts as a corner, `--no-landmarks` turns it off). Otherwise both outlines are resampled by arc length with their own corners kept as samples, and the target is rotated and reversed to the best start point. Landmarks keep a corner a corner; if the counts differ, corners slide along the other outline.
4. **View it**: `svg_path_morph.py render --source ... --target ... --frames 12 --ease ease-in-out --out-dir frames --size 480x360 --svg-out morph.svg` writes frames, a labelled contact sheet and a SMIL SVG whose base path is the final state, so a host that does not animate shows the arrival. The SVG takes a named or `cubic-bezier(...)` easing only: `steps(n)` is refused, and control points outside 0 to 1 (an overshoot such as `out-back`) are reported, because SMIL keySplines must stay in that range. `check` gives the same per-frame area, self-intersection and orientation metrics without images.
5. **Separate move from shape** when the silhouette suffers: `--ease` drives position and size, `--shape-ease` the size-normalised shape change. Time deformation and translation separately when doing both at once would destroy the form.
6. **Custom point lists**: `python scripts/vector_path_resampler.py spec.json` resamples two polylines or outlines to the same count by arc length (`closed`, `align`, `keep_corners`; the input is checked against `assets/vector-resample.schema.json`). Verify the sampled result with `python scripts/vector_motion_metrics.py frames.json`, which reports speed, acceleration, jerk, a frame that pops away from its neighbours, orientation flips and self-intersections per group of control points.

Where continuous correspondence yields an unusable form, choose another transition or stage the change: fade or grow the unpaired part, hold the shared part, swap through a mask.

## Control the intermediate states

Inspect the midpoint and the densest overlap; endpoints say nothing about them. Reveals can create accidental tangencies, morphs can invert contours, crossfades give muddy double exposure, and a shape growing to fill a container passes through a point where figure and ground are ambiguous (see the hierarchy reference for the share measure). Use a mask or occlusion to hide a structurally weak midpoint only when the hiding mechanism is itself coherent; hiding every structural problem behind blur is a failure, not a technique. When positions, scale and shape all change, stage them so the silhouette survives.

## Reveals

Reveals serve discovery, verification, escalation, orientation, hierarchy, mystery or an identity payoff. Direction carries meaning (chronology, progress and return, cause and consequence, location, intensity, entry versus exit), so do not reverse it casually when the sequence relies on orientation. A reveal should seem to come from a plausible source: a trigger, aperture, horizon, object, path or light; a centre-scale reveal is usually generic because it ignores context.

`python scripts/motion_graphics_builder.py reveal --fragment shapes.svg --mode wipe|iris|draw --direction left --origin 100,70 --duration 0.6 --stagger 0.3 --ease ease-out --width 640 --height 360 --output reveal.svg` wraps an SVG fragment: wipe slides a clip rectangle in from the named side, iris grows a clip circle from `--origin`, draw normalises every path to unit length and draws it on with a stagger. The base state is the fully revealed one, and delays are held through keyTimes so nothing flashes before it starts.

- **Mask reveals**: state the mask's coordinate space, its edge behaviour (hard, soft, animated) and its relation to the content; inspect the intermediate states, alpha and boundaries in the target output, not only in the authoring tool.
- **Draw-on**: reveal a mark along a deliberate drawing path, controlling traversal direction, stroke length, start and end offsets and the relation between the revealed stroke and any filled artwork. Where the visible glyph is a filled shape, use a centreline mask or a stroked centreline (see the vector construction reference).
- **Reveal across a boundary**: place the reveal on the real boundary that conceals it and check what the viewer can already see before it.

## Other mechanisms

- **Shared element**: transform a container using its actual source and destination geometry and content correspondence; coordinate container, clipping and content changes through the midpoint, and support interruption and return.
- **Navigation or view replacement**: keep the persistent context, the source and destination identity and the readiness of the new content; synchronise changing titles, indicators, scroll and focus with the transition, and test forward, back, cancellation and reduced motion.
- **Trail or echo**: build it from prior states of a moving subject with controlled sample age, count, spacing, opacity or colour decay and compositing. Check that it communicates motion rather than duplicate identities, and bound its history and output cost.
- **Hidden reset or construction cut**: hide it behind real occlusion, darkness or a sufficiently concealing transition, restore all dependent state before it shows again, and check the whole frame (shadows, reflections, trails, labels) for leaked discontinuity.
- **Displacement or distortion**: warp an image or layer with a controlled displacement field with a stated coordinate scale, amplitude, time behaviour and boundary or occlusion handling; use it for heat, liquid, signal or force where the material language supports it, and preserve landmarks and readable states.
- **Motion lines**: draw them along the intended action path so they guide the eye toward the destination or impact; control attachment, length, density, contrast, life and occlusion so they express speed without replacing the subject or pointing against the action.
- **Screen direction**: establish the action axis, screen direction and eyeline across views, preserve or deliberately re-establish them when the camera crosses the axis or the subject turns, and inspect cut pairs and the geography the viewer infers from the final images.

## Arrival and reversal

Arrival resolves to a stable composition with no leftover transform, blur, scale error or ambiguous state, and only once the semantic state is committed. Reversal either keeps the same correspondence or uses a different valid path on purpose. Reduced motion substitutes a simpler state change (crossfade, an immediate state, a small opacity or colour change, a short mask reveal or a static frame) as long as identity and information stay clear.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Crossfade where identity must be tracked | no relationship chosen | name the carrier; use a shared-element or morph |
| Twisted or self-crossing interior | point correspondence | `compat`, add landmarks, stage the move |
| Pinched or collapsing midpoint | large scale or topology change | split move and shape easing; stage the topology |
| Text unreadable mid-morph | morphing language | cut or match, not interpolate |
| Everything hidden behind blur | structural problem masked | fix the midpoint |
| Ends stable before the state is committed | arrival timed to the animation, not the data | commit first, then settle |

## Completion checks

- [ ] The relationship and its continuity carrier are named, and each pair's mechanism follows from them.
- [ ] Midpoints and the densest overlap were rendered and inspected, not inferred from endpoints.
- [ ] Arrival leaves no residual transform; reversal and the reduced-motion version were checked.
- [ ] Unpaired or incompatible parts were staged, not forced through a continuous morph.

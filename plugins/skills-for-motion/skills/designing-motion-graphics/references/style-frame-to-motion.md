# Style frame to motion

> **Load when:** turning still visual directions or style frames into temporal rules, bridge frames and motion tests; choosing which frames prove a system; deciding how a look carries through movement; making or judging a direction note.

## Contents
- A style frame is a temporal hypothesis
- Choose frames that prove the system
- Compile states into a motion plan
- Bridge frames and the still-motion loop
- Carry the look through time
- Lock with representative motion
- Direction decisions
- Failure signatures
- Completion checks

## A style frame is a temporal hypothesis

Read the frame for what it implies: directional forms, cropped edges, repeated modules, depth layers, latent tension, material cues, light direction, type hierarchy. Do not animate every visible property; choose the few relationships that reveal the governing idea through time, and write one sentence about what the frame should become or do, not merely how it should move. A still that only works when settled, with no implied entry, exit or midpoint, is a poster, not a style frame for motion.

Annotate the still before building anything: camera and subject paths, depth layers, what persists and what changes, reveals and masks, and where attention transfers. Then block the implied motion with separable layers. Flatten subject and environment into independently movable cut-outs and move the subject along the planned staging; contour mergers and layout problems show up here, long before modelling or finishing. When the target is a flattened image, decompose it into the binding visual relationships and controllable production elements (animation method, colour interpretation, resolution, camera coverage) and pair it with timed type and transition studies, so a still target does not conceal impossible motion or hidden paint-over.

## Choose frames that prove the system

Select frames by distinct visual states and failure conditions, not by beauty: an opening premise, the primary grammar, type in use, image treatment, a calm frame, a peak-density frame, a transition or transformation frame, an ending, and format adaptations, including quiet, dense, transitional and harsh-output cases. Alternate story or motion boards and designed frames so staging and design revise each other before finish; designs whose strongest qualities disappear in the edit were never tested in sequence.

## Compile states into a motion plan

`python scripts/styleframe_motion_plan.py plan.json --scene-out scene.json --output plan_report.json` turns held states into tracks. Each frame has a `time` and `elements` with a `box`, `role`, optional `scale`, `rotation`, `opacity`, `fill`; `roles` give a rank (1 moves first), an easing and a duration; `hold` keeps a stillness between moves and `stagger` delays each lower rank. Every move ends at its frame's time, so the plan always lands on the authored state. New elements enter (fade and a short rise), missing ones leave. The report gives the events (for `track_timeline.py`), the order in which elements first draw the eye, and findings: times that do not increase, a role with no rank, a move shortened because the gap leaves too little time, a very fast move, a frame that changes nothing, and a primary element that does not start first. The scene file feeds `scene_render.py`, `frame_safe_area.py` and `layout_audit.py`. The tool does not design the motion: it applies your easing, durations and stagger so you can see what they produce.

## Bridge frames and the still-motion loop

Build bridge frames: the in-between compositions that expose whether the style survives overlap, deformation, camera change and temporary loss of empty space. Protect the approved frame's hierarchy at the moments meant for recognition; transitional frames may be less stable if the instability serves the sequence. Develop still and motion together when motion changes the composition:

1. Design a strong still and name the incoming and outgoing states it implies.
2. Prototype the transition cheaply.
3. Capture the midpoint and redesign it as a composition in its own right.
4. Repeat until start, transition and end each hold.

`python scripts/scene_render.py scene.json --out-dir frames --times 0.3,0.8,1.2 --sheet` renders the midpoints (add `--fps` for every frame); `python scripts/review_sheets.py contact frames --every 4 --zoom x0,y0,x1,y1` lays them on one sheet beside an enlarged region; `python scripts/layout_audit.py contact --scene scene.json` finds the moments elements touch. Use proxy motion early, before texture, lighting or compositing cost is spent.

## Carry the look through time

Texture frequency, grain, blur, lighting, stroke and edge treatment should respond to motion and scale, not stay pasted on moving geometry. Decide whether the look is object-space, screen-space, world-space or composited; each behaves differently under camera and object movement (screen-space texture swims; object-space texture moves with the form). Keep style-breaking accents rare enough to remain accents. When translating a relationship into another medium, use that medium's real affordances and constraints; surface copying fails in a new production process.

## Lock with representative motion

A style frame is not approved for motion until representative motion shows it survives deformation, blur, scale change and temporal compression. Make a short proof with an easy state, a difficult transition and a settled state, and review it at playback speed. Separate direction approval from final fidelity: the goal is to prove the design system, not finish every shot. Record which relations must hold in the final output so later production changes do not alter spacing, duration or crop unnoticed.

## Direction decisions

- **Visual proposition**: derive it from the audience's successive understanding, a viewpoint and a story tension, and use it to predict concrete design choices and the difficult test scenes. A direction described only by adjectives cannot be tested.
- **References**: decompose a reference into transferable relationships and keep them apart from its depicted objects and context; superficial imitation copies the second.
- **Alternatives**: cross meaningful design axes with performance, camera, beat and output conditions, explore cheaply, then narrow promising families with representative production tests. Two routes differ only when at least two dimensions change (metaphor, structure, medium, type role, spatial grammar, motion personality, image logic, sound relation).
- **Competing variants**: deliberately separate structural grammar, primitive stereotype, surface motif and palette or material, compare which still belong, and repeat the comparison during motion; this shows which cues actually carry identity.
- **Image kind**: choose icon, illustration, photograph, diagram or text by the recognition, explanation, specificity and emotional role needed at the available size and time.
- **Smallest edit**: translate a requested change into the smallest suitable edit to a region, layer, path, pose, timing parameter or world rule, preserve useful surrounding decisions, compare the actual result, and propagate only where visual or temporal dependencies require it.
- **Invariants**: define visual invariants, controllable ranges and counterexamples across related pieces, with the reason each is held; this leaves shot-level expression free and prevents arbitrary variation.
- **Scales of evaluation**: judge a decision at frame, shot, sequence and recurring-world level and follow which cues enter, develop and retire; a locally polished shot can weaken the whole.
- **Causal order of diagnosis**: intent, staging and timing, major masses, silhouette, light and material, effects, finish. Correct the earliest responsible layer and retest downstream; polish never cures a structural failure.
- **Coherence**: test a proposed combination of routes against one visual proposition, one motion mechanism and one construction approach, and reject unresolved conflicts of metaphor, scale, light or type.
- **Notes**: describe what the moving image currently communicates, preserve the successful relationships, isolate the most consequential discrepancy and give a bounded correction with a perceptual retest. Vague or over-prescriptive notes both fail.
- **Novelty against ease**: balance familiar structure and perceptual ease against purposeful novelty by comparing coherent alternatives in the intended context; keep task behaviour reliable while varying one expressive property.
- **Comparing outputs by distance**: when a study compares visual outputs by layout, colour or learned-feature distance, use the same comparison set and normalisation for every pair and interpret each distance against the similarity or distinctiveness you intended; a distance is not a quality score.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Beautiful frames do not animate | no implied states or midpoints | design start, midpoint and end together; prototype early |
| Approved hierarchy collapses mid-transition | only settled frames approved | capture and redesign the midpoint |
| Texture swims during movement | look pasted in screen space | choose object- or world-space treatment |
| Direction feels arbitrary | no proposition, only adjectives | write the proposition and test it on a hard scene |
| Plan lands late or crowds | gaps shorter than the moves | read `move-shortened`; lengthen the gap or shorten the move |

## Completion checks

- [ ] The style frame has a written temporal hypothesis and named incoming and outgoing states.
- [ ] Selected frames include quiet, dense, transitional and harsh-output cases.
- [ ] At least one difficult transition was blocked, rendered and viewed at its midpoint before the look was locked.
- [ ] Texture, light and edge treatment state their coordinate space.
- [ ] Notes name what is communicated, what stays, the one discrepancy and the retest.

# Cross-Media Translation and Collage

> **Load when:** the same idea has to survive a change of medium (drawn, cut paper, stop motion, simulation, live capture, type, code), when choosing between capture, simulation and a hybrid, when mixed media are juxtaposed, or when marks are left on a persistent surface.

## One relation across media

Translating an idea means keeping the **relation** it expresses while using each medium's own affordances and constraints. Copying the surface of one medium into another (the look of paper cut-outs in a rendered scene) keeps the costume and loses the idea.

Procedure:

1. **State the relation in terms you can measure.** For example "A moves, then B answers 6 to 8 frames later, then both settle", or "the shape grows, holds, and collapses with a longer second half". Write the timing structure (when the action starts, where its energy sits, when it settles, where it holds), the spatial path and the change in size.
2. **List what each medium offers and costs.** Cut paper: hard edges, visible layers, steps at one frame in two or three, little in-between. Drawn: any deformation, expensive per frame. Simulation: continuous physics, cheap variation, little direct control. Live capture: texture and surprise, difficult repeatability. Type or code: exact timing, no inherent materiality.
3. **Build the idea in each medium at rough fidelity**, with the medium's strength doing the work.
4. **Compare on measurements.** Render or capture each version to frames and run `python variant_sheet.py compare --variant paper=paper/ --variant sim=sim/ --variant draw=draw/ --reference paper`. The report gives, per version, the structure distance to the reference (timing, speed, path and size profiles) and the event times (first change, energy centroid, settle) as shares of each version's duration. A version is marked `relation-not-preserved` when its structure or event timing departs beyond the tolerances (`--structure-tolerance`, `--event-tolerance`, defaults 0.08 and 10 per cent of the duration); the parts say what to rebuild.
5. **Decide whether a departure is a loss or a translation.** Slower settling in a simulated version may be the medium's honest version of the idea; a different order of events is not.

Appearance may differ completely; that is the point. `compare` separates structure from appearance for this reason.

## Choosing capture, simulation or a hybrid

Compare the routes on what the work needs from the medium: the defining texture; control and repeatability; variability you want to keep and variability you must not have; setup and cleanup; rendering time; what the edit needs (coverage, handles). Prototype the riskiest part in each route and measure it, instead of choosing by habit. A hybrid, such as simulated motion with captured texture, or captured elements moved by a simulation, often keeps control where it matters and lets the medium supply the rest. Whichever route wins, record what the loser taught, for example "simulation reads as too smooth: add a captured grain".

## Replacement source plates

When the intended visual vocabulary lacks usable material, make the material: capture or create **controllable replacement plates** (a backlit liquid, ink in water, smoke, paper tearing, a scanned surface) rather than faking the vocabulary abstractly. Control what you can: light direction and hardness, camera fixed, background plain, scale marked in the frame, exposure locked, and a clean take with and without the subject. Process the plate into the vocabulary (levels, threshold, colour) and composite it with associated alpha. Record the capture conditions with the plate so another can be made to match.

## Collage

Juxtaposing unlike sources is not an experiment by itself. For each pair of sources set a rule for how they relate, and tie it to a reason: compatible or deliberately opposed edge quality, depth, scale, texture, crop, colour and transition. State the rule and test it by removing the juxtaposition: if the piece reads the same, the juxtaposition did no work. Typical rules: shared edge treatment (everything gets the same cut-out edge), opposed scale (macro beside landscape), shared colour world with texture opposed, or consistent depth order with a single light direction. Mismatched rules without a reason read as unrelated media pasted together.

## A change of medium as narrative

Assign a change of medium to narrative development: the live action turns to drawing when the character stops trusting what they see; the cut paper becomes simulation when order breaks down. Place the change at a story beat and ask what changes for the audience. Remove a technique when its complexity obscures the progression: if the viewer is watching the technique, the story has stopped. Test by showing the sequence with the change and a version without it to someone unfamiliar and asking what happened.

## A persistent surface and retained traces

Animating by adding, moving and erasing marks on a surface between captured frames (chalk, sand, charcoal, a wiped window) retains traces, and the traces are part of the image. Keep framing and capture conditions stable (camera locked, lighting steady, same exposure), plan which changes can be undone and which cannot, and decide what is retained on purpose: the ghost of an erased line, smudges, the build-up of earlier states. Rehearse the retained-trace look digitally with `python instability_probe.py apply --operator echo --amplitude 0.6 --input frames/` (earlier states persisting beneath the subject) before committing to the physical process, then test the real exposure and texture at playback speed. The marks that cannot be undone set the order of the work.

## Failure signatures

| Seen | Cause | Correction |
|---|---|---|
| Looks like the source medium but means something else | surface copied, relation lost | state the relation; `compare` |
| One version has a different order of events | the medium forced it | rebuild the weakest part |
| Collage looks pasted together | no rule between sources | write one; remove the juxtaposition to test |
| The change of medium is just showing off | not tied to a beat | assign it to narrative, or cut it |
| Plates do not match across shots | capture conditions not recorded | record light, camera, exposure |
| Retained traces ruin the take | stability not planned | lock framing; plan undoable changes |

## Completion checks

- [ ] The relation is written in measurable terms and each version was compared to the reference.
- [ ] Each medium's strength does some of the work.
- [ ] The route (capture, simulation or hybrid) was chosen by comparing prototypes.
- [ ] Every juxtaposition has a rule and a reason.
- [ ] Any change of medium sits at a story beat.

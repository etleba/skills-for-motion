# Transitions and Continuity Across Cuts

> **Load when:** choosing how one shot, panel, screen or scene gives way to the next; deciding what must stay the same across a cut; handling screen direction, eyelines and the action axis; or setting how sound and picture hand over at a boundary.

## Choose the transition by the relation it keeps or changes

A transition is the designed relationship between two states. It earns its place only if it says something about that relationship: what carries over, what changes, and why. A cut is a legitimate and often stronger choice; an elaborate transition used to avoid designing the relationship is decoration.

| Relation to preserve or announce | Candidate transitions | Watch for |
|---|---|---|
| continuity of subject or place | cut on action, match cut on shape or position, shared element | a shared element with no stable identity just jumps |
| associative or temporal overlap | dissolve (cross-fade) | muddy mid-frames; a dissolve is not a fix for incompatible motion |
| a boundary being crossed (scanning, printing, closing, a map moving) | wipe in the direction of the physical or spatial logic | wipe direction unrelated to content |
| a hidden thing being found | mask or aperture reveal whose shape has meaning | centre-scale reveals that ignore where the thing comes from |
| a change of form with the same identity | morph | recognition lost in the middle; a logo mid-morph |
| the world has a material (heat, signal, liquid, force) | distortion or displacement in that material | using it because the library has it |
| the camera does the work | pan, push, pull, orbit, rack focus, parallax | the camera becoming the default glue |
| the words carry the handoff | typographic transition through baselines, masks, spacing | unreadable intermediate states |
| accumulation | the new state built from the old one's pieces | a particle burst used only as a flourish |
| a change of medium | live action to drawing, screen to paper | the join between media being the whole idea |

Reveals have purposes (discovery, verification, escalation, orientation, hierarchy, mystery, payoff) and should seem to come from a plausible source: a trigger, an aperture, a horizon, an object, a path or a light.

The semantic distance of the change also matters. A transition between two moments of one scene, between actions, between subjects, between scenes, between aspects of one thing, or between unrelated ideas (a non-sequitur) say different things. Choose the transition to match, and do not label every pair; a sequence that needs its transitions explained is using the wrong ones.

### Anchors

Name the property that stays still while others change: position, shape, colour, texture, movement vector, semantic identity, typographic alignment, or a sound that continues. A transition may change several visible properties provided one strong anchor remains; no rule limits it to a single axis. Use direction deliberately: it can encode chronology, progress and return, cause and consequence, location, intensity, entry or exit. Do not reverse direction between scenes if orientation depends on it.

### Constraints and variants

- **Variety is not a virtue.** If every cut has its own transition type the viewer has no language to learn. `scripts/animatic_timing.py` flags a menu of types and any non-cut transition with no named `relation`.
- **Length.** A transition occupies time from both neighbours. It must be shorter than either shot, and the media must supply the handle it uses (see `timecode-editorial-interchange-and-conform.md`).
- **Reduced motion.** Map travel, zoom, spin and distortion to a cross-fade, an immediate state, a small opacity or colour change, a shorter mask or a still poster. A shorter fade is not automatically safe: choose the alternative that keeps the meaning, and test the actual temporal contrast on the host.
- **Reversal.** A state change that is irreversible, or that must return differently, should not be played backwards for the return; design and test both directions.
- **Interaction.** In a navigation or view change, source and destination identity, the actual readiness of the new content, titles, indicators, scroll and focus must change together; test forward, back, cancellation and reduced motion. The interactive specialist owns the mechanics.

## Screen direction, the action axis and eyelines

Across a cut, the viewer rebuilds the geography from the images. Preserve it, or break it knowingly.

1. Establish the axis: the line along which two subjects face, or along which something travels. Keep cameras on one side of it, and keep the direction of travel (left to right stays left to right) and the eyelines (each looks toward the other's side of frame) across cuts.
2. When crossing the axis is wanted (a reversal of a chase, a change of allegiance), motivate it: show the camera crossing, use a neutral shot on the axis, or change direction inside a shot so the new side is established.
3. Preserve a readable target for a look across cuts: where someone looks and what the next shot shows should agree. A glance aimed near the lens when direct address is intended, or away from the target when an in-world object is intended, reads as an error.
4. Choose direct address or in-world address deliberately. A performer addressing the viewer places the eye on the lens; an in-world counterpart places it off axis toward that person's position. The choice changes how close or complicit the viewer feels, and depends on performance and context, not on a rule that a direction confers dominance.
5. Inspect cut pairs from the final images and ask what geography a first-time viewer would infer.

`scripts/continuity_matrix.py` records `direction` and `cross_axis` for each beat and flags a flip that no beat declares.

## Sound across the cut

Decide, per sound, whether it belongs to the depicted world, to an external musical or narrative layer, or is deliberately absent, and control its entry, continuation and exit against the picture: a continuing ambience can hold a world steady while the picture changes; a score entering after a line changes the aftermath; a departing sound may continue, overlap, decay, cut or be replaced, and the decision is part of the transition. Compare synchrony, anticipation, counterpoint and silence at a boundary by listening, not by habit; a phrase-level comparison avoids mechanical beat-hitting. Never delay acknowledgement of an interactive action for dramatic effect; a score may arrive later than feedback, feedback may not.

## Failure signatures

| Symptom | Likely cause | First check |
|---|---|---|
| The transition looks pretty and means nothing | it keeps no relation | name the anchor; try a cut |
| Characters seem to swap sides | the axis was crossed unmotivated | camera positions and eyelines in the cut pairs |
| Viewer loses where things are | direction reversed between scenes | direction of travel in consecutive shots |
| A dissolve looks double-exposed | incompatible motion or composition | try a cut, a match, or a different anchor |
| A look goes nowhere | eyeline does not reach the next shot's subject | gaze target against the reverse shot |
| Reduced-motion version loses the point | travel was carrying the meaning | the semantic payload of the transition |

## Completion checks

- [ ] Each transition names the relation it keeps or changes, or is a cut.
- [ ] One strong anchor persists wherever continuity is intended.
- [ ] Axis, direction and eyelines were inspected across cut pairs; any crossing is motivated.
- [ ] Sound hand-over was decided per sound.
- [ ] A reduced-motion equivalent preserves the meaning of each transition.

# Timing Rhythm and Appeal

> **Load when:** shape spacing, accents, holds, anticipation, overshoot and tempo to create readable personality.

## Time decisions, not frames

- Place timing around anticipation, decision, contact, overshoot, settle, thought, and reaction.
- Vary rhythm to reflect character and circumstance; uniform motion reads procedural.
- Holds can reveal thought and confidence. Fast constant movement often removes acting.

## Shape spacing for performance

- Use spacing to express effort, hesitation, decisiveness, elasticity, or control.
- Preserve arcs and clean acceleration while allowing sharp accents where performance calls for them.
- Use contrast between fast and slow rather than globally speeding/slowing the whole take.

## Build appeal through clarity and specificity

- Appeal is not generic prettiness; seek clear intent, strong shapes, controlled asymmetry, rhythm, and character-specific choices.
- Avoid smoothing away distinctive poses or timing quirks that support the performance.
- Review small-scale readability and shot context before adding detail.

## Iterate by beats

- Compare alternate timings for one beat rather than reworking the whole shot blindly.
- Use reference as evidence about mechanics/timing, not a template to trace without interpretation.
- Check repeated dialogue cycles/idle loops for robotic periodicity.

## Failure modes to catch

- Uniform spacing that flattens performance.
- Smoothing every timing irregularity into generic polish.
- Using constant overshoot as appeal.
- Changing all timings at once during critique and losing causal diagnosis.

## Deterministic aids

- `scripts/spacing_chart.py`  -  Analyse spacing progression and timing accents from key positions.
- `scripts/pose_timing_sheet.py`  -  Lay out pose, hold, breakdown, contact and accent timing on a frame clock and report each interval in frames and seconds; it sorts poses by frame first, so it will not flag entries out of order, and it does not total the duration.
- `scripts/arc_path_audit.py`  -  Measure authored joint/object path curvature, reversals and discontinuities.

## Completion checks

- [ ] Major beats have distinct timing functions.
- [ ] Spacing supports character effort/attitude.
- [ ] Polish preserves specific performance choices.

## Author exposure as part of the performance

For pose-to-pose, limited, stop-motion or drawn performance, separate the underlying action from the exposure schedule. A held drawing, repeated frame, smear or blurred transition changes what the audience can read even when the nominal path is unchanged.

Give each visible state an explicit presentation interval. Protect holds around thought, recognition and contact, and preserve deliberate repeated drawings when they are part of the style. At an impact hold, decide what freezes with the struck subject: the striker, the camera, the effects and any background loops, and how the scene resumes (a snap back to full speed or an eased release); compare the impact with and without the hold at speed and keep the hold only if the blow reads as heavier or the contact as clearer. When converting to a coarser delivery timebase, distribute timing error without erasing the important beat boundaries. Merge neighbouring exposures only where the drawing or pose is truly unchanged and no hold or transition boundary is lost. Before export, list the states in frame order and confirm that every interval is positive and that the intervals add up to the shot duration at the delivery frame rate; `scripts/pose_timing_sheet.py` reports each interval in frames and seconds, but it sorts poses by frame before measuring and does not total the duration, so check the order and the total yourself.

Review both framewise spacing and real-time playback. A smear can be ugly as a still and correct at speed; a beautiful key can be useless if its exposure is too short to read. When a state fails to read at speed, lengthen its interval (taking the frames from the transition before it or the hold after it, not from another beat), or replace a smear or repeated drawing that hides a contact or gaze change with the clean key, then replay at speed.

## Use separate easing per interval when the performance changes function

A single endpoint easing cannot represent every staged action. For scalar or simple property tracks, treat each key interval as its own temporal relation. Locate the active interval, normalise time inside it, evaluate that interval's easing and interpolate its endpoints.

Use this when a performance contains different functions such as anticipation, release, coast, impact and settle. Decide how repeated key times, holds and discontinuities behave instead of allowing the interpolation library to invent those semantics.

Do not use an easing curve to hide a missing pose. When the action changes intention or contact, add the structural key first.

## Coordinate sound by causal relation

A visible performance can hit exactly with a sound, anticipate it, respond after it or deliberately counterpoint it. Choose the relation from the scene, then preserve it through retiming. Do not snap every gesture to an audio onset.

Map broad phrase and musical structure before micro accents. Strong character decisions, impacts and emotional turns deserve higher priority than low-level beat density. Test the performance with sound muted so timing does not depend on audio to make an unreadable visual action seem coherent.
## Decide what role sound has in the performance

Separate sound that belongs to the depicted world, external music or narration, and intentional silence. A visible reaction should follow the causal sound source when the character can perceive it; external score can shape audience rhythm without becoming something the character appears to hear.

Compare the performance with sound muted. If image tone, action or emotional direction collapses unintentionally, strengthen the visual performance or make the sound dependence explicit. Silence can itself be a performance contrast when a normally coupled sound is deliberately withheld.

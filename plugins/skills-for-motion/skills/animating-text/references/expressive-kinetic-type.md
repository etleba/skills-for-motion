# Expressive Kinetic Type

> **Load when:** typography must embody voice, emotion, rhetoric, material character, emphasis or performance rather than merely reveal copy.

## Start from the phrase's job

Name the rhetorical event before choosing an effect: accumulation, impact, hesitation, interruption, release, instability, intimacy, insistence, echo, pressure, expansion, contradiction or another content-specific action. To stage a contradiction, show the claim first and let it be read, then let the opposing action appear while the claim is still on screen so the audience has time to infer the mismatch; for understatement, keep the type restrained while the picture grows.

Then write one dominant relationship for the phrase. Examples:

- pressure compresses width and spacing until release;
- uncertainty delays alignment and only later resolves;
- interruption cuts a stable baseline rather than making every word chaotic;
- repetition returns the same word with a changed state;
- distance is expressed through separation, scale or attenuation.

This is semantic embodiment, not literal illustration. Do not animate each noun or verb independently just because it can be visualised. If the treatment creates a second performance that competes with the sentence, reduce it. To turn a phrase's meaning (repetition with a changed state, literalisation, reversal or a callback), let the first meaning be read in full, then let the changed word or state supply the second, and cut explanatory motion after the turn that would blur it.

When the phrase itself must be discovered from a large subject corpus rather than supplied by the brief, preserve the original wording while ranking candidates from relevant fields, cross-document occurrence and meaningful compounds. Frequency or a latent grouping can narrow what to inspect; it cannot decide which phrase is truthful, characteristic or useful. Read retained candidates in context before turning them into expressive type.

## Translate rhetoric into a bounded behaviour set

Choose the smallest combination that carries the idea:

- onset, hold, pause, acceleration or asymmetrical timing;
- width, weight, grade, slant, optical size or tracking change;
- scale, position, baseline, rotation or depth change;
- reveal (by mask, or by drawing a stroke along a path: see the path section of `glyph-word-line-choreography.md`), occlusion, cropping, blur or focus;
- outline deformation, fragmentation or recombination;
- material, texture, display or particle behaviour when it belongs to the premise.

State which properties are allowed to change and which recognition landmarks must survive. Counters, stems, terminals, joins, word shape and baseline relationships can be invariants even in highly expressive work. Check every added detail (a trail, texture, particle, outline or flourish) against the dominant relationship: it should follow the phrase's own mass, flow or rhythm, or stand as a deliberate counterpoint to its focus; remove or reposition a detail that does neither.

## Protect recognition and recovery

Expressive change needs a recognisable entry condition, a legible transformation path where the premise allows it, and a recovery state when the text must be read rather than merely sensed. Treat the recognition point and recovery point as design events, not accidental frames.

For each important phrase:

1. identify the minimum landmarks that make the word or phrase recognisable;
2. decide when those landmarks may disappear, distort or become ambiguous;
3. define the frame or interval in which recognition must return;
4. compare the animated treatment with a stable baseline at the real display size and exposure.

If semantic force increases while recognition becomes materially worse at the moment the audience must understand the phrase, reduce the transformation, increase the hold, change the unit or hand off to a stable state.

## Use motion as prosody, not soundtrack tracing

Let timing express accent, stress, interruption, repetition and release. Speech, music and sound effects may supply timing evidence, but no one source automatically governs every typographic event.

- Speech can establish phrase boundaries, emphasis and interruption; when a speaker means something other than the words say (evasive, contradictory or revealing), let the type follow the speaker's manner or deliberately set against it and say which, and with several speakers take each one's treatment from their own pace, pauses and emphasis so they stay distinguishable.
- Music can establish pulse, expectation and large-scale cadence.
- Sound effects can motivate impact, vibration, scattering or material response.
- Picture action can require anticipation or delayed recovery so type does not compete with the shot; when the type will meet live action or a physical set, prototype the reading order, anticipation and payoff on the edit with the type in place before committing to capture, and use practical type only if it can land on the reveal frame exactly, otherwise composite digital type on the plate.

Choose the governing source per event. Avoid tracing every beat, phoneme or transient when the language has a different rhetorical structure. Shared timing should feel causally related, not mechanically synchronised. When ornament and letters emerge from one driven motion (vibration or particles from a sound), drive both from the same source so they share a cause, define the interval in which the pattern resolves into the readable title, treat that interval as the recovery point, and check the transition at speed.

## Separate expressive success from reading success

Judge at least two questions independently:

- Does the behaviour communicate the intended voice, relation or affect?
- Can the required audience still recognise or read the copy under the real viewing conditions?

A treatment can succeed expressively and fail as communication, or remain perfectly readable while saying nothing beyond a generic preset. Do not collapse these into one score.

When the design is intentionally near the threshold of readability, name the intended reading mode explicitly: full-reading, glance, recognition or texture-transition. The stable comparison is the control condition for deciding what the motion actually adds.

## Treat variable type as typography first

Weight, width, slant, grade and optical-size axes are not interchangeable animation sliders. Use `../scripts/font_probe.py` to inspect the actual font's available axes and ranges before assigning rhetorical meaning to them, then render real specimens at the intended intermediate states.

Prefer one purposeful axis or one coordinated relationship before stacking multiple axes. A width contraction may suggest pressure, a slant change may suggest direction or urgency, and a grade change may alter colour without the same reflow as weight, but those meanings remain context-dependent. If interpolation damages spacing, glyph form or hierarchy, correct the typography rather than preserving the numerical curve.

Optical size is a special case: it is designed for size-conditioned drawing changes. Do not animate `opsz` merely as an expressive surrogate for zoom unless the font, renderer and result support that use.

## Respect context and cultural interpretation

Do not assume a visual behaviour has a universal emotional meaning. Direction, expansion, fragmentation, vibration, colour, script treatment and material metaphors can carry different associations across language, genre and audience.

When meaning depends on a culturally specific convention, preserve the convention only when it belongs to the target context and verify it with relevant readers or collaborators. Keep the phrase's semantic job stable while allowing the visible mechanism to change across locales.

## Diagnose failure by the owning relationship

When an expressive treatment feels wrong, locate the failed relationship before adding polish:

- **generic effect**: the motion does not follow the phrase's rhetorical job;
- **semantic overstatement**: too many words or properties perform at once;
- **lost identity**: glyph or word landmarks disappear before recognition can recover;
- **timing mismatch**: motion follows a beat or sound transient instead of the phrase structure;
- **axis misuse**: a variable-font control is treated as a generic geometric transform;
- **cultural mismatch**: the chosen visual metaphor changes meaning in the target context;
- **competition**: typography, picture, captions or audio all demand the same attention interval.

Repair the failed relationship first, then retest the stable and animated states under the real delivery conditions.

## Completion test

The expressive system is ready when the dominant rhetorical relationship can be stated plainly; each animated property has a reason; recognition and recovery points are intentional; the treatment survives comparison with a stable baseline; sound and picture cues are coordinated without automatic tracing; actual variable-font behaviour has been checked where used; and localisation can change the mechanism without losing the phrase's job.

For unit choice, glyph geometry and optical spacing, continue with `glyph-word-line-choreography.md`. For exposure and cue timing, use `temporal-reading-and-cue-timing.md`. For script shaping and localisation, use `localisation-script-and-accessibility.md`.

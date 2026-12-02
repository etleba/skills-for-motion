# Temporal hierarchy and cadence

> **Load when:** staging attention, rhythm, overlaps, holds and focal changes across a graphic sequence; choreographing several panels or streams at once; building a repeated unit that develops; finding accidental clusters and dead stretches in the timing.

## Contents
- Hierarchy as time allocation
- Multi-panel choreography
- Overlap sweep
- Repetition and variation
- Rhythm from a spatial pattern
- Cadence and phrasing
- Competing systems and review
- Rules from neighbouring decisions
- Failure signatures
- Completion checks

## Hierarchy as time allocation

Static hierarchy assigns visual weight; temporal hierarchy allocates exposure and order. A small element that appears alone first can become primary; a large title that enters after the viewer is engaged with a face stays secondary. Rank the content (primary, secondary, tertiary, ambient) by what the viewer must understand, then give the ranking time: earliest onset, isolation before competition, hold, unique speed, change against stillness, a move toward the centre or camera, sound synchrony. Demote by shared group motion, lower contrast, shorter duration, peripheral placement and predictable repetition. Primary content should not always be largest; it wins through meaning, isolation, contrast, timing and sound together. Hierarchy that is right only in a paused frame has failed.

Measure the allocation instead of trusting a timeline view. `python scripts/track_timeline.py allocate events.json` takes events with `start`, `end`, optional `weight`, `rank` (1 is primary), `visible_from` and `visible_until`, and reports for each its exposure, the hold after its move, the time it was the only mover, its onset order and a combined temporal priority, then compares the derived order with your intended ranks. Give `beats` (`{"t": 1.1, "expect": "hero"}`) to see which element leads at that moment (weight times a novelty that halves every 0.6 s, plus a bonus while moving; `--half-life` changes it) and whether the lead is contested (under 1.25 times the runner-up). The model is deliberately simple: use it to find contests, then judge at playback speed.

Leave some layer still. A hierarchy with no quiet layer is hard to parse, and a hold is a design element: empty time gives anticipation, reading time, contrast, tension or weight.

## Multi-panel choreography

Split screens and panel grids suit simultaneous comparison, parallel action or database-like accumulation. Control panel priority, entry order, shared and independent motion, reading direction, moments of convergence, which panel carries sound, density peaks and resets. Equal panels with equal timing force uncontrolled scanning; vary size, timing, contrast or semantic weight so each beat has one primary.

1. List panels with a `group` and `weight`, and the beat at which each should lead.
2. Run `allocate` with beats; every beat should have one clear lead.
3. Change priority without resizing: shift onset, motion and novelty (a panel that moves while the others hold leads), then re-run.
4. Check reading direction and where convergence lands, and give the audio one assignment per beat.

## Overlap sweep

Find where motion piles up by sweeping the start and end events of authored tracks and keeping the active set. `python scripts/track_timeline.py sweep events.json` lists every span with its active tracks, the peak and where it falls, the time spent at each concurrency, dead time (the union of empty spans) and every overlapping pair, nested ones included. State the counting rules before you trust the number:

- **Boundary**: half-open by default (a track ends at its end instant, so back-to-back tracks do not overlap); `--boundary closed` counts a touch as an overlap.
- **Zero-duration events** (cuts, hits): `--zero-duration count-instant|ignore|fail`.
- **Repetition**: events with `repeat` and `period` expand to occurrences; an infinite repeat needs `--window T`.
- **Visibility**: `--respect-visibility` counts a track only inside its `visible` windows.

Inspect the competing events in the peak spans, then change offsets, durations, grouping or emphasis. Track count alone does not measure attention or rendering cost; a budget (`max_concurrency`) is a threshold you set, and a crowded span can still read well if one track dominates.

## Repetition and variation

Establish a recurring unit, then change one dimension at a time (scale, interval, colour, orientation, speed, density, content, duration). Repetition builds expectation, variation keeps attention, and a rule break means something only after the rule is perceptible. `python scripts/track_timeline.py repeat units.json` takes the unit instances in order and reports the dimensions that changed, how many change per step (more than one at a time makes the meaning unreadable; `--max-dimensions`), escalating or diminishing trends, monotony when nothing changes, and a break that follows fewer than three unchanged repeats.

## Rhythm from a spatial pattern

A repeated design reduces to an ordered sequence of relative sizes and intervals, which transfers to timing without copying outlines. `python scripts/shape_system_lab.py --mode rhythm --input boxes.json` takes `{"boxes": [[x, y, w, h], ...], "axis": "x"}` (or `modules` with sizes and gaps), returns sizes and gaps relative to the median module, and builds variants by omission (the omitted module's width folds into the next gap), reversal and scaling, each with onsets proportional to the intervals (`--seconds-per-unit`). Use the onsets as a stagger and vary the sequence by omission, reversal or scale to keep the pattern recognisable without literal repeats. When the source has no clear module (every size different), derive the onsets from the cadence map below instead. Check each variant beside the source at sequence speed: if it reads as a different pattern, it changed too much at once, so apply one operation per variant and keep the accented module in place.

## Cadence and phrasing

Cadence is the pattern of density, pause, repetition and accent through time: urgency, calm, ritual, wit, mechanical precision. Map it on a timeline marking information entries, accents, holds, cuts, transitions, sound events, density and intensity; vary interval lengths on purpose (perfectly uniform delays reveal the tool, not the idea); add rests where the viewer must resolve information; and teach a pattern with repeated motifs before changing scale, timing, direction or density to mark a pivot. Compare thumbnails together, then at sequence speed, to expose repeated staging and unintended focal patterns that full-screen review hides. Reduce graphical accents during a performance and insert lower-density intervals so strong events regain contrast: novelty that suppresses emotion exhausts attention.

## Competing systems and review

When type, camera, colour and shape all change, stage them so the primary relation resolves first. Synchronise with sound by causality: anticipation may precede a sound, impact coincides, resonance follows. Interactive feedback is never delayed to keep an authored cadence. At small sizes remove concurrent local motion before touching the primary event. Watch first play and repeated play: an accent that teaches structure once is excessive when repeated.

## Rules from neighbouring decisions

- **Emphasis tied to an event's age**: make emphasis or recurrence conditional on the real event's relevance and elapsed time, then decay or replace it with the stable informational state. Keep the viewer's playback position apart from the event's age and decide what happens on revisit or resume (settled state after the window, decay continued within it).
- **A field of recurring actions** for exploratory viewing, with no compulsory cut sequence or single focal path: use local action clarity, spatial relationships and phase differences so roaming attention is rewarded. Inspect the whole field for accidental beats and each loop for intended repetition and competing distractions.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Every layer cascades by the same delay | uniform stagger | vary intervals; derive onsets from a rhythm |
| All events peak together | no temporal contrast | `sweep`; offset, then colour no longer needs to carry hierarchy |
| Secondary motion in every gap | no breath | remove until a hold appears |
| Sequence feels monotonous | uniform density and speed | map the cadence; add rests and one rule break |
| Rule break reads as noise | rule not yet seen | repeat the unit at least three times unchanged first |
| Editorial rhythm slows direct manipulation | authored cadence applied to feedback | answer the input immediately |

## Completion checks

- [ ] Primary, secondary and quiet elements are ranked and the derived order agrees, or the difference is intended.
- [ ] Each beat has one lead; peak overlaps were inspected and counting rules stated.
- [ ] Repeated units change one dimension at a time and the rule is visible before it breaks.
- [ ] Cadence includes deliberate contrast between density and stillness, and sound relations are causal.

# Signature and Short Forms

> **Load when:** a brand's motion identity has to survive less time or less size: stings, bumpers, loaders, cut-downs, social formats, a persistent identifier, an animated icon; or you need to know when an animation first becomes identifiable, how its rhythm is built, or whether a short version still carries it.

The long form shows the brand's identity at leisure. A short form fails when the part that identifies it arrives after the viewer has left, or is cut off, or loses its order and rhythm in a uniform speed-up. The task is to find the smallest timing, shape and motion relation that still identifies the brand at the target duration and size, and to rebuild every shorter form around that relation.

## 1. What can carry the identity

Name the candidate before measuring, because each fails differently when shortened:

| Relation | Example | Fails when |
|---|---|---|
| A late reveal | the mark appears only after the build | the build is cut and the reveal is dropped, or the reveal comes too late |
| A characteristic order | parts arrive in a fixed sequence | parts are merged or reordered |
| A rhythm | a pattern of beats and rests | the beats are sped up evenly or lose their rests |
| A transformation | one shape becomes another | the change is shortened to a cross-fade |
| Speed or energy | a snap, a settle with overshoot | the motion is slowed, softened or rushed |

Often two work together. Decide by ablation (section 3), not by taste.

## 2. Measure the long form

`scripts/signature_timing.py measure LONG --small 24 --output sig.json`

LONG is a folder of PNG frames (with `frames.json` for timing, or give `--fps`), a GIF, APNG or WebP, or an MP4, MOV or WebM (needs ffmpeg; NOT RUN without it). Frames are measured as ink: the alpha channel when there is one, otherwise difference from the background colour (`--background`, default read from the corners). `mark_motion_builder.py render` writes frames in exactly this form.

The report gives, in seconds and as fractions of the duration:

- `first_ink_s`, `onset_s` (first motion), `peak_motion_s`, `settle_s` (last motion), `hold_s` (what remains after);
- `identity_s`: the earliest time from which every later frame overlaps the settled frame by at least `--iou-theta` (default 0.9); `half_identity_s` uses 0.5. This is the moment the silhouette is the mark and stays so;
- `small.identity_s`: the same at `--small` pixels. If it is later than the full-size value (`later_than_full_size_by_s`), the signature arrives too late for small placements;
- `rhythm`: motion pulses with start, end and peak, and the gaps and lengths as fractions of the duration, which is the rhythm as a vector you can compare across lengths;
- `build_easing_fit`: the nearest named curve and its error, for the movement from onset to identity;
- `overshoot_pct`, `anticipation_dip_pct`, `position_travel_fraction_of_diagonal`;
- `loop_seam`: the difference between the last and first frames and the typical (median) step, reported side by side; only a repeated endpoint is flagged, so compare the two yourself: a seam difference well above the typical step shows as a pop at the wrap.

What the measure cannot see: colour, type, sound and meaning. It reads silhouette overlap. Use it to find and compare moments, then judge identification with people.

## 3. Find the smallest unit by ablation

1. Choose the target: the shortest duration and the smallest size the brand will ship.
2. Build variants that each remove or compress one element of the long form (a setup beat, a hold, one part's arrival). Timelines built for `mark_motion_builder.py` make this quick: copy the JSON, delete or shorten one layer's tracks, render.
3. Measure each variant and show it, unlabelled, at the target size and duration to people who know the brand and to people who do not. Record who identifies it and when.
4. The smallest unit is the shortest stretch from onset to identity that still passes with its relation intact. Note the relation (the order, the beat pattern, the transformation) that the failing variants lost.

A long open, a two-second sting and a persistent badge need different staging around the same signature: the open can set up, build, reveal and hold; the sting starts at the signature with no setup; a persistent identifier plays the signature once as its arrival event and then sits still.

## 4. Rebuild around the relation, not by speeding up

`scripts/signature_timing.py retime LONG --duration 1.6 --mode signature --small 24 --outdir short`

- `--mode signature` squeezes the dead time first: the lead-in before the first motion (at most `--lead-max`, default 10 percent of the new duration) and the hold (not below `--hold-min`, default 0.4 s). The motion keeps its original speed while room remains. If it must run faster, the factor is limited by `--min-speed-ratio` (default 0.6, so at most about 1.67 times faster). If the signature still cannot fit, the tool refuses and prints the shortest faithful duration, which is the minimum recognisable temporal unit for that animation.
- `--mode uniform` is the plain speed change, produced for comparison.
- The retimed frames are re-measured and compared with the original: identity position as a fraction, event order, pulse count, rhythm distance, easing, overshoot, and identity at the small size. Each shift larger than `--tolerance` (default 0.15 of the duration) is a warning.

Choose by the relation that carries the identity. If it is absolute speed or a snap, keep speed (signature mode). If it is a proportion, such as a reveal at four fifths of the piece, a uniform change keeps the proportion and signature mode moves it; use uniform, or redesign the lead-in so the proportion holds. If the comparison reports a lost or added pulse, the rhythm changed: fix the timeline, not the tolerance.

`scripts/signature_timing.py compare A B` compares two animations or two saved measurements without retiming.

## 5. Duration from travel, area and viewing scale

Derive each duration from the movement: the distance travelled at the viewing size, the area that changes, the task and the scale. Compare entry, exit and in-place cases at real speed, and let an exit be shorter than an entrance. Start from ranges you will test, not constants: a few pixels of nudge inside a small mark reads in a fraction of a second, a reveal across a large lockup needs several times that. Recover the logic of a dynamic-duration system instead of substituting a platform-wide constant, and re-measure at each size because the same travel is fewer pixels on a phone.

## 6. Rhythm as a sequence you can transfer

Reduce a repeated design to an ordered sequence of relative sizes and intervals (`rhythm.pulse_lengths_fraction` and `intervals_fraction`), then vary the sequence by omission, reversal or scaling. This makes rhythm portable to another length without repeating the literal outline.

## 7. Loops, seams and endings

- A loop closes with explicit periods and phases; check speed as well as position across the wrap, and avoid repeating the endpoint (`repeated-endpoint` in the report).
- Hide a reset or construction cut only behind real cover (occlusion, darkness, a transition that conceals), and restore every dependent state: shadows, reflections, trails, labels.
- An ending can recreate the start causally (emptying, closing, returning, handing over the active state) and leave a readable consequence before the next cycle. Watch several repeats to see whether the reset strengthens or undermines the meaning.
- Inspect stable regions across cycles: anything meant to stay still should not change.

## 8. Repeat frequency

A first-run sting and a control animated every time it is used are different jobs. Test the flourish at the expected repeat frequency and context. Keep the full signature for first use or rare moments, and use a shortened or suppressed variant for repeated use, while retaining stable interaction and semantic feedback. A loading mark may play the signature once and then settle.

## 9. Sound, where there is sound

Choose synchrony, anticipation, counterpoint or silence for the relation between the audible and visible event, and compare phrase-level alternatives. Keep a meaningful sonic relationship in the short form (a hit on the identity moment, a rest where the rhythm has one), and make a muted version carry the same identity.

## 10. Review frames chosen from events

Pick review frames from the measurement, not from habit: first ink, peak motion, identity, settle, final, plus a quiet, a dense and a harsh-output case. Lay them out with `mark_size_ladder.py sheet` or compare variants side by side. A hero frame does not stand in for the system.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| The brand is not there in the short form | signature arrives late or is cut | measure `identity_s` and move or protect the window |
| The short version feels twitchy | uniform speed-up of a snap | use signature mode, or shorten the lead-in and hold |
| Identity appears only at full size | small-size identity later | look at `small.identity_s`, enlarge or simplify early frames |
| The rhythm sounds different | a pulse dropped or evened out | compare `pulse_count` and the rhythm distance |
| A visible hitch each loop | repeated endpoint or speed jump | check `loop_seam`; drop the duplicate frame |

## Completion checks

- [ ] The identifying relation is named and was tested by removing or compressing elements.
- [ ] Long and short forms were measured, and event order, rhythm and identity position were compared.
- [ ] The smallest faithful duration is known, and no variant is shorter than it.
- [ ] Identity was checked at the smallest size and by people, not only by the measure.
- [ ] Repeat frequency, loop seams and the muted version are handled.

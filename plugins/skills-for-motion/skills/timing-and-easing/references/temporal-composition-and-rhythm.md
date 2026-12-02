# Temporal Composition and Rhythm

> **Load when:** preparation, action, response, holds, overlaps, stagger, impact pauses, exposure cadence or editorial timing must form a readable phrase.

## Compose named events rather than a row of durations

Break the sequence into the events that carry meaning: preparation, action, contact, response, recognition, hold, recovery and transition. Rhythm comes from their relationship, not from forcing every layer onto one grid.

Use regularity to create expectation and break it when emphasis, surprise or suspension requires. Visual, spoken, musical, physical and interactive events may coincide, anticipate or answer one another; synchrony is one relation, not the default.

## Stagger by hierarchy, origin or causality

Offset related elements when order helps the group read. Choose the origin from the actual relationship: information priority, spatial source, reading direction, wavefront, attachment or trigger.

Control delay, overlap and total group duration together. A useful per-item delay can become an unreasonable serial wait as item count grows. Cap, group or overlap the sequence when the last item arrives after the group has stopped reading as one event.

`../scripts/choreography_timeline.py` can locate overlap spans and concurrency. It cannot decide whether the relationship should be simultaneous or staggered.
## Treat hit-stop as a scoped temporal operation

At an impact or decisive contact, a brief hold can increase perceived force by interrupting expected movement. Decide exactly what pauses: the struck subject, attacker, camera, particles/effects, simulation clock, audio or only the rendered exposure.

Do not globally freeze unrelated input or processes by accident. Define how each paused clock resumes and whether attached motion is held, catches up or restarts from the contact state.

Compare the event with and without the hold at actual playback. If the pause adds latency without a clearer contact, remove it. `../scripts/exposure_schedule.py` can lengthen or insert an authored rendered-state exposure; realtime timescale ownership remains a host/system decision.

## Build explicit exposure schedules

When motion uses held drawings, stepped states or repeated rendered frames, give each visible state an explicit interval. Preserve meaningful state boundaries and merge adjacent identical states only when no semantic or transition boundary would be lost.

`../scripts/exposure_schedule.py` validates monotonic schedules, can merge unchanged adjacent exposures, analyse presentation intervals and quantise durations to a coarser authored timebase while distributing error across the sequence.

Constant-rate delivery may still repeat encoded frames. Deduplicating images is not the same as deleting their presentation time.

## Preserve phrase structure through editorial change

When a cut changes, motion timings must follow the exact current shot/clip range rather than stale timestamps. Preserve rational frame/timebase semantics, range inclusivity and the identity of the cue or motion attached to the shot. A retime may require re-authoring anticipation, impact, hold and settle, not merely scaling all key times.

Foundations does not perform a full editorial reconform. It owns the requirement that finite timing, state continuity and important boundaries survive the conform and are rechecked on the exact revised cut.
## Review phrase-level density

Watch the whole phrase repeatedly before polishing a local ease. Locate accidental simultaneous peaks, dead zones, weak recognition holds and recovery intervals that disappear under speed.

When interaction is involved, distinguish startup/tell, active/contact and recovery windows. Visible feedback must correspond to the actual mechanical state, not announce a hit or completion before the system reaches it. Use simulation time or a declared frame/timebase so those windows remain meaningful across displays.

## Diagnose rhythm failures

| Symptom | Inspect | Repair |
| --- | --- | --- |
| stagger fragments one group | total phrase time and origin | regroup, overlap or cap offsets |
| impact feels soft | contact frame, approach spacing and pause scope | compare scoped hit-stop and contact response |
| repeated frames change export duration | state exposure versus file count | preserve explicit presentation intervals |
| edit trim ruins anticipation | cue ownership and current cut range | migrate/rebuild phrase around the new boundary |
| animation says “hit” before mechanics | tell/active/contact windows | align visual event with the real state |

## Completion

Temporal composition is resolved when events form an intentional preparation-action-response structure; stagger and concurrency preserve grouping; impact holds have explicit clock ownership; exposure schedules preserve state time rather than image count; interactive windows align with actual mechanics; and editorial changes migrate or rebuild the phrase without hiding boundary changes.
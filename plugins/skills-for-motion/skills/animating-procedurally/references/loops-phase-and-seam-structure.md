# Loops, Phase and Seam Structure

> **Load when:** building a cycle from periodic parts, checking that a loop closes across its wrap, choosing or cutting a loop length, scrolling tiled layers, staggering phases across many loops, or deciding how a delivered loop should repeat and stop.

Contents: decide the loop's job; construct the period; sample and close the wrap; randomness and populations; tiled layers; seam treatments; many loops at once; delivery; failure signatures; completion checks.

## Decide the loop's job first

| Job | Treatment |
|---|---|
| ambient texture behind content | a seamless loop, low amplitude, no recurring focal event |
| an ongoing process (loading, listening) | loop only while the process is true, then settle on the outcome |
| decoration or identity | play once or a few times and rest; a permanent loop costs attention every second |
| an accumulating field (growth, drawing) | it need not return; give it limits, clean-up and a composition over time |
| a physical cyclic display | a fixed number of phases per revolution (below) |

A seamless loop is not automatically right for something people see repeatedly at the edge of attention. Decide play count, pause and stop behaviour with the loop.

## Construct the period

Give every periodic part an explicit period and phase. Parts with rational periods realign after their least common multiple: 3, 5 and 7 second cycles realign at 105 s; prime durations do not mean "never synchronises", only "synchronises late". Three equal pulses offset by a third of a cycle share one period.

Run `scripts/loop_phase.py spec.json` with `{"mode": "components", "components": [{"frequency_hz" or "period_s", "phase_cycles", "amplitude", "waveform"}], "loop_duration", "fps", "max_loop_s"}`. Give frequencies as decimal strings ("0.75") to read them exactly. The report gives:

- `common_period_exact` and `common_period_s`, and the cycles each part makes in it;
- for a requested `loop_duration`, whether each part closes and, if not, the nearest closing frequency (never zero cycles) and the change in per cent, so you can choose between nudging frequencies and changing the duration;
- with `fps`, whether the duration is a whole number of frames (FAIL `frames-do-not-divide` if not), the summed signal's wrap step against its inner steps, and velocity and acceleration at both ends of the cycle;
- WARN `quasi-periodic-in-practice` when the parts only realign after longer than `max_loop_s`: either round the periods to a shared base or treat the motion as deliberately non-repeating.

Build loops with closing parts from the start: `procedural_motion_builder.py oscillator --terms amp:freq:phase,... --duration 2 --fps 30 --loop` refuses terms that do not complete whole cycles, and `loop-noise` builds seamless variation from whole harmonics. For a noise field use `noise_field_render.py render --loop-frames N`, which wraps the time axis so frame N equals frame 0 in value and slope.

## Sample and close the wrap

Sample open: frames at t = i / fps for i from 0 to N - 1. The frame after the last is the first. A final frame equal to the first shows the opening state twice per cycle, a visible hitch.

For sampled channels from any source run `scripts/loop_phase.py` with `{"channels": {"name": [values]}, "fps", "convention": "open" | "closed", "options": {"name": {"wrap": 360, "kind": "quaternion", "carry": true, "repeats": 10}}}`:

- the wrap step is compared with the median inner step: a FAIL `position-pop` above twice the typical step, a WARN `speed-dip-at-wrap` under half (a near-duplicate frame or an ease to rest), a FAIL `repeated-endpoint` for an exact duplicate;
- an `acceleration-kink` warns when position closes but the change of speed at the wrap is far larger than inside the loop. Matching position with different speed still pops;
- `wrap` treats angles modulo a turn; `kind: quaternion` ignores sign flips and reports them separately;
- `carry: true` is for state meant to accumulate (a position, a counter): it reports the drift per cycle and after `repeats` cycles. Reset carried state behind cover, or let it accumulate only when the design wants a journey.

Lighting, camera, material, texture and secondary systems must close too; check each, not only the hero transform.

## Randomness and populations

- Use periodic noise, seeded tables indexed by phase, or a state reset designed for the seam. Random draws must be keyed (by element and cycle), never by draw order, or a generator consuming a different count per frame will drift.
- Births and deaths must balance across the seam: a particle born near the end must exist in the opening frames with its age carried, or the population pops. Build lifecycles on the loop period.
- Locomotion and other multi-part cycles close when every part is a function of one shared phase: contacts, root travel, vertical bob, counter-rotation, head stabilisation and attached parts. Check planted feet do not slide and that no part runs on its own unrelated cycle.

## Tiled layers

For layers scrolling at constant speed over a tile, travel in one loop (speed times duration) must be a whole number of tiles. Run `scripts/loop_phase.py` with `{"mode": "tiles", "loop_duration", "layers": [{"name", "tile_width", "speed"}]}`. It reports which layers close, the closing speed for each that does not, the parallax ratios before and after snapping (snapping layers one by one can break the depth read), a WARN `large-speed-change` when a snap would change speed by more than a quarter, and the shortest duration that closes every layer as it is. The tile image must also match its own opposite edges; this mode checks travel only.

## Seam treatments

| Treatment | Use when | Check |
|---|---|---|
| exact closure | the motion is built periodic | value, speed and acceleration at the wrap |
| reset behind cover | a reset is unavoidable and real occlusion, darkness or a concealing transition exists | every dependent state (trails, shadows, reflections, labels) is restored before it reappears |
| overlap cross-dissolve | a non-periodic capture must repeat | the blend interval and new cycle length; doubled structure, alpha, luminance and texture motion during the blend |
| ping-pong | the motion is reversible (sway, breathing) | turnaround exposures; no doubled endpoint; no one-way cues (impacts, emission, speech) |
| cut at a return frame | a longer capture or generation contains a near return | motion direction, speed and accumulated state around the cut |

For a cut, run `scripts/noise_field_render.py measure --frames-dir frames/ --return-window 0.35 --fps 24`: it lists the late frames closest to the first with their time and mismatch. Pixel closeness only proposes a cut.

## Many loops at once

A field of recurring actions can reward roaming attention when phases are staggered so loops never pulse together and each loop stays clear on its own. Check the whole field for accidental beats: `seeded_instancing.py classes` reports phase synchrony per class (0 spread, 1 in step). Vary a recurring unit on purpose when repetition should build expectation.

A physical cyclic display (zoetrope, strobed sculpture) needs N phases per revolution and a rotation rate such that rate times N gives the viewing frame rate; registration, slit or strobe width and the viewer's position set whether a stable moving image appears. Prototype the optical relation before scaling, and treat strobing at 15 to 25 flashes a second as acceptable only when the user has accepted the risk for a stated, warned context (constraint 10); anything shown on a screen is still screened as the root's access rule says.

## Delivery

Repeat behaviour depends on the container and host: a GIF's loop field, an APNG play count, a video player's loop flag. A long final delay is not a guaranteed permanent hold. Decode the delivered file (`frame_manifest.py check`) and inspect timing, holds and the seam on the real frames, then watch several cycles in the real surroundings and note when the recurring focal event lands. From what you see, shorten, quieten later cycles, rephase, stop after N plays, or replace the loop with a single transition.

Emphasis that recurs ("new", a pulse) depends on the age of the event it marks, not on how long the loop has played; decay it after its useful window and show the settled state on revisit.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| A hitch every cycle | last frame repeats the first | sample open; drop the duplicate |
| Smooth position, visible pop | speed or acceleration differs at the wrap | match derivatives; check `acceleration-kink` |
| Loop slowly drifts | carried state or order-keyed randomness | reset behind cover; key draws by element and phase |
| Layers stutter at the wrap | travel not a whole number of tiles | `tiles` mode; choose a common duration |
| Two loops spike together | shared or harmonically related phases | stagger phases; check synchrony |
| Source closes, delivery pauses | container or host loop semantics | decode the delivered file; set the play count |

## Completion checks

- [ ] Every periodic part has period and phase; the common period and frame count came from `loop_phase.py`.
- [ ] The wrap was checked on real samples for position, speed and acceleration, in every closing system.
- [ ] Random draws and populations are keyed so they close; carried drift is intended.
- [ ] The delivered loop was decoded and watched for several cycles in context.

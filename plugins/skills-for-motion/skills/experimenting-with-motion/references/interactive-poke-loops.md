# Interactive Poke Loops

> **Load when:** designing short input-to-response loops that invite repeated play (poke, drag, hover, press), testing how a responsive element behaves under abuse, or iterating a work with a reviewer by showing them small versions.

## Define the playful cause

Specify what the poke does, physically or graphically, and why the response is satisfying. Acknowledge the input immediately; any secondary flourish follows after the control has been acknowledged, never before. Keep state reversible so play cannot trap the interface or the user.

## Build a bounded response

Map input to deformation, force or state with explicit bounds: a dead zone for small unintended contact, a limit on travel, an overtravel that gives and returns, and a settle. Preserve continuity under rapid repeated pokes and retargeting: when a new input arrives mid-response, carry position and velocity into the new response; restarting from rest reads as a glitch. Add procedural variation only within limits you state: a range for each varied parameter that keeps the subject recognisable and the frame within its time budget, checked at both ends of the range.

`python experimental_motion_builder.py poke-loop --compress 0.82 --overshoot 1.08 --duration 0.7 --frames-dir poke/ --gif poke.gif --sheet poke.png` makes a loopable response rough with the key times 0, 0.18, 0.58 and 1 (rest, compress, overshoot, rest) as an SVG and as frames, so the response can be looked at, measured and compared before it is built.

To test the physics of a response, model it as a driven element and sweep it: `python driver_response.py sweep --zeta 0.35 --omega 18 --range 0.1,2.0,8 --snr 20 --loss zero`. Read the overshoot and settle time (are they the personality you chose?), the saturation above which more input stops adding response, the amplification of a spike (how much a sudden extra poke is magnified), and the settle after the input stops. A response whose spike amplification is large and whose settle is long accumulates energy under rapid pokes.

## Design repeated play

Vary the secondary response subtly, or reveal deeper behaviour after repeated interaction if it adds delight. Never punish a tiny input with a long unskippable loop. Pause ambient or playful motion when the element is inactive, off screen or the viewer prefers reduced motion. Keep the essential action separate from optional toy behaviour: the task must complete without playing, and essential access must not depend on hover.

## Test the abuse cases

Rapid alternating input; several pointers at once; cancellation mid-response; release outside the bounds; resize during a response; a long session. Watch for energy accumulation, drift away from rest, and visual clipping at the bounds. Record each as pass or fail on the real build; the sweep above covers only the model.

## Poke the reviewer: direct feedback loops

A reviewer is also a poke loop. Show the right artefact at the right moment (a still for composition, a motion sketch for timing, the built thing for feel); ask a narrow question; keep versions cheap. Change one high-leverage thing first. Preserve their language: a phrase such as "too eager" defines a behaviour, so translate it into visible consequences (a longer anticipation, less overshoot) and show the result. End each loop in an artefact, not in notes. Watch for false consensus (agreement with a version that does not answer the question), and recognise the decisive comment: the one that reframes the problem rather than adjusts a value. Translate feedback into the smallest suitable change to a region, layer, path, pose, timing rule or relation, and keep the strengths that were not mentioned.

## Failure signatures

| Seen | Cause | Correction |
|---|---|---|
| A flourish runs before the control responds | secondary before acknowledgement | acknowledge first |
| Energy builds under rapid pokes | unbounded response | check spike amplification and settle; bound |
| The element jumps on a second poke | restart from rest | retarget with carried velocity |
| Play blocks the task | toy behaviour in the essential path | separate and make optional |
| Hover-only access | no equivalent for touch or keyboard | provide one |
| Feedback lost in notes | no artefact at the end of the loop | show the revised version |

## Completion checks

- [ ] Input and response are directly mapped, and bounded.
- [ ] Rapid repeated and cancelled input stay stable on the real build.
- [ ] Playful behaviour is optional relative to essential task semantics.
- [ ] Each reviewer loop ended in a revised artefact.

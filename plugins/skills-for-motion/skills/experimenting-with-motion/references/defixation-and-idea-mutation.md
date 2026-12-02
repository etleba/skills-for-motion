# Defixation and Idea Mutation

> **Load when:** the first solution arrived too easily, options differ only in surface, a concept needs materially different mechanisms, routes are being combined, or two useful demands seem to collide.

Fixation is the pull of the obvious answer: a favoured example, a category default, the way the brief's own field usually does it. Defixation is making a materially different mechanism visible before the first one hardens. A mutation is a device that produces a prompt for making; it is judged on the picture it produces, not on the number it changed.

## Procedure

1. **State the live proposition.** One sentence: what causes the change, and what the viewer should understand. Write the invariants of the brief, which stay fixed while the means change.
2. **List the assumptions of the obvious direction:** material, scale, camera, causality, gravity, typography, rhythm, interaction, order of events, who acts on whom.
3. **Choose one or two to mutate** with the devices below. Change one axis at a time to learn which mechanism matters; combine axes to look for emergent directions.
4. **Make each result visible.** Draw it, block it, render it. `python mutation_series.py series` renders a lineage of mutants of a renderable concept; for anything else make a rough by hand.
5. **Compare on the pictures.** `python variant_sheet.py compare` separates a change of mechanism from a change of surface.
6. **Keep the useful anomaly** long enough to find what makes it interesting, then carry the rule forward rather than restoring the default.

## Devices

| Device | What it does | Example in motion |
|---|---|---|
| Inversion | flips the assumption to see what it protects | the object waits and the world arrives; light is the thing that moves |
| Substitution | replaces the carrier of the idea | a chart that is a tide, a loader that is weather |
| Scale extremes | pushes to a thousand times larger or smaller, instant or slow | the same action in one frame and in thirty seconds |
| Order reversal | plays cause and effect in the other order | consequence first, then the cause that explains it |
| Role reversal | swaps who acts and who is acted on | the cursor follows the element |
| Constraint change | relaxes or tightens one rule | no gravity; one colour; one second |
| Collision with an unrelated domain | treats this subject like another | a transition built like a tide table |
| Impossible physics | breaks a rule the viewer knows | water that climbs; a shadow that arrives early |

`python mutation_series.py mutate --input concept.json` applies the operators that a record supports: `multiply` and `add` on numbers, `toggle` on a boolean, `choice` among values (always off the current one), `set`, `swap` two fields (role reversal), `invert` (a boolean, a number's sign, a direction word) and `extreme` (to the declared end of a field's domain). A mutation that touches a field named in `keep` is refused, one that leaves a declared `domains` range is refused, and a missing field is an error. Use `invert` and `phases` to list the opposite of each constraint, or the relation of two oscillators over a cycle, as prompts.

## Reference families before the favoured example

Before applying a favoured example, search independent reference families (different fields and media, not variations of one look), abstract the relationships each uses (what moves relative to what, what holds, what answers what), and make structural opposites of the favoured example. Apply the example last. A reference is a source of mechanism; copying its surface is the fixation.

## Independent territories and successive mutation

Start from several genuinely independent creative territories (different causal models, not different palettes). On the promising fragments of each, apply successive mutations of different kinds. `mutation_series.py series` grows `depth` generations of `branches` children (both set in the concept file's `series` section, not on the command line; defaults 2 and 3), each from a pool of mutations, never mutating the same field twice in a row on one lineage, and writes `lineage.json` with each node's parent and change, so you keep only enough parent context to know what changed. Then regroup by the concept that resulted, not by the starting territory, transfer useful discoveries between branches by hand, and turn the strongest result into a visible rough.

Read the series report: each node has a verdict against its parent. `changes-the-motion` means its timing, speed, path or size profile moved; `cosmetic` means only colour or edge statistics moved; `no-visible-change` means the mutation did nothing. A series dominated by `cosmetic` has varied the surface. Change the pool.

## When two demands collide

Two useful demands sometimes seem incompatible: legible and surprising, fast and calm, brand-safe and strange. Do not average them.

1. State the specific collision in one sentence.
2. Test the hidden assumptions behind each demand.
3. Separate differences of context, scale and sequence (the demands may apply to different places, sizes or moments) from a real trade-off.
4. Preserve both demands and explore a third construction: calm structure with a fast accent, strange motion inside a safe frame.
5. If they cannot both be met, choose the priority, inspect what the choice costs, and say so. A bland midpoint is not a solution.

## Reframing the mechanism

When a tension will not resolve, change the mechanism that could achieve the effect. Name the outcome the audience should have, name the conflicting assumptions, propose another interpretation (the loading state is a gesture; the error is a weather change), make a small visual or interactive trial, and revise the interpretation from what the trial shows.

## Combining routes

Combine routes only when they can serve one visual proposition, one motion mechanism and one construction approach. Write the sentence the combination expresses and make one frame of it. Reject combinations whose metaphor, scale, light or type conflict; a pile of favourite effects is not a direction. Hybridise only compatible mechanisms; averaging every idea removes the character that made each worth keeping.

## Novelty traps

A candidate is not strong because it is unfamiliar. Ask whether the mutation changes meaning, perception, interaction or tone in a way the work can use. Randomness is a search tool, not a design hypothesis: name the hypothesis behind each candidate, and curate against the thesis. Reject category clichés even when polished. When many generated variants look alike, `instability_probe.py cluster` groups them and keeps one of each kind.

## Failure signatures

| Seen | Cause | Correction |
|---|---|---|
| Five options, one mechanism | surface variation | change the causal model; read the verdicts |
| A mutation has no visible effect | wrong field, or hidden by a clamp | read `no-visible-change`; mutate another |
| Every branch converges | pool too narrow | add devices; new territory |
| Favourite example reappears | applied before the opposites | make opposites first |
| A compromise nobody likes | demands averaged | find a third construction or choose |
| A strange idea dropped too early | failure discarded before diagnosis | keep it until classified |

## Completion checks

- [ ] The proposition and the invariants are written; the mutated assumptions are named.
- [ ] Alternatives differ in governing mechanism, confirmed on the rendered pictures.
- [ ] Mutations kept the invariants; refused edits were fixed, not forced.
- [ ] Selection records what was learned, not only a preference.

# Divergent Visible Roughs

> **Load when:** making several visibly different roughs quickly, choosing the cheapest test that can disprove the riskiest assumption, or deciding whether options are different enough to be worth comparing.

A rough is an instrument: it exists to answer one question, so it should spend nothing on variables that are not under test. It may be deliberately ugly. A rough is not a style frame: a style frame must already work as a still at delivery scale; a rough only has to expose a temporal mechanism.

## Procedure

1. **Name the riskiest assumption** (the one that, if false, sinks the direction) and the cheapest test that could show it false. Spend effort there, not on the part you already trust. When the core read or a production test fails again after a revision, change the direction rather than polishing it.
2. **Cross the design axes that matter** with the conditions that decide the outcome: performance of the subject, camera, beat structure, output size and medium. Explore cheaply across the whole cross, then constrain the promising families through representative production tests. An axis that does not change a decision is an accessory; drop it.
3. **Make three or more roughs that differ in governing mechanism**, with enough temporal range to show the mechanism (not a hero frame). Label each by mechanism ("answers on the next beat", "collapses from the edge"), never by adjectives such as "cool" or "premium".
4. **Make them quickly, at the cheapest fidelity that answers the question.** `python experimental_motion_builder.py sketch|phase|transform-study|poke-loop` makes motion sketches, interference studies, transform alternatives and input responses as SVG and as real frames (`--frames-dir`, `--gif`, `--sheet`); `glitch` perturbs an image or every frame of a folder with a seed. Thumbnails, strips, proxy geometry, crude type and small code prototypes serve equally.
5. **Compare them on measurements first.** `python variant_sheet.py compare --variant A=a/ --variant B=b/ --variant C=c/`. Each pair gets a structure distance (timing, speed, path and size profiles) and an appearance distance. A pair whose structure distance is within the noise floor but whose appearance differs is a **cosmetic variant**: a palette swap called a concept. `--replicate A:A2` measures the floor from two renders of one variant with different seeds. Labels that are adjectives, and missing labels, are flagged.
6. **Review side by side at one duration and scale.** `python variant_sheet.py sheet --variant ... --diff-against A --output sheet.png` lays variants in rows with every column at the same time, plus an amplified difference row. Judge against intent, readability, distinctiveness, extensibility, production risk and failure conditions. Numbers organise the critique; they do not choose.
7. **Promote only what survives a difficult state.** Carry forward the rough's defining mechanism explicitly so polish does not erase it, and carry the reusable decision rule from a rejected rough rather than every exploratory branch.

## Measured fields to read

`python variant_sheet.py measure` writes, per variant: first change, peak and settle times, moving time, holds, mean motion energy, peak speed, path length, flash transitions, and the nearest-neighbour structure and appearance distances. These are the scores that `candidate_pareto.py` ranks, so the comparison in the critique reference stands on the frames.

## Choosing what to vary

| Vary | When |
|---|---|
| causal model (what makes it move) | the idea itself is in doubt |
| spatial path or choreography | the staging is in doubt |
| temporal rhythm and holds | the feel or the reading is in doubt |
| material response | the physicality is in doubt |
| camera logic | the viewer's position is in doubt |
| transformation language | the continuity is in doubt |
| graphic grammar | the system around it is in doubt |
| interaction | the control is in doubt |

Vary only what the question needs. Keep unrelated variables fixed whenever comparison requires isolation; comparing candidates that differ in several unrelated ways and inferring cause from the result teaches nothing.

## Failure signatures

| Seen | Cause | Correction |
|---|---|---|
| Days spent polishing the first idea | no alternatives yet | make three roughs first |
| Colour or palette swaps called divergent | surface variation | read `cosmetic-variant`; change the mechanism |
| A winner chosen from a hero frame | no temporal range | review the roughs at speed and at a hard state |
| Candidates differ in many ways | variables not isolated | fix everything except the question |
| Roughs polished until they look final | fidelity above need | stop at the answer |
| Labels like "premium" | adjectives, not mechanisms | label by mechanism |

## Completion checks

- [ ] The riskiest assumption and its cheapest test are written.
- [ ] The roughs expose materially different mechanisms, confirmed by `compare`.
- [ ] The comparison controls unrelated variables.
- [ ] The selected direction survives at least one difficult representative condition.

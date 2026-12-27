# Phase 9: review

Judge the finished piece as a stranger would, repair at the cause and close the gates. It ends at the `review` stop, the last one.

## Look

Watch the integrated piece at intended playback speed, size and surface. Inspect the states most likely to fail: the densest composition, the smallest size, first and repeated viewing, the loop seam, the first and last frames, interruption, crops and aspect variants, silent playback, and any requested reduced variant. Separate mechanical defects from narrative and art-direction defects. Put the hardest frames, not the prettiest, in `review.md`: each one by name, with its frame number, at delivery size.

Go through the [showcase](showcase.md) tests on the delivered file and record each with what you saw. Then check the work against the [core three](core-three.md) floors.

## First-time viewers

Give the delivered file to two viewers who have seen nothing: separate contexts, or people. Each gets the file, the placement and the questions, and nothing about the brief, the concept, what worries you or what another viewer said. Save each answer in `09-review/viewers/`.

```text
You are seeing this for the first time, where it will really appear: <placement>.
Watch <file> once at normal speed, muted, before anything else; then with sound; then step through it.
Say in your own words, with times:
1. What is this, who is it from, and what does it want me to do?
2. What happens in it, moment by moment?
3. Which moment do you remember?
4. Where would you have left, or stopped paying attention?
5. What confused you, looked wrong, or didn't match the words?
6. What would someone who does this for a living object to?
Say what you could not judge. Do not suggest fixes. Do not look for other files.
```

- **Two viewers name the same thing:** it is real. Repair its cause at the earliest responsible layer, even when that means redoing a shot. Adjusting the symptom brings it back next round.
- **One viewer names it:** look at those frames at size, or measure them, before changing anything. Viewers working from stills misread some frames.
- **A trade objection:** check it against the sources in `ingredients.md`, or a new one.

**Three rounds at most.** A round is two fresh viewers, the repairs and a new render. Never reuse a viewer, because the second look is no longer a first. After the third round, stop: give the person the piece, what is still open and what you recommend.

**End on a look, not on a repair.** A repair that changes what happens on screen can add a fault of its own. When the last round made one, give the new version to one more fresh viewer and pass on what they say. That look is a report, not another round.

With no way to get a fresh viewer, add a `first-time viewers` row to Not run in `project.md` and say so at the stop.

## Routes

In the route table, **When** is `always` or the trigger that makes the route a live decision. **Raise** is the decision to put to the skill, with the reference to read for it. **Run** lists the scripts that decision drives, on real project inputs. An `always` reference is read in full; every other reference is read, or skipped with a reason in the receipt. Record every conditional route below in `project.md` as loaded or skipped, with a reason.

| When | Skill | Raise | Run |
|---|---|---|---|
| always | `directing-motion` | causal critique, hard-gated selection → `critique-selection-and-convergence` | `critique_triage.py` on the observed findings; `handoff_matrix.py` with every deliverable and its hash |
| always | `developing-visuals` | revisions as the smallest edit that owns the problem → `revision-and-redlining` | `design_drift_overlay.py measure` against the previous version |
| always | `developing-looks` | signature drift against the reference frames → `look-lock-display-proof-and-handoff` | `look_lock.py signature` |
| always | `coordinate-motion` | the delivered files at the size they are seen, and the five review channels (Working practice) | `review_sheet.py` with `--view-width` and `--count` on each delivered file, into `09-review/sheets/`; `workspace.py hash` with `--verify` |
| always | every skill loaded in this project | its constraints reminder and completion standard | its own checks, re-run on the delivered candidate |
| visible alternatives with real trade-offs remain | `experimenting-with-motion` | requirements, Pareto, weights and sensitivity → `critique-learning-and-convergence` | `candidate_pareto.py`; it filters, it does not choose the art |
| a claim about what viewers notice, understand or feel | `directing-motion` | the construct and the evidence collected → `audience-perception-and-research` | report untested viewers as `NOT RUN` |
| accessibility was requested | `making-motion-accessible` | conditions, scenarios, evidence kinds → `representative-conditions-and-inclusive-review` | report people and devices not tested as `NOT RUN` |

## Repair at the cause

Give each observed finding one of `critique_triage.py`'s layers. It ranks findings with earlier layers weighted higher, but it does not invent them. Repair at the earliest layer and re-run every downstream phase the repair invalidates.

| Layer | Re-enter at |
|---|---|
| strategy | `brief` or `arc` |
| narrative | `arc` or `storyboard` |
| composition | `lookdev` |
| timing | `experiment` and its lock, or the specialist that owns the timing |
| motion | the specialist that owns the motion |
| render | `rendering` |
| polish | the owning specialist, or `lookdev` |

Show the delivery and record acceptance.

## The closing gate

This proves the routed artefacts exist and are filled in, every stop has a recorded answer, every builder left a receipt for every skill it owed, accepted deliverables still match their hashes, a raster route has its manifest and requested accessible forms exist. It does not replace visual judgement, factual review or the user's approval.

```bash
python3 "<CM>/scripts/workspace.py" check "<WORKSPACE>"
```

A phase marked `done (existing)` in the Phases table is waived and reported with its evidence.

## Quality bar

Avoid generic template motion, one animation applied to unlike objects, arbitrary bounce and overshoot, motion added only because a property can animate, excessive 3D, glow and gradients doing the work of design, impressive simulation without art direction, fake interaction, desktop-only components presented as production-ready, and shallow use of the skills.

Prefer a strong, specific concept, purposeful movement, excellent timing, meaningful continuity, deliberate restraint, specialist craft and surprising but intelligible ideas. The result should feel as though several excellent specialists made one piece together.

## Output contract

A complete run produces:

1. a filled project card with route, thesis, route decisions, specialists and ledger;
2. curated ingredients and a user-corrected interpretation;
3. three genuinely different directions and the selected or mutated one;
4. at least three visible roughs, a contact sheet, the comparison and the plan lock;
5. approved style frames proven at delivery sizes and themes, with a quality review;
6. at least one moving experiment, a temporal sheet, the design change it caused and an approved lock;
7. each selected specialist's outputs, a passing receipt for each skill and a passing handoff matrix with recorded hashes;
8. editable renderer source and validated frames or a native build;
9. decoded, compared final files and a delivery note, plus any accessible forms the user requested;
10. a final review, with every finding resolved, accepted with a reason, or listed as `NOT RUN`.

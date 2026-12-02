# Exploration Matrices and Style Wedges

> **Load when:** alternatives are being generated, compared or narrowed; someone asks whether two directions are really different; a single uncertain parameter needs a range and a failure edge; or it is time to decide whether to stop exploring.

## Contents
- Build the matrix
- Keep it structural
- Explore cheaply, then constrain
- Mutation rounds across territories
- Wedges for one uncertain variable
- Combining, reframing and collisions
- Stopping, pivoting and choosing
- Small viewer tests
- Failure signatures
- Completion checks

## Build the matrix

An exploration matrix crosses **design axes** with the **conditions the work must survive**, so each alternative is judged where it can fail and not on its hero frame.

| Work | Axes (rows) | Conditions (columns) |
|---|---|---|
| Character | proportion, silhouette, centre of gravity, costume architecture, line, material, expression range, motion affordance | neutral, acting, action, crowd, extreme camera, smallest size |
| Environment | landmark, circulation, scale, shape grammar, depth, value, weather, light, material, dressing | establishing, dialogue, chase, transformation, reuse |
| Motion design | type role, image role, transition logic, rhythm, dimensionality, texture, sound relationship, end card | each beat, each delivery format and aspect |

Write the matrix as JSON (`axes` with `class` and `levels`, `conditions`, optional `base`, `limit`) and run `scripts/exploration_matrix.py plan --spec exploration.json --output plan.json`. The plan keeps cosmetic axes at their base level, keeps a covering subset when the full set exceeds `limit` (every level of every structural axis appears, and the rest are spread apart), and lists the cells to render with their file names. The input contract is `assets/exploration-matrix.schema.json`.

After the cells are rendered into one folder, `scripts/exploration_matrix.py sheet --plan plan.json --frames cells/ --output sheet.png` lays them out at one scale with the exact parameters beside each row. Missing cells are named on the sheet and in the report; mixed native sizes are flagged, because a smaller render looks cleaner than it is. The sheet compares; it does not choose.

## Keep it structural

A useful set contains **competing hypotheses**. "The same character with twelve jackets" is not twelve directions when proportion, silhouette and performance affordance never change. Mark each axis **structural** (changes a governing idea: mass hierarchy, axis, construction, causal model, camera logic, rhythm, medium) or **cosmetic** (palette, trim, surface, renderer). `plan` returns FAIL when no structural axis varies, and WARN when cosmetic axes outnumber structural ones.

Once candidates are drawn, confirm the board is made of alternatives. `scripts/variant_board_manifest.py board.json` (contract: `assets/variant-board.schema.json`) checks that each variant has an id, the required parameters, existing proof images that decode and share one size, a SHA-256 for each proof, and that structural parameters vary. It also measures layout (a 16 by 16 grid of CIE L*) and colour (mean CIELAB) distances between the first proof of each variant, and warns when two proofs are near-identical. A learned-feature distance is not computed. Thresholds are flags to look, not verdicts; when comparing outputs, state the representation (layout, colour or learned features), the comparison set and the normalisation, and read each distance against the similarity or distinctiveness you intended.

## Explore cheaply, then constrain

Produce several candidates in parallel before refining one: serial refinement builds attachment to the first plausible route and narrows the search. Use the cheapest fidelity that answers the question (written beats, thumbnails, blockouts, frame strips, timing charts, rough comps) and keep roughs cheap enough to discard. Timebox the divergent pass, anonymise candidates when taste is likely to vote early, and add a forced opposite when the set has converged. Then constrain the promising families through representative production tests: the same matrix columns at real size, speed and format. Do not narrow to one candidate before a difficult condition has been tried.

Keep useful discoveries from a rejected direction when they remain coherent in the survivor.

## Mutation rounds across territories

When the aim is to widen the set rather than fill a grid, start from several genuinely independent territories (differing in agent, scale, consequence or dependency), apply a different mutation operation to each promising fragment in successive rounds, regroup by the concept that results, transfer discoveries between branches, and turn the strongest result into a visible rough. Keep only enough of the parent to know what changed.

`scripts/exploration_matrix.py mutate --spec exploration.json` schedules the rounds: each round gives every branch an operation, no operation repeats on a branch, and no two branches share one in a round (it needs at least as many operations as territories, and rounds no greater than operations). It schedules; it does not simulate independent participants, and one author running the rounds should say so. The signs that the rounds are not widening the set are branches converging on one concept after regrouping, operations that only recolour or rescale, and a branch that no longer shows which parent it came from; then reseed from a territory not yet used, swap the operation for a structural one (agent, scale or consequence), and check the board with `variant_board_manifest.py` before the next round.

## Wedges for one uncertain variable

When the direction depends on one uncertain variable (edge softness, value abstraction, detail amount, sharpening, grain, reduction), hold the scene constant and render controlled variants of that variable only. Use the fewest variants that reveal the useful range and the failure threshold, and write the selected range and the conditions that would require adjusting it.

`scripts/exploration_matrix.py wedge --input still.png --param blur --values 0,1,2,4,8 --focal REGION --min-focal-delta 8 --outdir cells/ --sheet wedge.png` renders the cells with exact labels, measures each (change from the original and, with `--focal`, the focal region's value difference from its surround), and reports the first value that falls below the limit. Parameters are `blur`, `levels` (greyscale value groups), `detail`, `unsharp`, `grain` (seeded, so a cell can be recreated), `scale` and `contrast`; `--param2` and `--values2` build a grid of two. Material, light and camera variables cannot be faked on a frame: render those upstream and lay the cells out with `sheet`.

A wedge isolates a variable that will interact with others in production, so a combined proof is still required. The common error is comparing unrelated frames and not knowing why one feels better.

## Combining, reframing and collisions

- **Route combination.** Write the proposed hybrid as one thesis, one motion mechanism and one production approach. List contradictions in metaphor, scale, medium, light and type. Combine only when the hybrid is conceptually stronger and not merely more inclusive of preferences. Remove the route labels and ask whether the frames look like one system.
- **Reframing.** When a tension will not resolve, name the audience outcome wanted and the conflicting assumptions, propose another mechanism that could achieve the outcome, make a small visual or interactive trial, and revise the interpretation from what it showed.
- **Collisions.** When two useful demands seem incompatible, state the specific collision and test the hidden assumptions. Separate differences of context, scale and sequence from a real trade-off, and keep both demands alive long enough to try a third construction. If they truly cannot both hold, choose the priority and inspect the consequence. An average of the two is not a solution.
- **Familiar and novel.** Compare coherent alternatives in the intended context. Keep reliable task behaviour and vary one expressive property that contributes to the direction.

## Stopping, pivoting and choosing

Choose the cheapest test that can disprove the current highest-impact uncertainty, compare structurally distinct options, and pivot when the same core read or production problem fails twice.

- **Continue** when the direction supports the priority beats, is distinctive at thumbnail and sequence scale, survives representative tests and its unresolved costs are understood.
- **Pivot** when core information is still unclear after two targeted revisions, when character and world cannot be reconciled, or when the only route to the look depends on uncontrolled manual exceptions.
- **Stop a branch** when another direction already represents its value, it breaks a hard requirement, review finds a cultural problem, or its cost is out of proportion to its value to the story.
- **Stop exploring** against explicit adequacy conditions: write the perceptual, functional and production conditions a candidate must meet, make a concrete candidate, test it, and continue only where a condition fails or a better question appears. Reopen a settled choice when a new constraint invalidates it. Sunk cost is not a reason to continue.

## Small viewer tests

- **Detection threshold.** To find how big a difference must be before it is noticed, schedule graded two-alternative trials with `scripts/perceptual_trials.py schedule --kind 2afc ...`, record correct or not, and analyse with `threshold`: it reports proportion correct per level, a 75 percent threshold from a logistic fit with a bootstrap interval, and warns on few levels, few trials or a threshold outside the tested range. Detectability is not preference, and it says nothing about whether the difference matters to the task.
- **Emotional vocabulary.** Elicit the domain's own words from viewers, have participants rate representative designs on those scales, and analyse with `ratings`: means, spread, agreement between participants, and a principal-component analysis only when there are at least eight designs and at least as many designs as scales (otherwise reported NOT RUN). Treat components as hypotheses about this sample.

## Failure signatures

| Signature | Likely cause | Correction |
|---|---|---|
| Twelve variants, one idea | only cosmetic axes vary | re-plan with structural axes; check with `variant_board_manifest.py` |
| The winner fails in a late shot | difficult conditions skipped | add the hardest column and re-test the survivors |
| Nobody can say why one option feels better | unrelated frames compared | hold the scene, run a wedge |
| The hybrid has every hero effect and no discipline | favourites combined | write one thesis, mechanism and approach for it |
| Polish on an unresolved idea | stop rule missing | name adequacy conditions or pivot rules before polishing |
| Ratings say nothing | too few designs or ambiguous scales | gather more designs, reword scales, keep the analysis NOT RUN |

## Completion checks

- [ ] Axes are marked structural or cosmetic and the structural ones vary.
- [ ] Every candidate was shown under the hardest condition, at one scale.
- [ ] Board distances show the alternatives differ in more than colour.
- [ ] Wedges name their range, failure edge and the combined proof still owed.
- [ ] A stop, pivot or adequacy rule was written before the last round.

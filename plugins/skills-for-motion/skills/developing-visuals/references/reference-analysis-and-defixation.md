# Reference Analysis and Defixation

> **Load when:** references are being collected, analysed or handed to a generator; every direction keeps converging on one familiar look; or subject research has to turn into visual decisions.

## Contents
- Decompose a reference into mechanisms
- Search wide before applying one
- Make structural opposites
- Research the actual subject
- References handed to a generator
- Tools
- Failure signatures
- Completion checks

## Decompose a reference into mechanisms

"I like this" is not usable. Break each useful reference into the structure that produces the effect and record, in a line or two:

- the exact quality being studied (value grouping, edge distribution, scale contrast, negative space, perspective, mark density, material response, lens, movement, timing or sound relationship);
- the context that produced it (medium, period, audience, constraints);
- what must **not** transfer (the depicted object, the surface motif, the cultural meaning it carries there);
- the experiment it suggests for this project.

Group references by mechanism and not by look: conceal and reveal, compression, repetition, erosion, accumulation, collision, refraction, inscription, transformation. Keep a reference only when its useful mechanism can be written without naming its aesthetic category. Then apply the **image-to-sentence test**: replace every image on the board with the sentence you wrote, and confirm the direction is still understandable. If it is not, the board was carrying taste and not rules. When a reference's effect will not go into words, make a quick copy study of it (a value thumbnail, a trace of its masses or edges) and write the sentence from what the study kept; when the risk is fixation rather than vagueness, put close references aside and start from abstract studies (next section).

A depicted object is not a relationship. A rope in a reference may contribute tension along a diagonal, not rope. The viewer-facing meaning of a reference in its own culture is context, not structure; test it before borrowing it (`visual-thesis-and-world-rules.md`).

## Search wide before applying one

Recently seen examples bias what people design next, even when they intend to differ, and an elaborate prototype attracts loyalty that is hard to set aside. Work against both:

1. **Search by source family:** real-world observation of materials and places; primary historical material; technical and production precedent; adjacent art forms; counterexamples; audience and context evidence. A search inside one discipline returns its clichés.
2. **Make abstract studies first.** Ask for shape, rhythm or value studies drawn from the mechanisms before anyone applies a favourite example directly. Delay close stylistic references until the project's own intent is written down.
3. **Choose the distance for the uncertainty.** Near analogies refine a known solution; distant analogies open a stuck one. Novelty is not quality.
4. **Keep a few strong references, not a dense board.** More examples constrain more.

If every direction ends up with the same renderer, collage treatment or colour trend, the references are being copied. Return to step 1.

## Make structural opposites

Before developing a favoured direction, make its opposite so the choice is a comparison.

- **Inversion.** Name an assumption in the favoured direction, then reverse presence, polarity, causal direction, agency or order. Follow the consequences and decide: workable as it is, a justified constraint that should be restored, or a hybrid. No quota of reversals is needed; one honest inversion that changes the construction is worth more than five that change the colour.
- **Relational analogy.** Map a mechanism from another domain (a biological, physical or musical one) onto the problem: its constraints, its behaviour, how it fails and what makes it succeed. Predict what follows for the design, and mark where the analogy stops. A remote analogy is a hypothesis; it is not evidence that the inferred mechanism is valid here.
- **Different premises at equal fidelity.** Compare structurally different premises at the same fidelity and in the real output context. A contact sheet shows overview but not pacing or final-size reading. Do not manufacture weak alternatives to make one option win.

Use `references/exploration-matrices-and-style-wedges.md` to organise the alternatives and judge whether they differ in more than appearance.

## Research the actual subject

- **Its own language.** Study the subject through its own outputs, behaviour, existing imagery, vocabulary and audience-facing context. Choose distinctive ingredients that can become an action or a relationship (how it responds, accumulates, fails), not a decoration.
- **Observed against proposed.** Keep what was observed separate from the fictional or expressive reading being proposed. A public behaviour can inspire a tone; it does not establish a private motive.
- **Bounded vocabulary.** When a domain index is used to retrieve related material, motion, spatial or narrative words, start from selected subject terms, inspect each suggestion against the intended visual action, and keep the relationships between terms. Stop at a short list. A pile of matches is not an identity.
- **A remembered or described place.** Reconstruct it from concrete spatial and sensory detail, with open prompts appropriate to the medium. Mark what was recalled or supplied against what was imagined, then choose the details that can become visible action, material, light or sound.

## References handed to a generator

A generator turns reference into output, and its own defaults compete with the direction.

1. **Check the default first.** Run the generator with the brief and no references, then compare its output with context-specific references. Look for recurring defaults in subject, framing, symmetry, saturation and style. If they override the intent, change the conditioning, add explicit form and content constraints, or choose another production method.
2. **Write the brief as constraints.** Name the concrete subject and action, object-bound attributes (this object has this colour, not a general palette), spatial relationships and intended appearance. State important counts and exact lettering. Compare the result against each stated constraint. Use a short, relevant set of exclusions for failures that were actually observed.
3. **Give each conditioning image one role:** subject identity, composition, palette or material. Inspect whether the role transferred and whether unwanted content came with it (a background, a pose, a face). When references conflict, state which wins and how strongly.
4. **Give generated motion structure.** Author the start, end and key states, spatial anchors and role-specific references. State which attributes are invariant and which may change, and put anchors where the motion's meaning or the subject's identity needs them. Inspect the real sequence for drift and discontinuity, and when one span cannot hold the relation, add, move or split the conditioning.

A prompt that asks the generator to "keep" something is not evidence that it was kept; check the output.

## Tools

- `scripts/contact_sheet.py sheet` lays references and generated candidates out at a stated preview scale with an index back to each file.
- `scripts/variant_board_manifest.py` measures whether a set of generated or drawn alternatives differ in layout and colour, so a board of near-copies is found before review.
- `scripts/exploration_matrix.py mutate` schedules mutation rounds across independent territories when structural opposites are being built.

## Failure signatures

| Signature | Likely cause | Correction |
|---|---|---|
| Every route converges on one fashionable treatment | surface references copied, one source family | rebuild the board by mechanism from several families |
| A reference is "kept" and nobody can say why | no mechanism recorded | write the sentence; drop it if none exists |
| A recoloured copy is called a new direction | variation by palette only | invert an assumption or change the construction |
| The generator ignores the brief | default overrides conditioning, unclear constraints | check defaults, restate as object-bound constraints, assign roles |
| Conditioned output carries unwanted content | one image given several roles | split roles, mask, or use a separate image per role |
| Generated sequence drifts | no anchors, no invariants stated | add key states and anchors where identity or meaning sits |

## Completion checks

- [ ] Each kept reference has a studied quality, a not-to-transfer note and an experiment.
- [ ] The board survives the image-to-sentence test.
- [ ] References came from more than one source family and abstract studies came before direct application.
- [ ] At least one structural opposite or analogy was built and judged beside the favoured direction.
- [ ] Observed facts are separate from proposed readings.
- [ ] Any generator default was checked, each conditioning image has one role, and the output was compared with the constraints.

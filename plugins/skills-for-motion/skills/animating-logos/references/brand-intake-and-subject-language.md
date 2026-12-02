# Brand Intake and Subject Language

> **Load when:** you are about to invent motion for an existing brand, product, mark or repository; the identity is only adjectives; you need the subject's own language, authoritative assets, permissions or fonts; you are learning from a reference; or a generator is producing a mark, a lettering or a reference image.

Motion that could belong to any brand is decoration. Gather the few facts that make this subject itself, and the constraints that are not yours to change, before choosing a curve.

## 1. Collect what is fixed

Write down, with the file and version for each:

- **Authoritative mark files.** The master SVG, its lockups, clear space, minimum size and colour values. Work on a derivative, never on the only master.
- **Type.** The faces in use and whether the licence covers your delivery: rendered video, an editable project, a reusable template, web or app embedding, or server-side rendering are different permissions. If the face does not cover the delivery form, choose a licensed face or deliver a form that does. A wordmark drawn as outlines is an asset, not a font.
- **What already moves.** Product behaviour, existing idents, UI transitions, trailers. Existing motion is evidence of the voice.
- **Rules that must not change.** Geometry, lockup, colour, naming, and any motion behaviour the brand already forbids. Write each as a rule a team could test.

Flag a missing licence or authority before touching a protected mark. A file found on the web is available, not licensed. Mark any approval you did not obtain as NOT RUN in the handoff; a technical asset check is not a legal or brand approval.

## 2. Read the subject in its own language

Read the README, naming, examples, outputs, issues, existing imagery and public voice. Keep two columns: what you observed, and the expressive interpretation you propose. The interpretation is yours to change; the observation is not.

For a repository or a folder of documents run `scripts/repository_signal_extract.py --repo FOLDER` (add `--terms word word` to count whole words, `--output report.json` to keep it). It opens the files and reports the layout, the README title and first paragraph, package metadata, ranked vocabulary with a line of context, compounds, candidate brand assets with their real sizes and SVG features, and git activity when git is available. Nothing in the folder is executed. Read every candidate term in its context line before accepting it; a term is a lead, not a finding.

How the vocabulary is scored, so you can judge it: terms in a title or description count more than body text (weights 5, 3, 2, 1); repeated words are damped by log frequency; terms that recur across documents are boosted; consecutive words that recur together are kept as compounds ("hot reload", not "hot" and "reload"); identifiers are split for matching ("boilWater" gives "boil", "water") and keep their original spelling. Add nothing the documents do not contain.

To find related material, motion or spatial words, pick at most a dozen terms from your own list, look for neighbours in a vocabulary you trust, and choose by the visual action each suggests (fold, pour, hand over, snap). Keep the relationships between terms. Do not generate a whole identity document from keyword matches.

Repository statistics are not personality. Stars, file counts and commit rates describe a project. A metaphor can be staged without claiming it is a measured property of the product.

## 3. Separate the essentials from the inheritance

- **Transferable relationships (a reference).** Decompose a reference into relationships you can restate with other objects: order of events, proportion, contrast, rhythm, what is withheld. Test the decomposition by re-expressing it with different subject matter; if nothing survives, you copied an object.
- **Essentials of an existing identity.** List the relationships the audience recognises, and separately the weaknesses the identity inherited. Adapt form or medium to the new context and keep the essentials, rather than reproducing every historical detail.
- **Contradictions.** Brands usually combine opposed qualities. Compare stated goals, observable choices, other people's viewpoints and what stays unsaid; keep several readings open until the direction is chosen. Ask for concrete events, not psychological labels, and impose no explanation the evidence does not support.

## 4. See the assets before choosing among them

When there are many existing marks or variants, run `scripts/mark_size_ladder.py sheet a.svg b.png ... --output sheet.png`. The sheet labels each cell with its file name, records where each original lives, flags files that render blank, and lists any files beyond `--max` instead of dropping them silently. Compare identity, variants and reusable elements on the sheet before deciding which to use or edit. Run `scripts/svg_mark_inspect.py FILE.svg` on each master you will modify; it reports components, counters, hazards (live text, filters, external references) and a `--features-out` file for correspondence.

## 5. Generated marks, lettering and references

When a generator supplies a mark, a style reference or lettering:

- **Compare its default with your references.** Generate with a minimal prompt, put the output beside the context-specific references, and look for recurring defaults in subject, framing, symmetry, saturation and style. If the defaults override the direction, change the conditioning or choose another production method.
- **Write the prompt as a specification.** Concrete subject and action, attributes bound to the object they belong to, spatial relationships, important counts, the exact lettering, and a small set of exclusions for failures you have actually seen.
- **Give each conditioning image one role** (identity, composition, palette, material) and inspect whether the role transferred without importing unwanted content.
- **Never ship generated lettering or a generated mark as the authority.** Replace lettering with the real wordmark and compare any generated shape with the master geometry (`scripts/mark_size_ladder.py compare`).

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Motion that would suit any brand | adjectives, no subject actions | return to section 2 and list the subject's characteristic acts |
| Vocabulary full of generic words | no context read, body text dominating | read the context lines; raise the weight of title and description terms |
| A competitor's tropes | category fit used as evidence of identity | list the subject's distinctive signals only |
| Animation of a redrawn logo | the master was not located | find the authoritative file and its version |
| Rights unknown at handoff | licence not checked against the delivery form | record NOT RUN for each approval not obtained |

## Completion checks

- [ ] Authoritative mark files, versions, type licences and unchangeable rules are listed.
- [ ] Observations and interpretation are in separate columns, and each vocabulary term was read in context.
- [ ] Transferable relationships, essentials and contradictions are written down.
- [ ] Any generated asset was compared with the master, and generated lettering was replaced.

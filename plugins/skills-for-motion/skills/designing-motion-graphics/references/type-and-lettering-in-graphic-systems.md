# Type and lettering in graphic systems

> **Load when:** type is one part of a designing-motion-graphics system and its role, reading time, relationship to the image or behaviour under deformation must be decided: choosing what the type does, sizing and timing it, morphing or masking with letters, and making it survive other languages, fonts and sizes.

## Contents
- Roles first
- Reading time and units
- Type with the image
- Letters in motion
- Fonts, scales and pairs
- Language and numbers
- Failure signatures
- Completion checks

Type is also a composition element, so its grid, spacing and hierarchy decisions belong to the composition references; this one covers what is particular to letters.

## Roles first

Choose the semantic, graphic, temporal, construction and delivery roles of type together, and compose image and type around the intended dominant event; type pasted on, or competing with the picture, comes from deciding them separately. Classify each text before animating it:

| Role | Function | Motion default | Risk |
|---|---|---|---|
| title or hero | identity, tone | distinctive reveal or transformation | spectacle beats recognition |
| headline | primary message | clear staged entry, then hold | not enough reading time |
| subhead | support, qualification | later or shared movement | competes with the headline |
| body or information | sustained reading | minimal or sequential reveal | animation reduces comprehension |
| label or data | tied to an object or value | tracks the thing it labels | detaches from its reference |
| texture or asemic type | atmosphere, pattern | rhythm over reading | mistaken for copy |
| environmental type | belongs to the world | follows perspective, material, camera | looks composited, not situated |

Stress the system with realistic content, not a short placeholder: extreme lengths, punctuation, numerals, other languages, the smallest and largest display sizes and the real durations. Define what changes responsively (size, line breaks, which lines drop) before the design is locked.

## Reading time and units

Decide for each text unit whether it must be fully read, glanced at or merely recognised, and test whole animated units, not single words: several durations and interpolations, entry and exit time included, competition between entering and leaving text, silent viewing and a realistic device. Count words and complexity, record the approved duration and why, and never apply one words-per-minute figure to every audience, language or format. A reading that is full on a desktop may only be recognition on a phone.

Pick the animation unit by the syntax: compare glyph, word, phrase and block animation against the relation the phrase expresses, start from the largest meaningful unit, and add smaller articulation only where it improves the performance without breaking reading. Letter-by-letter animation of body copy is almost always the wrong unit.

## Type with the image

- **One relationship per phrase.** Pick the dominant grammatical or conceptual relation and express it through behaviour (accumulate for growth, fracture for conflict, align for resolution, loop for repetition, hesitate for uncertainty, widen the tracking for separation, compress for pressure, blur for obscured memory, turn one word into another for a conceptual link) while protecting the reading role. Literal illustration of every word wears out fast.
- **Four relationships to the image**: overlay (type over image with clear separation), embedding (type shares perspective, light or material), interlock (image and type form one shape) and transformation (one becomes the other). Choose one and preserve what it needs: separation for overlay, a shared perspective or material for embedding, a shared shape logic for interlock.
- **Type as architecture.** Letterforms can define the space instead of sitting on it: masks and windows, depth planes from baselines, frames for images, passages for the camera, boundaries for a transition. Check that the masked content stays recognisable and that the letters stay legible as letters where reading matters. Draw the mask edge behaviour at the transition midpoint (see the transitions reference).
- **Delayed recognition.** Planned, bounded illegibility is fine if the word becomes identifiable at a known moment, the transformation is controlled, readable attention has a recovery point, and surrounding information supports the meaning meanwhile.

## Letters in motion

- **Glyph identity.** Map the counters, joins, strokes and terminals that distinguish the letters in use, and keep or deliberately hand them off through morphing, rotation and deformation. Treat a counter as a hole subpath: `python scripts/svg_path_morph.py compat --source "svg:type.svg#a" --target "svg:type.svg#o"` flags a hole with no partner, a corner count mismatch and invalid midpoints. When an interpolated outline cannot remain useful, redesign the correspondence or cut or match instead.
- **Gaps.** Track the gaps between letters through scale, rotation, depth, blur and metric changes, and adjust spacing or paths at intermediate states so letters do not collide or open holes while the word keeps its rhythm. Build each letter as an element and run `layout_audit.py contact --scene scene.json --gap 2` and `layout_audit.py spacing` over the move to find the frames where neighbours touch or the spacing stops being systematic.
- **Variable fonts.** Read the real axis ranges and metrics, build specimens at the extremes and at intermediates, animate one axis at a time and then combinations, and correct the reflow and glyph failures that appear. Weight, width, optical size, slant, italic and custom axes serve different design purposes, and a width change reflows the line.

## Fonts, scales and pairs

- **Pairing.** Give each face a distinct job, pick an anchor, compare structural compatibility and intentional contrast at the sizes where the faces actually meet, and discard pairs whose difference reads as an accidental mismatch. Try variation inside one family, a superfamily, related designers' work or a deliberately different construction.
- **Scale.** Generate a starting scale from a base and a ratio, assign real content roles, and hand-tune size, weight and spacing where a geometric progression fails. Compare adjacent roles in use and keep emphasis distinct without forcing every role to a different size.
- **Optical size.** Choose or adjust the optical-size design for the size actually rendered: inspect apertures, spacing, stem weight, joins and details as size changes. If the font lacks an optical-size axis, use a suitable static optical master or compensate and proof the affected features.
- **Font resources.** Map each requested face, style and weight to the actual font resource or axis range, then check which font and metrics the renderer used. Detect missing glyphs, substituted weights and platform metric differences; supply the right resource or adjust the layout on purpose.
- **Licence and delivery.** Match the delivery operation (a rendered output, an editable project, a reusable template, web or app embedding, server-side rendering) to what the font licence permits for that use, and choose a compatible font or delivery form where it does not. An image-embedded SVG will not load a font from a URL: outline the text or embed a subset.

## Language and numbers

- **Shaping before animating.** Shape text with the correct script and language behaviour before choosing animated units; preserve context-dependent forms, joins, marks, reordering and the permitted break points, and cut clusters appropriate to the shaped result. Check with a competent native reader.
- **Translation.** Recompose translated phrases and retime their reading and speech emphasis independently, with script-appropriate line breaks, containers and direction; test expansion, contraction, numerals, names and punctuation in context.
- **Pseudolocalisation.** Before translation, run real strings through a pseudolocalised pass to expose clipping, hard-coded text, expansion, fallback fonts and direction problems, then retest with real translated content and language users.
- **Changing numbers.** Choose tabular or proportional figures for the task, align decimals and signs, and give the value a stable measure with units readable, so adjacent content does not jump as digits change.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Type feels pasted on | roles decided separately from the image | choose the dominant event and relationship together |
| Text unreadable | too little hold, weak contrast, too much deformation | slow, simplify, isolate; test on the target device |
| Letters collide mid-move | spacing not tracked through the move | contact and spacing checks over the move |
| Morphed letter loses its identity | counters or terminals dropped | map them; cut or match instead |
| Layout breaks in another language | short placeholder | pseudolocalise and stress test |
| Wrong weight or metrics in the render | substituted font | map requested to actual, supply the resource |
| Numbers shift sideways as they change | proportional figures, no measure | tabular figures and a reserved width |

## Completion checks

- [ ] Every text has a role, a reading duration (read, glance or recognise) and a unit.
- [ ] Type and image have a chosen relationship with its conditions met.
- [ ] Glyph identity, gaps and axis behaviour survive the deformation.
- [ ] The actual font and metrics used are known, and the licence fits the delivery.
- [ ] Other languages and number changes were tested with real or pseudolocalised content.

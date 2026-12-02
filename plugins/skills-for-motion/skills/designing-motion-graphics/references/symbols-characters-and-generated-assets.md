# Symbols, characters and generated assets

> **Load when:** a graphic system contains symbols, brand marks or a performing figure, or uses generated imagery or video as a part: choosing and building symbols, deriving motion from a subject, directing a character inside a graphic piece, or constraining and checking generated assets.

## Contents
- Symbols and marks
- Brand motion and variants
- Performing figures in graphic work
- Generated assets
- Failure signatures
- Completion checks

Marks are balanced with the family tools in the optical craft reference (`scripts/optical_balance.py family`, `polarity`, `spaces`, `phase`); this reference holds the choices that come before them.

## Symbols and marks

- **Choose by distance.** Select a symbol by the distance between its visible form and the meaning it must carry, allowing for familiarity, concreteness, detail and context. When meaning is ambiguous, compare symbol alone, text alone and symbol with a label, and let the comparison decide.
- **Compress the tension.** Reduce a central story tension to a telling graphic symbol, then derive its transformations and its reveal from that relationship; decoration detached from the subject is what remains when this step is skipped. Choose a project-specific opposition from shape, space, edge, density and movement, with a shared ancestry, and test recognition from partial views; avoid assuming a universal shape-to-personality mapping.
- **Filled or outlined.** Decide per symbol, size, polarity and state, and keep the diagnostic outer or inner features. Choose a state contrast that is still understandable at every moment of a transition (a filled-to-outlined change passes through a state that must still read).
- **Object plus modifier.** Build a semantic symbol from a recognisable base and a state modifier, balance the modifier's position, overlap, separation and apparent weight at each needed size, and keep the base's contour recognisable.
- **Symbol family.** Build the family on a real canvas and live area with representative silhouette keylines; draw and optically balance strokes, terminals, corners and proportions against neighbours and against the type they sit beside; and make size-specific simplifications where scaling loses recognition.
- **Variable icon axes.** Drive supported fill, weight, grade and optical-size axes by state or emphasis, and test the full interpolation for shape loss, metric drift and polarity changes, not just the end values.

## Brand motion and variants

- **Behaviour from the subject.** Derive reusable motion from the subject's characteristic actions, and state the relationship, the conditions and the entry, sustain and exit behaviour concretely. An identity described only in adjectives gives nothing to apply.
- **Personality as combinations.** Translate an intended personality into several coherent combinations of form, colour, typography and behaviour, and test the perceived personality of each whole combination with the intended audience, not the parts one by one.
- **Theme variants.** Build a variant by changing the intended expression channels and resolving inherited values in a known order. Define which behaviour and recognition cues must persist, allow layout or timing to change where the direction needs it, and test the combinations that will actually be delivered.
- **Short forms.** Find the smallest temporal action that still expresses the signature, by testing whether identification depends on a late reveal, a characteristic order, a rhythm or a particular transformation. Keep that relation when you shorten, instead of speeding the long version or cutting the defining event off. Long opens, short stings and persistent identifiers need different staging around the shared signature.

## Performing figures in graphic work

Use these when a character or mascot performs inside a graphic system; the animation craft itself belongs to character work.

- **Deformation range.** Set the range that keeps critical masses, articulation gaps and motifs intact, with the time and path by which an exaggerated shape recovers, and test extremes as silhouettes and few-value forms (`python scripts/review_sheets.py thumbs frame.png --out-dir out --groups 3`).
- **Apparent intention.** Changes of speed, direction and response to events suggest agency; compare with passive object motion and match the degree of apparent intention to the performance, symbol or brand idea.
- **Gaze.** Direct gaze or orientation to a meaningful target, coordinating the look, the audience's chance to follow it and the reveal at the target; inspect eyeline, staging and shot changes for a misleading destination.
- **Supporting action.** Add a performed response (breathing, glances, blinks, weight shifts, a reaction from the environment) only when it clarifies character, intention or situation. Compare the scene with and without it for attention and meaning, and schedule it from the observed behaviour and the dramatic beat, not as independent perpetual loops.
- **Internal state.** Express it through posture, gaze, gesture, facial change, contact or interaction with the environment, test whether the intended change can be read from the image alone, and choose shot distance, timing and restraint for the specific beat.

## Generated assets

Treat a generated image or clip as a source that must be constrained, then checked against what you asked for.

- **Prompts.** Specify concrete subject and action, attributes bound to the right object, spatial relationships and the intended appearance; state counts and exact lettering that matter, then compare the actual result with each constraint. Use a small set of exclusions for failure modes you have observed. Never trust generated lettering: read it.
- **Conditioning images.** Give each one an explicit role (subject identity, composition, palette or material) and inspect whether the role transfers without importing unwanted content from the reference.
- **Generated motion.** Give it explicit temporal structure: authored start, end and key states, spatial anchors and role-specific reference inputs. State which attributes stay fixed and which may change, place anchors where the meaning or identity needs them, generate or interpolate between them, inspect the actual sequence for drift and discontinuity, and add, move or split the conditioning when one span cannot keep the required relation. Find where drift begins: `python scripts/review_sheets.py diff frames_a frames_b --out-dir diff` compares two runs frame by frame and `contact` puts a run on one sheet; a jump in changed share marks the frame to anchor.
- **Segmentation.** Use a prompted segmentation model for a candidate mask, refine the intended region, and inspect omitted or wrongly included parts before any local operation depends on it; an edge that looks right in a mask preview can be wrong in the composite.
- **Upscaling and restoration.** With a restoration model, set the scale, the degradation assumption and any tiling and overlap explicitly, and compare invented detail and consistency across the sequence. With a diffusion upscaler choose the conditioning and the reconstruction strength on purpose and check stochastic detail, required identity and adjacent-frame consistency. Detail that was not in the source is a creative decision, not recovered information. Diff the upscaled frame against a conventionally resampled version (`review_sheets.py diff`) to see where it invented structure, and treat small text, logos and faces as the places to check first.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Decoration unrelated to the subject | no compressed tension | derive the symbol and its motion from it |
| Symbol unreadable mid-transition | state contrast not checked in between | render the midpoint; change the pair |
| Short sting feels like a rushed long opening | uniform speed-up | find and keep the defining relation |
| Character motion feels like a loop | independent idle cycles | schedule from the beat; compare with and without |
| Generated lettering is wrong | trusted the output | read it; fix or set type separately |
| Generated clip drifts | anchors too far apart | add or move anchors; split the span |

## Completion checks

- [ ] Each symbol was chosen by distance to meaning, tested alone and with its label where ambiguous, and checked at every state of a transition.
- [ ] Brand motion is stated as behaviours, short forms keep the signature relation, and delivered variants were tested.
- [ ] Performed actions have a purpose and were compared with and without.
- [ ] Generated assets were compared with every stated constraint, and drift and invented detail were located and judged.

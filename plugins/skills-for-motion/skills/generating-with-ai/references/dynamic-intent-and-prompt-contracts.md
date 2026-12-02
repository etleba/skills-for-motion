# Dynamic Intent and Prompt Contracts

Use this reference when translating an art direction, generated edit or motion brief into model-facing controls.

## Separate intent from backend syntax

Write the production intent before compiling prompts. Record:
- subject and identity-bearing details;
- action, performance or state change;
- camera/viewpoint and spatial relationships;
- environment and relevant world state;
- required counts and exact text;
- material, palette, light and stylistic relationships;
- temporal anchors and important events;
- invariants that must remain stable;
- dimensions the model may vary;
- forbidden failure modes already observed.

Do not mix model flags, file paths or review notes into the positive visual description. Compile the same intent into whatever controls the actual backend supports.
## Bind attributes to the thing they modify

Place colour, material, label, pose, count and position next to the object or region they describe. State layout region-first when position matters. Group counts by region or role rather than leaving a global number ambiguous. After generating, count the objects and read each bound attribute against its own object, region by region. Where an attribute lands on the wrong object, move it next to that object or give the object its own region, reference or mask; where a count is wrong, restate it per region and, if it still fails, add or remove the object with a mask or an explicit element; where a spatial relationship fails, state it region-first again or constrain it with a depth, pose or mask control.

For exact rendered text, quote the authoritative string, identify where it belongs and forbid extra words when the backend supports that instruction. Never treat prompt confidence as text verification. Read the actual rendered glyphs or use deterministic typography when exactness matters.

## Give each reference one declared job

Assign conditioning images explicit roles such as:
- subject/identity;
- composition/camera;
- palette/light;
- material/texture;
- pose/action;
- depth/geometry;
- start/end or intermediate temporal state.

Do not ask one reference to be simultaneously authoritative for incompatible roles without resolving the conflict. When references disagree, decide which property each one owns and lower or remove the influence of the others for that property. Check each role by generating once with the reference and once without it (same seed and settings where the backend allows) and comparing: only the declared property should differ. If something outside the role came in (the palette from an identity image, the pose from a composition image), lower that reference's influence, crop or mask it to the part that carries the role, or give that property its own reference. `scripts/prompt_contract_lint.py` only checks that each reference has a unique id and a legal role label; it cannot see what the generation took from it.
## Separate source facts from generative invention

When adapting a real setting, remembered event, subject, brand or source narrative, mark which details come from supplied/observed material and which are expressive invention. A generated reconstruction may elaborate a scene, but it must not silently turn an inferred detail into a source fact. When the subject is real, gather the terms used by and about it, its typical outputs, behaviours and existing imagery before writing the prompt, and keep as ingredients the few that can be shown as an action or a relationship (what it does, to what, with what result); list them as observed, separate from what you add. When the source is a remembered event or a specific place, ask open questions first about where things are, which surfaces, light and sounds it has and what happens first, record the answers as supplied, and carry into the prompt the details that can become visible action, material, light or sound. Compare the generated frames with that list: a detail that is not on it is invention and must be marked as such, not presented as recalled.

For character/dialogue or narrative generation, preserve the causal goal, consequential action, information timing and speaker relationship that make the beat work. Keep multiple plausible readings open when the direction itself is unresolved; do not make the model's first interpretation the psychological explanation. For each spoken line, write what is said, what the speaker wants and what the body does, and mark the relationship as direct, evasive, contradictory or revealing; vary it across the scene, so a plain statement after concealment lands differently, and put each speaker's own cadence and word choice from the supplied script in the contract rather than leaving them to the model. Check the generated behaviour against that list line by line: where body and line agree every time, the planned relationship was lost, so re-anchor the pose or gaze at that line.

For symbols and brand assets, search/reference by intended use as well as depicted form. Test whole combinations of form, colour, type and behaviour against the intended personality instead of assuming a familiar symbol or style keyword carries the right context.

## Audit the model's defaults

Generate or inspect a low-intervention baseline before assuming the model shares the intended visual language. Compare it with context-specific references and the explicit contract.

Look for recurrent defaults in subject choice, crop, framing, symmetry, saturation, contrast, depth, spectacle, beauty treatment, material finish and stylistic familiarity. Treat the observed output as evidence about this model/run, not a universal statement about generative systems or a cultural group.

If the default repeatedly overrides the direction, strengthen the relevant conditioning, change the representation, use a more suitable model, or construct that part deterministically. To test whether the written contract carries the look, generate one representative shot from the contract alone on more than one seed and mark where the results differ from each other and from the intent; tighten the control or reference that governs each divergence, and leave loose the variation the brief wants to keep.

## Negative constraints are corrective, not decorative

Use the smallest set of negative constraints that block observed or high-risk failures. Name the actual defect: extra text, wrong count, changed logo geometry, duplicate limbs, background subject, camera movement, glossy material, identity drift.

A long generic negative prompt can conflict with the positive description or suppress useful variation. `scripts/prompt_contract_lint.py` checks structural contradictions; it does not predict whether a model will obey the text.

## Build references as relationships, not copied content

Decompose each reference into the relationship it contributes and the depicted content it should not transfer. Search several independent reference families and structural opposites before overfitting a favoured example. When the direction is open, rough out several independent territories rather than variations of one: take a promising fragment from each and change it with a different operation each time (for example its scale, material, camera or order in time), then regroup the results by the concept they now express, not by the territory they came from, and carry a useful discovery from one group to another. Keep only enough of each parent to know what changed, and render the strongest result as a visible rough (a still or a short clip) before locking references. Use a labelled contact sheet when many supplied assets need identity/variant comparison and preserve a path back to each original.

Choose photograph, illustration, diagram, icon, text or another reference form from the required specificity, recognition, explanation and emotional role. A visually rich reference is not automatically the most useful conditioning source.

Expose recurring generation controls in the vocabulary of the creative decision: reference influence, style/material strength, camera/path controls, local versus global override, seed/state, and relevant scale bands. Give controls useful ranges, reset/comparison states and debug views when the backend allows them. For generated/procedural surface variation, use stable per-asset anchors across several spatial scales and authored interruptions; a different seed alone does not prevent visible repetition or temporal sliding.

When adapting a source narrative or performance into a generative medium, preserve its causal/emotional destination while reconsidering chronology, action extent and what the new visual/sound representation can communicate. Prototype the changed sequence and revise conditioning plus imagery together instead of forcing the source's original medium-specific staging into the new route.

## Variants and edits

Change one purposeful variable per controlled variant when you need causal information. For local edits, state the target region, intended new state and locked surrounding invariants. Repeat the locked invariants where the actual edit tool requires them, then inspect whether the edit leaked outside its intended scope.
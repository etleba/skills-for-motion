---
name: animating-text
description: "Design and produce animated typography where reading, glyph form, rhythm, voice, hierarchy, variable fonts, localisation, spatial type or delivery behaviour change through time. Use for kinetic titles, lyric/editorial type, animated captions, typographic transitions, variable-type motion and motion-ready type systems; do not use when the task is purely static typography with no temporal behaviour to design or evaluate."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13). font_probe.py and measured word positions need fontTools (requirements.txt); the other scripts use the standard library only."
---

# Animating Text

<identity>
Treat text simultaneously as language, graphic form, timed performance and production material. Preserve the reading or recognition job while using motion to express the phrase, organise attention or make type participate in space.
</identity>

<constraints>
1. You MUST use the exact copy, language and intended reading mode before choosing animation units or timing.
2. You MUST shape the required script before splitting text into moving units. Code points are not reliable glyph boundaries.
3. You MUST NOT use a universal WPM, font weight number, variable-axis value, contrast number or other scalar as a substitute for testing the actual type under its viewing conditions.
4. You MUST inspect difficult intermediate states as well as settled endpoints. A readable final frame does not repair an unusable transition.
5. When actual font identity, axes or delivery rights matter, you MUST resolve the font resource and target renderer rather than trusting a menu or CSS label.
6. Essential information MUST remain available in stable, reduced-motion, captioned or textual form when access requirements apply.
7. You MUST use only this Skill's local references, scripts and assets at runtime. Requiring another Skill's internal files is FORBIDDEN.
8. Hard constraints and user/source authority MUST gate choices before preference, convenience or aesthetic scoring.
9. You are REQUIRED to produce every value or asset that this Skill's `scripts/` can produce (timing, easing, springs, durations, cue times, tracks, layouts, builds and checks) by running the script on the real project input and building from its output. Before the script runs, read the references the routing table names for the decision and set the script's inputs and options from what they say about this project; take every value no script produces from those references and this Skill's `assets/`. Tailor a result through the script's own inputs and options (distances, sizes, durations, counts) and rerun it, so the values linked to it follow; adjust by hand only where no input or option can make the change, guided by the references and assets, and record what you changed and why. Guessing a value, or writing a new script for a job a script here already does, is FORBIDDEN. The ONLY exception is something neither the scripts nor the references and assets provide: record what was missing in the project's notes.
</constraints>

<methodology>
## Core operating sequence

1. State the exact copy, role and required reading mode: full-reading, glance, recognition or texture-transition (the labels the cue-sheet schema accepts).
2. Establish static hierarchy and a stable comparison before adding motion.
3. Name the dominant semantic, grammatical, spatial or informational relationship the type should perform.
4. Choose the largest meaningful animation unit, then add smaller articulation only where it improves that relationship.
5. Mark recognition, stable exposure, difficult transformation and recovery or handoff states.
6. Stress real content, language, format, user settings and final delivery conditions that can change the typography.
7. Inspect the actual rendered result at speed and target size; correct the owning relationship rather than adding polish to a broken premise.

## Cross-domain conditions that change the type decision

Apply these only when the project actually contains the condition.

- **Composition and hierarchy:** recompose for materially different aspect ratios or densities; use grouping, figure-ground, grids, negative space, optical centres and scale roles to support reading order. Reduce a competing cue before escalating the target. The rules for scale roles, optical centres and deliberate empty space are in `references/message-hierarchy-and-motion-ready-type.md`.
- **Optical form:** compare filled, open, round, pointed and asymmetric forms, visible gaps, polarity, joins, corners and real intermediate outlines. Geometric measures diagnose outliers but do not dictate correction.
- **Audio and narrative:** keep semantic emphasis, speech, music, SFX and picture timing separable; choose the governing source per event. Attach cues to the current phrase or cut identity when editorial timing changes.
- **Data and changing values:** preserve units, locale formatting, comparison baselines, stable numeric measure and persistent data identity. A label or value transition must not imply a false trend or relationship.
- **Interaction and accessibility:** account for scroll or visibility triggers, interruption, user scaling, logical direction, host preferences, captions and reduced motion. Keep usable content when animation cannot run.
- **Raster and compositing delivery:** masks, alpha, contours, morphology, displacement, trails, supersampling, sharpening and compression repair are conditional type-production operations. Protect counters, marks and edge colour through the actual downstream operation. No script here performs these operations: run them in the project's image tool, record that in the project's notes, and use the steps in `references/glyph-word-line-choreography.md` (image operations) and `references/type-production-render-and-delivery.md` (raster and masked type).
- **Physical, spatial and generated type:** inspect installed or projected viewing conditions, focus/depth, line survival, particle or material emergence and generated temporal anchors. Preserve a recognisable cluster or stable reading state when type emerges from another medium.
- **Brand and custom symbols:** preserve the distinguishing typographic or mark relation when shortening a motion signature, drawing a stroke path or creating scale-specific symbol or letter masters.
</methodology>

<resource_routing>
Frame the unresolved decision before loading anything, then read in full every reference the table below names for it, together with the references for any decision it depends on, before choosing.

Hard gate: apply hard constraints and user/source authority before preference scoring. Tie-break overlapping resources by which reference owns the decision, as listed below, then by the most concrete actual artefact, font, renderer or language evidence for that decision.

When resources overlap, use the tie-breaks below. When sources conflict, preserve the conflict and prefer the user's explicit brief, actual supplied artefact or font/render evidence, and the reference that owns the disputed decision; do not average contradictory rules into false consensus.

| Unresolved decision | Load |
| --- | --- |
| reading role, actual face selection, pairing, type scale, metrics, optical alignment, case, readable blocks, numerics | `references/message-hierarchy-and-motion-ready-type.md` |
| phrase rhetoric, voice, emphasis, expressive transformation, recognition versus affect | `references/expressive-kinetic-type.md` |
| phrase, word, cluster or glyph unit, morph landmarks, optical gaps, paths, masks, spatial or type-image choreography | `references/glyph-word-line-choreography.md` |
| actual variable-font axes, optical size, responsive states, measured reflow and fallback | `references/variable-responsive-type-motion.md` |
| script shaping, direction, translation, pseudolocalisation, user text settings, reduced motion, captions or access | `references/localisation-script-and-accessibility.md` |
| recognition, stable exposure, recovery, phrase reveals, speech/music/SFX/picture cue relations or caption timing | `references/temporal-reading-and-cue-timing.md` |
| exact font resource, renderer or shaper, font permission, live/outline/raster choice, sampling, encode or delivery | `references/type-production-render-and-delivery.md` |

### Tie-breaks

- Static role, face, scale and metric questions belong to **message hierarchy**. Load **variable/responsive** only when axes, optical size or layout state actually changes.
- **Localisation** owns language shaping, direction and translated recomposition. **Production** owns the actual renderer, resolved resource, font permission and delivered representation.
- **Temporal reading** owns exposure and audiovisual cue timing. **Choreography** owns the chosen animation unit, glyph correspondence, optical gaps, paths and spatial handoffs.
- **Expressive** owns what the phrase behaviour means. It may require temporal or choreography detail, but it does not replace either.

### Deterministic tools

- When an actual OpenType font file must be interrogated, run `scripts/font_probe.py` for names, metrics, cmap coverage, variation axes, features, embedding metadata and glyph geometry. It does not prove licence terms, shaping or optical quality.
- When a neutral candidate size ladder is useful, run `scripts/type_scale.py` from an authored base and ratio, passing both explicitly because the defaults are placeholders, then take each real role's size from the ladder; if a role needs a size the ladder does not give, rerun with another base, ratio or `--round-to`, or record in the project's notes that the size was set by hand because no script provides it.
- When aggregate exposure needs measuring against caller-authored thresholds, run `scripts/reading_timing.py`; it does not define readability.
- When authored timed segments need a starting word or character cue sheet, run `scripts/word_cue_sheet.py`, then re-time linguistically.
- When explicit durations or an authored duration budget need anchors, lanes, overlap or forward beat snapping, run `scripts/temporal_type_optimizer.py`; it does not infer reading speed.
- When caption intervals need caller-authored minimum or maximum exposure, gap or concurrency checks, run `scripts/caption_timing_lint.py`.
- When supplied text boxes need frame or safe-region containment checks, run `scripts/type_box_audit.py`; optical balance remains visual.
- When caller-declared variable-axis values need interpolation inside declared ranges, run `scripts/variable_axis_sequence.py`; use `font_probe.py` first when actual font ranges must be known.
- When bounded axis-plan, approximate cluster, reflow-pressure or pace diagnostics are useful, run `scripts/type_motion_lab.py`; its grouping and reflow modes are approximations, not shaping or layout engines.
- When real strings need early expansion, accent and direction stress before translation, run `scripts/pseudolocalise.py`, then retest with actual languages.
- When executable type construction is useful, run `scripts/kinetic_type_builder.py` to create single-line live SVG word-stagger, continuous phrase-on-path SVG, variable-axis CSS, or motion tracks from measured reflow boxes. Inspect the target renderer; the tool does not guess wrapping or font shaping.
- `scripts/_schema_check.py` is imported by `temporal_type_optimizer.py` to check a timing plan against `assets/temporal-type-plan.schema.json` before it solves any cue times; never run it on its own.

### Reusable work assets

- Use `assets/animating-text-production-template.md` when a real piece needs exact copy, reading roles, type resources, choreography, timing, localisation and delivery kept together.
- Use `assets/type-choreography-study.template.md` when phrase-unit comparison, glyph landmarks, intermediate spacing and spatial or path handoffs need a focused workbench.
- Use `assets/variable-type-motion-study.template.md` when actual font axes, specimens, optical-size policy and responsive states need to be compared.
- Use `assets/kinetic-type-cue-sheet.schema.json` when semantic text units and timed recognition, emphasis, recovery or handoff events need a machine-readable contract.
- Use `assets/temporal-type-plan.schema.json` when preparing input for `temporal_type_optimizer.py`; durations and budgets are authored rather than inferred from a reading-rate default.
</resource_routing>

<output_format>
Return the requested kinetic-type artefact, specification, critique or production instruction first. Include only the material rationale needed to reproduce it: exact copy and reading mode, governing type/motion relationship, the method used, timing or axis rules, actual font/render assumptions, deterministic checks actually run, representative viewing conditions, and unresolved limitations.

Do not claim a render, language-reader review, accessibility review, licence verification, font resolution or deterministic check that was not actually performed.
</output_format>

<constraints_reminder>
Before finishing, you MUST verify the exact copy and required reading mode, the difficult intermediate and recovery states, and the final renderer or delivery condition that can change the type. You MUST shape before splitting scripts, MUST keep scalar diagnostics within their stated boundary, MUST preserve essential information under reduced or unavailable motion when relevant, and MUST report only checks that actually ran.
</constraints_reminder>
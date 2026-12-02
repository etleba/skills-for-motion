---
name: animating-logos
description: "Animate, build, check and deliver logo and symbol motion: logo reveals and stings, mark morphs from real component and contour correspondence, SVG layer splits, draw-on reveals, icon states and variable-axis symbols, brand motion language, identity-preserving short forms, size ladders at real small sizes, aspect-ratio and duration variants, GIF/APNG/WebP/MP4/WebM encodes decoded and compared, broadcast ident systems, and recovering a mark from a raster. Use when the job is a mark's, symbol's or identity's temporal behaviour, construction at size, correspondence, delivery or handoff; do not use for static-only design with no temporal behaviour to design or evaluate, or for tiny status badges and data marks."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13) with Pillow, SciPy, fontTools, imageio-ffmpeg and numpy (requirements.txt). Some scripts also need ffmpeg on PATH for encode and decode checks."
---

# Animating Logos

<identity>
Make a mark move without losing who it is. A logo or symbol is read in a moment, at many sizes, on many hosts, and it is recognised by a few relations: its silhouette, its counters, the order and rhythm of its arrival. Find those relations, protect them through every size, duration and format, and deliver files that were decoded and checked against the artwork.
</identity>

<constraints>
1. Motion MUST be derived from the subject's own actions and an authoritative mark. The master geometry is FORBIDDEN to edit; work on derivatives, and report a missing licence or approval before touching a protected mark.
2. The settled state MUST equal the approved artwork. Base attributes, the last frame and the static partner show the same mark, and `render` and `delivery_variants.py check` prove it.
3. Judgement of size, weight, counters and timing MUST be made at the delivered device size and pixel ratio, on light and dark. Smoothed enlargements and design-tool previews MUST NOT approve small sizes.
4. A morph MUST be built from component, landmark and counter correspondence. Equal vertex counts or point order alone are FORBIDDEN as a correspondence, and a component with no partner MUST be staged as a split, merge, growth or dissolve.
5. A short form MUST keep the relation that identifies the brand. Measure where the mark becomes identifiable in the long and the short form, and never go below the shortest faithful duration the tool reports.
6. Every symbol state MUST read as a settled still and without colour. Motion is never the only carrier of meaning. When the brief asks for accessibility work or the user requests it, an equivalent reduced-motion form MUST exist; if the brief doesn't say, ask.
7. Encoded files MUST be decoded and compared with their source. Declared aspect, duration, format and loop MUST be read from the file, not from the request.
8. Licences and permissions for marks, fonts and audio MUST be checked against the delivery form. An approval not obtained is reported NOT RUN, and generated lettering or a generated mark is never the authority.
9. `PASS`, `WARN`, `FAIL` and `NOT RUN` MUST describe only checks that actually ran, each naming whether it ran on a draft or on the delivered files. A silhouette or timing measure does not establish that a mark feels like the brand.
10. This Skill MUST run on its own references, scripts and assets alone; requiring another Skill's files is FORBIDDEN.
11. You are REQUIRED to produce every value or asset that this Skill's `scripts/` can produce (timing, easing, springs, durations, cue times, tracks, layouts, builds and checks) by running the script on the real project input and building from its output. Before the script runs, read the references the routing table names for the decision and set the script's inputs and options from what they say about this project; take every value no script produces from those references and this Skill's `assets/`. Tailor a result through the script's own inputs and options (distances, sizes, durations, counts) and rerun it, so the values linked to it follow; adjust by hand only where no input or option can make the change, guided by the references and assets, and record what you changed and why. Guessing a value, or writing a new script for a job a script here already does, is FORBIDDEN. The ONLY exception is something neither the scripts nor the references and assets provide: record what was missing in the project's notes.
</constraints>

<methodology>
## Sequence for a logo or symbol job

1. **Name the subject and the fixed facts.** List the authoritative mark files and versions, the type and its licence for the delivery form, the unchangeable rules, and the sizes, hosts and durations. Read the subject's own language and write its characteristic actions.
2. **Inspect the mark.** Run `svg_mark_inspect.py` on the master: components, counters, optical centre, thinnest feature, hazards such as live text or filters. If only a raster exists, recover it with `mark_raster_trace.py` and say so.
3. **Name the identifying relation.** Decide whether identity rests on a late reveal, an order, a rhythm, a transformation or a speed, and write the behaviour as relationship, conditions, entry, sustain and exit.
4. **Build the symbol for its sizes.** Run the size ladder at every delivered size and ratio, on both polarities, and resolve what it flags with size-specific drawings before animating.
5. **Choose the transformation by the relation it keeps.** Split layers, draw on, morph or move a shared element, each from real geometry, and build the timeline.
6. **Render frames and measure the signature.** Render to frames, run `signature_timing.py measure`, and test the brand rules on the measured values.
7. **Rebuild short forms around the signature.** Retime by signature, compare with the long form, and record the shortest faithful duration.
8. **Make the variants.** Recompose per aspect ratio, render each, and encode each format.
9. **Decode and check.** Run `delivery_variants.py check` on the manifest, then watch the real files at speed, on the real hosts, at the smallest size.
10. **Hand off** the master, layers, timeline, rules, frames, encodes, manifest, check report and the list of what was NOT RUN.

## Jobs and what each settles on

| Job | Typical treatment | Settles on |
|:--|:--|:--|
| Logo reveal | build, then reveal, then a short hold | the approved mark |
| Sting or bumper | the signature first, no setup | the approved mark, then out |
| Draw-on | stroke, outline trace or centreline mask | the artwork, fill in |
| Mark to mark | component and contour morph, staged splits | the target mark |
| Stateful symbol | base plus modifier, axis or swap between stills | the new settled state |
| Persistent identifier | the signature once, then still | the mark at rest |

## What goes wrong with marks, and where to look

| What you see | Probable cause | Do this first |
|:--|:--|:--|
| The brand is not there in the short form | signature arrives late or is cut | measure the identity time and retime by signature |
| The 16 px mark is a smudge | thin parts and closed counters | read the ladder and draw a size-specific master |
| The middle of a morph twists | order-based matching | match components and landmarks, fix windings |
| The stack of layers differs from the logo | group opacity, mask or blend crossing layers | split by groups |
| A host shows a different mark from the animation's end | an unsettled track or base attribute | end every track on the artwork's values |
| A 4:3 file is listed as 16:9 | declared, not decoded | run the delivery check |
| Light halo on dark pages | binary alpha over white | matte per theme, or APNG, WebP, WebM |
| The reverse logo looks heavy | same drawing inverted | make a reverse master from the polarity sheet |
| The reveal shows a dot before it starts | round cap at a zero-length dash | use the builder's offset |
| The logo vanishes in a host's dark mode | inversion not tested | inspect the delivered state in each host |

## Cross-domain conditions that change a logo animation

Apply these only when present; the owning reference holds the detail.

- **Type:** a wordmark is an asset, not a font; shape scripts before animating letters; align from ink.
- **Colour:** parts that differ only by hue merge for some viewers; contrast is judged per polarity and per host.
- **Interaction:** the committed state follows the system's truth; the hit area does not move.
- **Accessibility:** the settled still is the reduced equivalent; flashing and repetition are bounded.
- **Delivery:** every animated file has a same-size static partner; every encode is decoded.
- **Rights:** fonts and marks carry licences that depend on the delivery form.

## When the animation is ready

A logo animation is ready when its settled state is the approved mark, its identity arrives early enough at the shortest duration and smallest size, every symbol state reads without motion and without colour, every required aspect and duration exists as a decoded file, the last frame of each equals its static partner, and what was not tested is written down.
</methodology>

<resource_routing>
Name the unresolved decision about this mark first.
- **Hard gate first:** authority over the master, the settled state, the smallest size, decoded delivery and rights are pass-or-fail conditions applied before preference.
- **Read in full:** for each open decision, read in full every reference the table below names for it, and the references for anything that decision depends on, before answering it.
- **Overlapping resources:** follow the tie-break rules below; the owner of the decision governs and the other reference supplies interface detail.
- **Conflicting sources:** the user's brief comes first, then the delivered file as decoded, then the owning reference. Report a contradiction instead of averaging it away.

| Decision still open | Reference to load |
|:--|:--|
| authoritative assets, rights, type licences, the subject's own language, vocabulary extraction, references, generated marks and lettering | `references/brand-intake-and-subject-language.md` |
| behaviour from the subject's actions, central tension, rules and ranges, archetypes, presets and easing, physicality, small narratives | `references/brand-motion-language.md` |
| personality of a whole combination, first impression versus repeated use, recognition and cue ablation, alternation, family sorting, distinctiveness, measures | `references/personality-recognition-and-testing.md` |
| the smallest identifying timing, short forms, retiming, rhythm, durations from travel, loops and seams, repeat frequency | `references/signature-and-short-forms.md` |
| packages, idents, stings, lower thirds, footage and copy, localisation, live playout, conforming to a changed cut | `references/broadcast-package-and-ident-systems.md` |
| what a symbol depicts, semantic distance, interpretation tests, reuse, icon versus illustration versus text, list markers | `references/symbol-meaning-and-selection.md` |
| symbol families, keylines, size-specific drawings, counters and gaps, curve quality, type beside the symbol | `references/symbol-construction-and-optical-craft.md` |
| settled states, filled or outlined, base plus modifier, variable axes, host templates, interaction states | `references/symbol-states-and-icon-axes.md` |
| splitting an SVG into layers, draw-on, timelines and stings, masks, trails, resets, browser capture, shrinking files | `references/svg-layers-reveals-and-vector-motion.md` |
| morphs, component and contour correspondence, squash, shared elements, hand-made and generated transformations | `references/correspondence-morph-and-transformation.md` |
| a mark that exists only as a raster, tracing, centrelines, edges, alpha, supersampling, sharpening, lettering recovery | `references/raster-mark-recovery-and-export.md` |
| theme and brand variants, role bindings, tonal palettes, reverse forms, host inversion | `references/themes-polarity-and-colour-roles.md` |
| manifest, aspect and duration variants, formats, encoding, static partners, alt text, links, codes, print, handoff | `references/delivery-variants-and-handoff.md` |

### Which reference decides when two overlap

- **Identity and timing:** the signature reference decides what must survive a shorter or smaller form; the motion language reference decides what the behaviour is.
- **Geometry and states:** construction decides how a drawing is built and corrected at size; states decides how it changes between settled drawings.
- **Layers and morphs:** the SVG reference owns splitting, drawing on and timelines; the correspondence reference owns matching two marks.
- **Packages and files:** the broadcast reference decides how a family behaves; the delivery reference decides how its files are made and checked.
- **Meaning and testing:** the symbol meaning reference decides what a symbol should depict; the testing reference decides how to find out whether it reads.

### Scripts

Run `--help` before first use. Each script has `--self-test`, writes only to an explicit output, and refuses to replace a file without `--force`. Python 3.10 or newer, numpy and Pillow are needed; scipy for raster counters, blur and tracing; fontTools for font axes; ffmpeg and ffprobe for video. A missing optional dependency is reported NOT RUN.

- When inspecting a mark's real geometry, run `scripts/svg_mark_inspect.py` for components, counters, optical centre, thinnest feature, node economy, hazards and a features file.
- When splitting a mark into animation layers, run `scripts/svg_mark_layers.py` with `split` and then `verify`.
- When matching the parts of two marks, run `scripts/topology_correspondence.py`; when solving one contour pair, run `scripts/path_correspondence.py`.
- When building a draw-on, a transform signature, a morph, an animated SVG from a timeline, or frames, run `scripts/mark_motion_builder.py` with `stroke-reveal`, `transform`, `morph`, `sting` or `render`.
- When measuring optical mass, draw-on lengths, curve continuity, gap shapes or symbol-family balance, run `scripts/mark_geometry_lab.py`.
- When judging a mark at real small sizes, a state modifier, polarity, distance between marks or a contact sheet, run `scripts/mark_size_ladder.py` with `ladder`, `modifier`, `polarity`, `compare` or `sheet`.
- When working with variable symbol fonts or interpolating symbol masters, run `scripts/symbol_axes.py` with `axes`, `sweep` or `interpolate`.
- When measuring an animation's timing signature, comparing long and short forms, retiming around the signature, or testing brand-motion rules on measured values, run `scripts/signature_timing.py`.
- When decoding delivered files, auditing a delivery manifest, encoding formats or recomposing for aspect ratios, run `scripts/delivery_variants.py`.
- When reading a repository or document folder for subject language and brand assets, run `scripts/repository_signal_extract.py`.
- When the mark exists only as a raster, run `scripts/mark_raster_trace.py` for analysis, tracing, edges, outlines and thickening.
- `scripts/_mark_core.py` is imported by the other scripts for the SVG reader, rasteriser, safe writes and assignment solver; never run it directly.
- `scripts/_schema_check.py` is imported by `topology_correspondence.py`, `mark_motion_builder.py` and `delivery_variants.py` to check their JSON input against the schemas in `assets/`; never run it directly. A failure names the field.

### Working files

- When filling in a real job, use `assets/animating-logos-production-template.md`: the worksheet for the job, intake, sizes, states, motion, variants, build record, checks and delivery.
- When writing component sets for a morph, follow `assets/topology-correspondence.schema.json`, the input contract of `topology_correspondence.py`.
- When writing a timeline for a sting or a render, follow `assets/sting-timeline.schema.json`, the input contract of `mark_motion_builder.py sting` and `render`.
- When listing delivered files, follow `assets/delivery-manifest.schema.json`, the input contract of `delivery_variants.py check`.
</resource_routing>

<output_format>
Deliver the animation, files, specification, critique or fix first. Then give only what someone needs to rebuild or trust it:

- the subject's behaviour in one line of actions, and the identifying relation;
- the sizes, durations and variants delivered, and the shortest faithful duration found;
- the build commands and the checks run, with PASS, WARN, FAIL or NOT RUN, and whether each ran on a draft or on the delivered files;
- alt text, the static partner and, when one was asked for, the reduced form;
- rights and approvals not obtained, and hosts, devices or conditions not tested.

Do not claim a render, playback, host test or validation that was not performed.
</output_format>

<constraints_reminder>
Before delivering, you MUST confirm: the master was not edited and rights are recorded; the settled state equals the approved mark in every file; sizes were judged at device size on both polarities; morphs rest on component, landmark and counter correspondence; short forms keep the measured identifying relation and none is below the shortest faithful duration; every state reads as a still without colour; every encode was decoded and every declared property was read from the file; and every check is reported only as run.
</constraints_reminder>

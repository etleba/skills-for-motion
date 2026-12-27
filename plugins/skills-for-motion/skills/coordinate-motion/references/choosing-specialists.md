# Choosing specialists

Specialists are drafted in `brief`, re-checked after `arc` and locked with the plan at the end of `storyboard`. `lookdev` and `experiment` may already call on them for a still or motion proof; phase 6 runs each one in full.

## Select

The table is a map, not the decision. For every skill whose row could plausibly apply, open its SKILL.md, read its routing table and script list, and write down what it would materially add to the selected direction. Select every skill that would raise the quality of the result. Record each skill as selected or skipped, with a reason drawn from what it owns, never from its name. The "route elsewhere" column says which skill owns the core of an overlapping problem. When the neighbour also contributes, select both and split the work by owned values. Aim for the best set, not the smallest and not the longest: each one selected must be used in full by its builder, so a skill chosen for show costs real time and gives nothing back.

Write each selected skill into the Skills column of the piece that uses it in the Builds table. `check` fails a selected skill that no builder has.

Four skills that anchor phases (`structuring-and-editing`, `timing-and-easing`, `compositing-and-encoding`, `making-motion-accessible`) and the three direction skills also appear here, for when their craft carries production.

| Skill | Select when the work contains | Route elsewhere when | Owns |
|---|---|---|---|
| `directing-motion` | always (one of the core three); in production also immersive, LED, projection or virtual production | — | thesis, invariants, exceptions, handoff |
| `developing-visuals` | always (one of the core three); in production also a cast, family or population of designed forms, and specialists' output redlined against the frames | locking a rendered look (`developing-looks`) | visual-thesis translation, target frames, redlines |
| `experimenting-with-motion` | controlled instability, boil, misregistration, glitch or image-operator treatment as the production technique; delivery under stressed viewing conditions | finishing a chosen direction without an open experiment | instability windows and seeds |
| `designing-motion-graphics` | moving graphic communication: titles, explainers, abstract or geometric animation, a graphic system's motion, SVG/SMIL or Lottie delivery, presenter builds | the subject is a mark (`animating-logos`), glyph-level type (`animating-text`), a status mark (`animating-icons-and-badges`) or a chart (`animating-data`) | grid and layout, vector construction, SMIL and Lottie files, safe areas |
| `animating-text` | type that carries the piece: kinetic titles, lyric or editorial type, captions as design, variable-font motion, moving type in other scripts | the words' story role (`structuring-and-editing`) | faces, type scale, word and glyph units, reading exposure of type |
| `animating-logos` | an identity-bearing mark or symbol in motion: reveals, stings, morphs, icon states of a brand symbol, size ladders, brand motion language, broadcast packages (idents, stings, lower thirds), recovering a mark from a raster | a mark whose job is status meaning (`animating-icons-and-badges`) | authoritative mark geometry, signature timing, mark delivery variants |
| `animating-icons-and-badges` | compact artefacts whose job is status or value: badges, status marks and glyphs, micro-widgets, sparklines and strips for READMEs, docs and app interfaces | an identity-bearing mark (`animating-logos`), a full chart (`animating-data`) | value-to-source binding, play policy, compact raster encodes |
| `animating-data` | real data changing on screen: chart transitions, rescales, explanatory data sequences, live feeds, values read back from pixels | a compact status mark (`animating-icons-and-badges`) | data joins and keys, domain and scale staging, value truth in the delivered pixels |
| `animating-characters` | a subject that performs: characters, creatures, mascots, acting objects; posing, weight, dialogue, rigging, capture | a rule-driven population (`animating-procedurally`) or solver-driven motion (`simulating-physics`) | performance intent, key poses, contact phases, rig controls |
| `animating-frame-by-frame` | authored frames: drawn, cut-out, stop-motion, rotoscoped, painted or collage shots; line boil; capture; zoetropes and printable strips | frames that are procedural, simulated or generated | exposure sheet timing, registration, capture records |
| `animating-procedurally` | motion from rules: parametric rigs, noise fields, seeded scatter and populations, grammars, data- or audio-driven parameters, reproducible frame output | hand-keyed performance (`animating-characters`) or physical solver set-up (`simulating-physics`) | seeds, parameter space, procedural graph and caches |
| `simulating-physics` | dynamics: particles, rigid bodies, cloth, soft bodies, hair, fluids, pyro, fields, constraints, inverse simulation, solver diagnosis | stylised physicality that is keyed (`timing-and-easing`, `animating-characters`) | units and scale, solver settings, cache identity, retime map |
| `animating-in-3d` | 3D scene state that determines motion: geometry, transforms, 3D cameras, deformers, instancing, materials, USD layering, captured or neural 3D as an editable scene, interchange | 2.5D parallax from stills (`directing-cameras`) | scene coordinate contract (units, axes), geometry contract, render sampling plan, interchange bakes |
| `directing-cameras` | a camera, depth or physical-surface decision: paths, framing and crops across aspects, lens, depth of field, shutter, parallax, cut continuity, plate matching, projection, LED and multiscreen | live show control (`making-motion-interactive`) | the authoritative camera, lens contract, aspect crops |
| `making-motion-interactive` | motion that answers input, state or live events: UI states, direct manipulation, interruption, loading and progress truth, scroll-linked motion, shared elements, runtime budgets, tokens, show control | fixed-length linear animation | state model, input mapping, motion tokens, runtime budget, live cue and clock authority |
| `syncing-to-sound` | timing or meaning that depends on sound, speech, music or haptics: sync and counterpoint, audio-reactive control, speech-driven type, haptics, timecode cues | — | audio clock, offsets, beat grid, cue map |
| `generating-with-ai` | generative or learned image and video systems: prompt and reference conditioning, image-to-video, video-to-video, temporal anchors, drift, learned restoration or upscaling | an editable neural 3D scene (`animating-in-3d`); deterministic restoration (`compositing-and-encoding`) | prompt contract, anchors, generation run manifest |
| `grading-colour-and-light` | colour or light decided through time: palettes and roles, colour transitions and animated gradients, theme switches, light for separation, colour scripts, footage correction, HDR and wide gamut, colour-managed video delivery | composite colour integration inside a shot (`compositing-and-encoding`, with the operation applied through this skill) | working space, view and display transforms, delivery tags, palette roles, colour script |
| `developing-looks` | always (one of the core three): the look must hold through camera moves, deformation, motion and delivery; materials, texture scale, edges, light ratios, tone, grain, sampling, a look lock across shots | deciding the visual direction itself (`developing-visuals`) | look transform (LUT or CDL), look lock, supersampling factor, output-proof coverage |
| `structuring-and-editing` | a finite sequence whose beats, reveals, reading time, rhythm, transitions, ending or loop carry the piece; reels, cutdowns, conforming to a changed cut, EDL, OTIO or XML interchange | a state graph with no fixed order (`making-motion-interactive`) | timebase, beat timing, cut list, owned cues across versions |
| `timing-and-easing` | a motion language for the piece: curve family, duration scale, springs, stagger and choreography rules, interruption policy; keyed physicality | runtime tokens inside an interactive product (`making-motion-interactive`) or brand signature timing (`animating-logos`) | motion language definitions |
| `compositing-and-encoding` | plates or footage to work on: keys and mattes, tracking and corner-pins, clean-up and restoration, stylised image treatments, effects integrated into a shot | 3D set-up (`animating-in-3d`), simulation (`simulating-physics`) or grading operations (`grading-colour-and-light`) | mattes and alpha convention, tracks, layer stacks, frame manifest |
| `making-motion-accessible` | accessibility the user asked for, or the accessible form as the job itself: auditing existing motion, reduced-motion variant sets, captions and description, localisation and right-to-left motion | — | requested accessible forms |

## Default ledger

Copy this into `project.md` and adjust it to the selection. Each value keeps exactly one owner. When the named owner is not selected, the first selected skill that produces the value owns it.

| Shared value | Owner |
|---|---|
| causal thesis, invariants, exclusions, exceptions | `directing-motion`; `developing-visuals` translates it into the visual thesis, and the causal thesis governs |
| master timebase, frame rate, duration | the time authority in `route.md`: `syncing-to-sound` when audio is the clock, `making-motion-interactive` when a runtime or live clock is, otherwise `structuring-and-editing` |
| beat timing and the locked animatic | `structuring-and-editing` |
| motion language: curve family, duration scale, spring set, stagger rules | `timing-and-easing`, locked with the experiment; each specialist derives its elements' timing from it with its own tools and records any departure as a motivated exception |
| camera and lens contract | `directing-cameras`, inside the scene coordinate contract owned by `animating-in-3d` |
| look transform (LUT or CDL) | `developing-looks` |
| working space, view and display transforms, delivery tags, palette roles | `grading-colour-and-light` when selected, otherwise the locked lookdev frames |
| faces, type scale, reading exposure | `animating-text` when selected, otherwise `designing-motion-graphics` |
| mark geometry and signature timing | `animating-logos` |
| data values, joins, freshness | the skill whose artefact shows the value |
| seeds, parameter spaces, caches, generation runs | the procedural, simulation or generative skill that created them |
| frame manifest, alpha convention | `compositing-and-encoding` |
| encoder and encode settings for a delivered file | the skill named in that file's delivery row |
| accessible forms, when requested | `making-motion-accessible` |

## Order

Run the locked file from `experiment` first; every specialist depends on it. Then space (3D scene contract, camera), then performers (characters, frame-by-frame, procedural, data, type, marks, badges, graphics, generative), then surface (colour, look lock). Run physics after whatever it collides with or is driven by. Use proxies to unblock parallel work and mark the assumption each proxy embodies. When an upstream value changes, reissue the downstream work before judging it.

## Worked examples

These show how the table resolves; they are not templates.

| Prompt | Specialists | Time authority | Why each was selected |
|---|---|---|---|
| "Four-second logo sting for our podcast intro, on the theme music" | `animating-logos`, `syncing-to-sound`, `grading-colour-and-light`, `timing-and-easing` | `syncing-to-sound` | the mark's geometry and signature timing; the music clock and hit points; the tagged video encode; the motion language the sting hits with |
| "Sixty-second social explainer of our quarterly metrics with voice-over" | `animating-data`, `designing-motion-graphics`, `animating-text`, `syncing-to-sound`, `structuring-and-editing`, `grading-colour-and-light` | `syncing-to-sound` (the voice-over) | value truth in the charts; the graphic system around them; type the viewer must read; speech timing; beats, reading time and cutdowns; the tagged MP4 |
| "Upload control: idle, dragging, uploading, done and error states" | `making-motion-interactive`, `animating-icons-and-badges`, `timing-and-easing` | `making-motion-interactive` | the state graph, interruption and progress truth; the 24 px state glyph's status meaning and pixel craft; the curve family the states share |
| "Scroll-linked hero: a paper boat crossing a stormy sea of product cards" | `animating-procedurally`, `directing-cameras`, `making-motion-interactive`, `developing-looks` | `making-motion-interactive` | the sea as an art-directed noise field rather than a fluid solve; scroll parallax; scroll ranges and runtime budget; a look that holds while moving |

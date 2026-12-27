# Skill catalogue

All 24 skills in Skills for Motion v1.0.0, grouped by family. Each skill is a folder with a `SKILL.md`, and most have `scripts/`, `references/` and `assets/`. Script counts are entry-point scripts (the ones you run); each skill also has shared helper modules that are not counted here. Totals: 331 entry-point scripts (324 in the 23 specialists, 7 in `coordinate-motion`).

The "when to use" and "when not to" lines are taken from each skill's own `description` field, which is what a host reads to decide whether to load the skill. For a whole project, start with [`coordinate-motion`](../plugins/skills-for-motion/skills/coordinate-motion/SKILL.md); for a single question, go straight to the specialist.

Token cost, as reported by `claude plugin details` (Claude Code 2.1.330, estimates): about 3.9k tokens of skill descriptions are always loaded; invoking one skill costs roughly 3.2k to 6.3k tokens. `coordinate-motion` is about 2.5k (its characters divided by four), plus 1k to 3k for the file of the phase it is in.

## The coordinator

### coordinate-motion

The conductor: runs a whole motion project from brief through directions, experiments, specialists and delivery by routing work across the other 23 skills.

- **When to use it.** When someone wants a finished motion piece or system (animation, explainer, title or logo sting, kinetic type, character, data, 3D, procedural or interactive motion) that more than one motion skill should shape, or asks where to start, and when work in one motion skill reaches a question another owns.
- **When not to.** Not for a single value, diagnosis, check or conversion one motion skill answers (an easing, a GIF artefact, SVG to Lottie): go straight to that skill.
- **Scripts.** 7 entry-point scripts.
- **Size.** `SKILL.md` is about 100 lines and stays loaded; each phase has its own file in `references/`, and `workspace.py status` names the one to read.
- **Showcase by default.** A finished piece is made to nine checkable tests unless you ask for something plainer.
- **Receipts.** Whoever builds a piece loads the skills itself and leaves a receipt for each; `workspace.py check` fails when one is missing, empty or untrue.
- **Accessibility is opt-in here.** The coordinator builds or checks accessibility only when the brief asks for it (its `SKILL.md` records a silent brief as "not requested"), so ask for it explicitly if the piece needs it.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/coordinate-motion/SKILL.md), [`references/`](../plugins/skills-for-motion/skills/coordinate-motion/references), [`assets/`](../plugins/skills-for-motion/skills/coordinate-motion/assets), [`scripts/`](../plugins/skills-for-motion/skills/coordinate-motion/scripts)


## Direction and foundations

### directing-motion

Art-directing a motion production: setting the concept, visual territories and temporal hierarchy, then critiquing and handing off to specialists.

- **When to use it.** When the main job is setting, testing, correcting, or carrying a coherent visual-temporal direction through motion.
- **When not to.** Do not use for static-only design with no temporal behaviour to direct or evaluate.
- **Scripts.** 12 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/directing-motion/SKILL.md)

### developing-visuals

Deciding and testing what motion work should look like before and during production, through style frames, shape language, references and handoff.

- **When to use it.** When the job is deciding, testing, revising or handing over a visual direction for work that moves.
- **When not to.** Do not use for static-only design with no temporal behaviour, for locking and proofing a final look through a renderer, or for animating the performance itself.
- **Scripts.** 14 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/developing-visuals/SKILL.md)

### experimenting-with-motion

Exploring and comparing new motion languages through measured experiments such as controlled glitch, instability, variation series and factorial tests.

- **When to use it.** When the job is exploring, comparing or choosing between motion directions through experiments.
- **When not to.** Do not use to finish or polish a chosen direction, or for static-only design with no temporal behaviour.
- **Scripts.** 12 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/experimenting-with-motion/SKILL.md)

### timing-and-easing

The shared temporal foundations of motion: attention order, durations, easing, springs, paths, choreography, loops and a reusable motion language.

- **When to use it.** When the unresolved problem is temporal behaviour itself across graphic, character, spatial, interactive, editorial or simulated work.
- **When not to.** Do not use for a static-only design decision.
- **Scripts.** 17 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/timing-and-easing/SKILL.md)


## Type, logo, graphics and data

### animating-text

Designing and producing kinetic type where reading order, glyph form, rhythm, variable fonts and localisation change over time.

- **When to use it.** For kinetic titles, lyric/editorial type, animated captions, typographic transitions, variable-type motion and motion-ready type systems.
- **When not to.** Do not use when the task is purely static typography with no temporal behaviour to design or evaluate.
- **Scripts.** 11 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/animating-text/SKILL.md)

### animating-logos

Animating and delivering logos and symbols, from reveals and morphs to size ladders and broadcast idents, while keeping the identity intact.

- **When to use it.** When the job is a mark's, symbol's or identity's temporal behaviour, construction at size, correspondence, delivery or handoff.
- **When not to.** Do not use for static-only design with no temporal behaviour to design or evaluate, or for tiny status badges and data marks.
- **Scripts.** 12 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/animating-logos/SKILL.md)

### animating-icons-and-badges

Building tiny animated or static badges, status marks and sparkline widgets for READMEs and interfaces with honest values and settle-first motion.

- **When to use it.** When the job is a compact artefact's content, motion, rendering, validation or delivery.
- **When not to.** Do not use for static-only design with no temporal behaviour to design or evaluate.
- **Scripts.** 12 entry-point scripts.
- **Known limitation.** `compact_motion_builder.py` uses a fixed 3 px rise.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/animating-icons-and-badges/SKILL.md)

### animating-data

Moving charts and information graphics truthfully from real data, with pixel-level checks that the delivered frames still say what the data says.

- **When to use it.** When the job is how data or information changes over time on screen, its rendering to frames or SVG, its accessible equivalents or its checking.
- **When not to.** Do not use for static-only charts with no temporal behaviour, or for tiny badges and status marks.
- **Scripts.** 10 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/animating-data/SKILL.md)

### designing-motion-graphics

Designing and delivering moving graphic communication such as titles, explainers and abstract animation, with grid, vector and SMIL (SVG's declarative animation) or Lottie craft.

- **When to use it.** When the job is moving graphics, title or explainer sequences, abstract or geometric animation, or a graphic system's motion, critique or production.
- **When not to.** Do not use for static-only design with no temporal behaviour to design or evaluate.
- **Scripts.** 17 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/designing-motion-graphics/SKILL.md)


## Character, frame, 3D and camera

### animating-characters

Making a character, creature, mascot or acting object perform convincingly: posing, weight, gaze, dialogue, rigging and capture.

- **When to use it.** When the main problem is how a subject performs through time.
- **When not to.** Not for rule-driven populations (animating-procedurally), solver-driven dynamics (simulating-physics) or static design with no temporal behaviour.
- **Scripts.** 16 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/animating-characters/SKILL.md)

### animating-frame-by-frame

Planning, capturing and delivering animation made from individual authored frames, such as drawn, stop-motion, rotoscoped and collage work, including loop and GIF/APNG/WebP encoding.

- **When to use it.** When the job is made frames, their timing, layering or physical capture.
- **When not to.** Do not use for static-only design with no temporal behaviour, or for motion that is procedural, simulated or generated rather than built from authored frames.
- **Scripts.** 13 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/animating-frame-by-frame/SKILL.md)

### animating-in-3d

Designing, rendering and handing off 3D motion where geometry, cameras, deformers, materials and scene state decide the result.

- **When to use it.** When spatial representation or 3D scene state materially determines motion.
- **When not to.** Not for static-only modelling with no temporal or delivery behaviour to solve.
- **Scripts.** 26 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/animating-in-3d/SKILL.md)

### directing-cameras

Planning and checking camera moves, framing, lens, depth, parallax and cut continuity, and mapping to physical surfaces and venues.

- **When to use it.** When the job is a camera, depth or physical-surface decision that needs computing, rendering, checking or delivering.
- **When not to.** Do not use for static layout with no camera, depth or surface to plan, or for live show control and sync, which belong to interactive work.
- **Scripts.** 12 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/directing-cameras/SKILL.md)


## Simulation, procedural and AI

### simulating-physics

Designing, running, caching and integrating physical simulation (particles, cloth, fluids, rigid bodies and more) as art-directed motion.

- **When to use it.** For dynamics, inverse simulation, solver diagnosis, physical parameter search, simulation art direction, production or handoff.
- **When not to.** Do not use for static-only design with no temporal behaviour to design or evaluate.
- **Scripts.** 22 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/simulating-physics/SKILL.md)

### animating-procedurally

Generating motion from rules rather than keyframes: parametric rigs, noise, seeded populations, loops and reproducible frame output.

- **When to use it.** When the job is a procedural system's design, generation, measurement or delivery.
- **When not to.** Do not use for hand-keyed character animation, physical solver set-up or static-only design with no temporal behaviour.
- **Scripts.** 14 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/animating-procedurally/SKILL.md)

### generating-with-ai

Making and diagnosing motion with generative or learned image and video models, including conditioning, anchors, drift control and handoff.

- **When to use it.** For prompt/reference conditioning, image-to-video and video-to-video work, temporal anchors, long-horizon drift, prompted segmentation, learned restoration/super-resolution, LPIPS/DISTS comparison, multi-view learned scenes, external model/render adapters and production handoff of generated media.
- **When not to.** Not for editable 3D scenes (animating-in-3d), deterministic restoration (compositing-and-encoding) or static-only image work.
- **Scripts.** 12 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/generating-with-ai/SKILL.md)


## Colour, look and compositing

### grading-colour-and-light

Planning, measuring and delivering colour and light over time, from palettes and gradients to grading, HDR and colour-managed output.

- **When to use it.** When colour or light is what is being decided, checked or delivered in time-based work.
- **When not to.** Do not use for static-only design with no temporal behaviour to design or evaluate.
- **Scripts.** 15 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/grading-colour-and-light/SKILL.md)

### developing-looks

Developing, locking and proofing the look of moving images (materials, light, tone, grain) so it survives camera moves, motion and encodes.

- **When to use it.** When a render, style frame, asset or sequence must hold a designed look through camera moves, deformation, motion and delivery.
- **When not to.** Do not use for a single static image with no motion, sequence or delivery to test.
- **Scripts.** 8 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/developing-looks/SKILL.md)

### compositing-and-encoding

Compositing, cleaning, stylising and encoding footage or frame sequences, with mattes, alpha, tracking and decoded quality checks.

- **When to use it.** When the job is a shot, frame or sequence to composite, clean, stylise, time, export or verify.
- **When not to.** Do not use for static-only design with no temporal behaviour to design or evaluate, for 3D asset or simulation setup, or for grading operations the colour Skill owns.
- **Scripts.** 14 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/compositing-and-encoding/SKILL.md)


## Sound, edit, interaction and access

### syncing-to-sound

Making motion whose timing depends on sound, speech, music or haptics, including audio-reactive control and cue-based live playback.

- **When to use it.** For audiovisual synchrony and counterpoint, audio-reactive control, kinetic type from speech, sonic narrative roles, vocal doubling, haptic feedback, audio-clock and cue-map design for live playback, accessible sensory alternatives and final multisensory delivery.
- **When not to.** Not for producing or mixing the audio itself, or for show-control and UI state machines (making-motion-interactive).
- **Scripts.** 11 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/syncing-to-sound/SKILL.md)

### structuring-and-editing

Shaping a finite sequence as story and edit: beats, reveals, rhythm, transitions, animatics, and editorial interchange such as EDL (edit decision list) and OTIO (OpenTimelineIO).

- **When to use it.** When the job is a finite sequence's story structure, timing, edit or reconform.
- **When not to.** Do not use for static-only design with no temporal behaviour to design or evaluate.
- **Scripts.** 12 entry-point scripts.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/structuring-and-editing/SKILL.md)

### making-motion-interactive

Building motion that reacts to input, state and live events, from UI states and scroll effects to runtime budgets and live show control.

- **When to use it.** When the job is motion that must react to people, data or operators in real time.
- **When not to.** Do not use for fixed-length linear animation with no interaction, state or live behaviour to design or test.
- **Scripts.** 18 entry-point scripts.
- **Known limitation.** Browser capture (`browser_frame_capture.py`) drives a locally installed Chrome, Edge or Chromium and is environment-sensitive in headless containers.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/making-motion-interactive/SKILL.md)

### making-motion-accessible

Making motion usable by more people: flash and vestibular screening, reduced-motion variants, captions, contrast, localisation and review.

- **When to use it.** When the job is whether motion can be seen, read, operated or tolerated, or building its accessible form.
- **When not to.** Do not use for static-only design with no temporal behaviour to design or evaluate.
- **Scripts.** 14 entry-point scripts.
- **Known limitation.** `inclusive_motion_builder.py snippet` rejects SVG input.
- **Files.** [`SKILL.md`](../plugins/skills-for-motion/skills/making-motion-accessible/SKILL.md)


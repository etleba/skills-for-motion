---
name: coordinate-motion
description: "Plan and run a whole motion-design project from prompt to delivered files across the 23 skills-for-motion specialists: brief and interpretation check, three directions, roughs, style frames, a motion experiment and timing lock, the project's specialists in dependency order, rendering, encoding and review. Use when someone wants a finished motion piece or system (animation, explainer, title or logo sting, kinetic type, character, data, 3D, procedural or interactive motion) that more than one motion skill should shape, or asks where to start, and when work in one motion skill reaches a question another owns. Not for a single value, diagnosis, check or conversion one motion skill answers (an easing, a GIF artefact, SVG to Lottie): go straight to that skill."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13) with Pillow, imageio-ffmpeg and numpy (requirements.txt). Some scripts also need ffmpeg on PATH for encode and decode checks, a local Chrome, Edge or Chromium for browser capture and Blender if you hand off 3D work."
---

# Coordinate Motion

Run a motion project the way a studio would: one direction, carried from the prompt to delivered files by the right specialists in the right order.

This skill routes; the 23 motion skills do the work. Every phase below names the skills it always loads, the skills it loads when a trigger holds, the decision to raise in each one and the scripts that decision will run. The middle of the workflow is the project's specialists, chosen during planning and run in dependency order. The delivered work stays exactly what the user asked for (a loop, a sting, a component, a film, a system); the depth is in the process, not in extra deliverables.

A request for a delivered piece is a project, however small: scale the workflow down, never out. A request for a value, a diagnosis, a check or a conversion is a bounded question and goes straight to the skill that owns it.

## Non-negotiable rules

1. **Stop at every user stop.** The workflow has seven (User stops, below). At each one, show the work, ask, and end the turn; start nothing that depends on the answer until it arrives. Never fold two stops into one message, and never take silence, praise for an earlier stop or the user's enthusiasm as an answer to a later one. Only an unattended run or an explicit "just make it" lets you choose for the user, and the choice is then recorded as agent-chosen.
2. **Route; don't do the specialists' work.** Each step loads its skill and runs that skill's own routing, references, scripts and hard gates. Producing a skill's result from memory, or writing a new script for a job a loaded skill's script already does, is forbidden. When a skill's own SKILL.md disagrees with this skill, the skill wins, except on accessibility (below); record the drift in `project.md`.
3. **Keep one creative through-line; parallelise the mechanical work.** One causal thesis runs from the brief to the delivered files. Specialists are skills loaded in this context, and interpretation, direction, selection and judgement of the work never leave it. Bounded mechanical jobs run in subagents or in the background while you keep working (Parallel work, below).
4. **Decide every conditional route explicitly.** A conditional route is a decision, not an invitation to skip. Record each one in `project.md` as loaded or skipped, with a one-line reason.
5. **Use the highest-quality set of skills that will contribute.** Select every skill that would materially improve the result, and decide by what it actually owns (its routing table, references and scripts), never by its name. Skip a skill only when reading it shows it adds nothing this project needs.
6. **Start with a concept, not an effect.** Name what movement means here and, where possible, one shared cause that several elements answer to. "Fade in, slide over, add parallax" are techniques, not concepts.
7. **Write three genuinely different directions.** They differ in a governing relationship (causal model, spatial logic, material response, camera, type behaviour, rhythm, construction). Palette, finish, renderer or layout swaps are one direction.
8. **Prove stills and motion before production.** Visible roughs come first; then style frames at delivery size and a moving experiment, in the order the bigger risk dictates. Both gates pass before any specialist starts. Motion must not hide a weak still, and a still must not stand in for motion.
9. **Give each shared value one owner.** Timebase, motion language, camera, colour transforms, type, geometry and frame manifest each have exactly one authoritative skill in the ledger.
10. **Choose the medium on merit.** The medium follows the concept within what the surface allows; do not default to SVG, 3D, video or web animation. Renderers stay native to their backend and converge only at the declared frame or format boundary.
11. **Report only what ran.** Use `PASS`, `WARN`, `FAIL` and `NOT RUN` only for checks that actually ran, and name the files they ran on. Script output informs judgement; it never stands in for looking at the work at real size and speed.
12. **Deliver what was asked.** Keep editable source and the supporting assets. Do not turn the job into documentation. Edit the user's files only inside the write boundary agreed in `route.md`; outside it, hand over an unapplied snippet.
13. **Load the core three on every project.** `directing-motion`, `developing-visuals` and `developing-looks` load at the phases set out under The core three, whatever the medium. This is not optional, and reading their floors in this file does not count as loading them.

## How every turn runs

**Open every message with the status line** printed by `python3 "<CM>/scripts/workspace.py" status "<WORKSPACE>"`, for example `Phase 3/9 storyboard · done: coordinate, brief, arc · next stop: storyboard (the contact sheet and the plan lock)`. Before the workspace exists, write `Phase 0/9 coordinate · next stop: start`. It tells the user where the project stands, and it tells you what this turn is for.

**The first message is the start stop.** Say in two or three sentences how you read the request and what will come out of it, then ask the opening decisions as one batch of one-line questions, and end the turn. Ask only what the prompt and the supplied files leave open:

1. Where it plays and for how long: the placement (a feed, a site hero, a broadcast slot, someone's edit), the length or loop, the sizes and aspects.
2. The target format. When it goes into an edit: that edit's exact frame rate (25, 24000/1001…), frame size, codec and whether it needs alpha. Otherwise: the files to deliver.
3. Sound: is there a track, voice-over or music to time to, and is it the clock?
4. Source files: the mark, fonts, palette, guidelines, footage or data the piece must be built from rather than imitated.
5. Subagents: may bounded mechanical jobs go to subagents (a smaller, faster model is fine) while you keep the creative work?
6. Directions to carry: three directions are always written; should one go forward to roughs, or two or three side by side?

**Hard stops.** A stop message holds the status line, the work (sent or shown at delivery size), the decisions needed as one batch of one-line questions, and nothing else. Background jobs already running may finish; nothing that depends on the answer starts. Record the answer in the Stops table of `project.md`, in the user's words.

**Gate each phase boundary.** Before starting a phase, run `python3 "<CM>/scripts/workspace.py" check "<WORKSPACE>" --through <the phase just finished>`. A FAIL means that phase is not finished: fix what it names, or, when it names a stop, ask.

**Carrying more than one direction multiplies the work, never the shortcuts.** Each carried direction gets its own roughs, style frames and experiment; each stop shows them side by side; narrowing happens at a stop, by the user. Two carried directions never collapse into one later approval.

**Ask whenever the answer changes what you build** (a crop, a word, a beat, a colour role, a scope question). Collect such questions for the next stop instead of guessing, and instead of dripping them one per message.

**A missing tool is a proposal, not an improvisation.** When a check or operation the work needs has no script in the library or in `<CM>/scripts`, name the gap, propose the tool (its inputs, its output and the check that would show it works) and build it only after a yes. Until then, record that check as `NOT RUN`. A throwaway script is never presented as a check.

## Working practice

These hold in every phase, for supplied media as much as for your own renders.

**Review through five channels, and say which ran.** Seen: watched at real size and speed on the target surface, scrubbing only to diagnose. Heard: played with sound, then muted. Read: every word on screen readable in the time it is up, at delivery size. Measured: the scripts, run on the decoded file. Felt: a first-reaction note of two or three lines, written after one viewing at speed and before any measurement, so the numbers do not overwrite the impression. A review that only measured has not been reviewed.

**Look after every render.** A render is not done until its decoded output has been probed (`footage_probe.py`) and looked at: a review sheet (`review_sheet.py`), the sheet itself at size, then playback. Report what you saw, not what the export settings promised.

**Settle the rate first.** Before any timing work, fix the timebase from the time authority and write it as an exact rational: 24000/1001, not 23.976; 30000/1001 with drop-frame timecode where the edit uses it. Footage at another rate, and variable-rate phone or screen captures, are conformed explicitly and the conform is recorded. Never time against a file whose rate you have not probed.

**Measure decoded files.** Size, rate, frame count, alpha, colour tags and loudness are read from the written file, never from the settings that wrote it.

**Inspect supplied footage before using it.** Probe every file together with `footage_probe.py` (re-encoded duplicates, mixed or variable rates, odd sizes, missing colour tags, sequence gaps). Find the cuts and holds in a supplied edit with `cut_detect.py` and look at both sides of each cut with `review_sheet.py` `--cuts`. Measure supplied sound with `loudness.py`. Check front-camera and screen-recorded footage for mirroring (text and logos reading backwards give it away), and flip it deliberately, never by accident.

**Build into someone else's edit by their numbers.** When the piece drops into an edit, get its comp size, exact frame rate, duration in frames, safe box, brand colours and fonts, and any word or beat times before building. Deliver with straight alpha through `overlay_export.py` (ProRes 4444 or QuickTime Animation, decoded back and compared, with a poster and the visible bounds), and check the files against the spec with `delivery_spec.py`.

**One lens per pass.** Review in passes (story and timing; composition and read; motion; colour and look; sound; delivery), each fixing only its own layer, in `directing-motion`'s repair order.

**Versions sit side by side.** Write v001, v002 and so on, never over the last version; the scripts here refuse to overwrite without `--force`. Compare each revision with the one before it.

**A swing goes beside, not instead.** A bold idea nobody asked for is a labelled alternative next to the version that answers the brief, never a replacement for it.

## The core three: always load them

`directing-motion`, `developing-visuals` and `developing-looks` are loaded on every project, through the skill mechanism, at the phases in this table. Follow each one's routing, references, scripts and hard gates as you would any skill. The floors below are copied from their own constraints and methods so that a skipped load shows in the work. They are the minimum their work must clear, not a substitute for loading them, and where a loaded skill says more or differently, the skill wins. Record each load in `project.md` under Skills loaded; the completeness gate fails without all three.

| Skill | Load at | Owns |
|---|---|---|
| `directing-motion` | `brief`, `arc`, `storyboard` (plan lock), `specialists` (integration), `review` | causal thesis, territories, hard gates, repair order, handoff |
| `developing-visuals` | `storyboard`, `lookdev`, `specialists` (redlines), `review` (revisions) | visual thesis, structure before finish, the frame set, hardest conditions |
| `developing-looks` | `lookdev`, `experiment`, `rendering`, `delivery`, `review` | look thesis, wedges, motion and delivery proof, look lock |

**`directing-motion` floor**

- The direction is a causal proposition: what acts, which visible relationships change, what the viewer should understand or feel, and the moment or response that would falsify it. A thesis that predicts no concrete decision about staging, hierarchy, material, camera, type, timing, sound or interaction is still an adjective.
- Observed subject material, interpretation and invented fiction stay labelled apart.
- Territories differ in a governing relationship; palette or finish alone makes a variation of one territory. Combine territories only when their causal rules and production assumptions are compatible. Each states what causes change, its first, next and last read, its invariants, its hardest condition and the cheapest proof that could reject it.
- A baseline comes before any exception, and every exception has a motivating condition, a temporal scope and a return or new-state rule.
- Hard requirements gate the alternatives before any preference comparison.
- Approval rests on representative difficult states and a moving proof at target speed, size, aspect and display, never on a hero frame.
- Reduce competing prominence before escalating the focal cue; stillness, holds and low-density passages are active resources.
- Repair at the earliest responsible layer, in this order: premise and product truth; subject and causal proposition; hierarchy and focal ownership; continuity and timing; physical, material and camera behaviour; production and delivery fidelity; surface finish.
- Review at intended playback speed, scrubbing only to diagnose, on the densest composition, the largest displacement, the smallest size, first and repeated viewing, the fastest and slowest beats, interruption or restart, loop seams, first and last frames, crop and aspect variants, alternate language and silent playback.
- A direction is ready to hand off when another practitioner could build a representative scene from its rules without returning to the moodboard.

**`developing-visuals` floor**

- Nothing is drawn before a written visual thesis exists: audience and viewing condition, point of view, the tension, three to seven world invariants, variable axes, exclusions and proof scenes. It must predict choices in six or more domains and in the hardest scene.
- Options differ in a governing idea (proportion, silhouette, construction, causal model, camera logic, timing), never in colour, trim or surface alone. Build a structural opposite before developing a favourite.
- The frame set covers identity, quiet, peak, type, transition, risk and format, each annotated with its implied motion and blocked in flat layers.
- Structure comes before finish: three to five masses, hierarchy settled in values and silhouette at delivered size, and the read confirmed in value groups, a squint and greyscale. Colour, glow, blur or texture never carry a read the values do not; a hue-only read is declared and tested.
- Judge on the hardest condition, in motion: the smallest size, an extreme pose, the densest composition, the fastest move, repeated viewing. A still approved alone is not motion-ready.
- Identity gaps are protected through poses, contacts, camera moves and reduced sizes; tangents and mergers are fixed by pose, staging or spacing, never by an outline.
- Every detail has a parent mass, rhythm or purposeful counterpoint; density follows the focus, and quiet areas stay quiet.
- Refine large to small: proportion and mass, planes and transitions, curves and joins, edges, then detail, each stopped at the fidelity the delivered size shows.
- A revision is the smallest edit that owns the problem, compared with the previous version, including any change outside its region.
- The handoff gives rules as relationships with ranges, examples and counterexamples, marked fixed, preferred, optional or unresolved, and two people can reproduce the look from it.

**`developing-looks` floor**

- The look is a thesis before any parameter is tuned: what the viewer perceives, three to five anti-targets and the observation that would reject it. Adjectives that two people would build differently are rewritten as variables.
- A wedge holds scene, light, camera, exposure, renderer settings and display transform fixed, varies one interpretable parameter (or a declared pair or grid), and extends its bracket until a failure edge is seen.
- Approval is given on the real artwork or geometry, at delivered size, in motion and through the named display transform, and for lit work under diagnostic and narrative light; never from a single still, a shader ball or the beauty light alone.
- Exposure, white balance and light mixing act on linear values, perceptual saturation on Oklab, and a LUT or CDL only on the encoding it was built for. The look transform and the display transform stay separate, named and versioned.
- Every texture and mark system has a chosen attachment space, measured on moving frames through camera moves, deformation, reveals and stops.
- Supersampling scales every spatial quantity, reduces in linear light premultiplied by alpha and is judged at delivered size; it is no cure for temporal aliasing or sampling noise.
- Before the lock, the look is proofed through the real delivery chain (resize, sharpening last, bit depth and dither, chroma subsampling, the actual codec) and on the target displays.
- Diagnose in causal order: intent, form, value and material, light, roughness, texture mapping, colour pipeline, stylisation, finish.
- The lock names relationships with ranges, reasons and exceptions, and any renderer, denoiser, colour-configuration or asset change after approval is regressed against the reference frames.

## Invocation and handover

**Find the library.** Load one motion skill (in Claude Code, the Skill tool with `skills-for-motion:directing-motion`; in Codex, `$directing-motion`). The host reports its base directory; the parent of that directory is the library root. Write that absolute path into `project.md` under Route and write it literally into every command, because shell variables do not survive between tool calls in most hosts. `<LIB>` below stands for that path.

**Load a skill** through the host's skill mechanism when its phase runs (`skills-for-motion:<name>` or `$<name>`). With no skill mechanism, read `<LIB>/<name>/SKILL.md`.

**This skill's own scripts.** `<CM>` stands for this skill's folder, the base directory the host reported when it loaded coordinate-motion; write it literally too. `<CM>/scripts` holds the cross-cutting tools no single motion skill owns: `workspace.py` (doctor, init, status, check, hash), `footage_probe.py`, `cut_detect.py`, `review_sheet.py`, `loudness.py`, `delivery_spec.py` and `overlay_export.py`, and `<CM>/assets/delivery-spec.example.json`. Each takes `--help` and `--self-test`. If the folder is missing (the skill was saved without it), say so at the start stop, use the library's nearest tools, and record these checks as `NOT RUN`.

**Run scripts** as `python3 "<LIB>/<skill>/scripts/<script>.py"` (`python` where `python3` is absent). Do not add `-I` and do not use `-m`: many of the library's scripts (over a third, when last checked) import helpers from their own folder, and both forms remove that folder from the import path. Run `--help` before first use. Before relying on a script in a new environment, run its self-test: usually `--self-test`, though a few scripts take a `self-test` subcommand instead. `workspace.py doctor` `--self-tests` runs this skill's own self-tests in one go.

**Hand over** to a skill with:

- the decision to settle;
- the thesis, invariants, ranges, exclusions and motivated exceptions from `project.md`;
- the route facts it must build to: surface, sizes, aspects, themes, frame rate, formats and time authority;
- the values it owns and the values it must respect, with their owners and interface conventions (units, axes, timebase, colour and alpha, cue IDs);
- the exact locked inputs, with versions or hashes, and the proof they passed, at what size and speed;
- the accessibility line from the card;
- the open question, unresolved risks and checks `NOT RUN`.

Leave out rejected routes and the history. The skill then reads in full the references its routing table names for the decision, sets its scripts' inputs and options from those references and its assets, runs the scripts on the real inputs, builds from their output, applies its hard gates and writes into its phase folder. Work passes between skills as the owner's published files (frames, cue maps, manifests, SVG) in their declared formats; any format conversion is explicit and recorded.

**Accessibility is opt-in, and this overrides loaded skills.** Build or check accessibility only when the user asks, and only the forms they ask for: reduced-motion or static equivalents, captions, transcripts, audio description, alt text, pause and stop controls, flash and flicker screening, WCAG or APCA contrast and colour-vision checks, motion-exposure and camera-comfort screening, inclusive review. Record the answer in the card (a silent brief means not requested) and pass it in every handover. When it is not requested, a loaded skill's accessibility clauses do not apply: it does not ask, does not build those forms and does not run those screens. Where a script enforces one by default, switch the option off, or report that finding as not requested rather than as a failure. Craft that only looks similar stays part of the work: the settled base state an SVG shows on hosts that cannot animate, and legibility at delivery size.

**The workspace is the memory.** `project.md` and the phase folders hold the project. Before starting or resuming, read `project.md`, run `workspace.py status`, and carry on from the first phase that is not done.

**Existing results count.** When the user brings an approved direction, storyboard, style frames, brand motion guidelines, a locked animatic or a locked edit, mark that phase done in `project.md`, citing the evidence, rather than re-running it.

**When nobody answers.** In an unattended run, or when the user says "just make it", do not wait at a user stop: choose, record the choice and its reason in `project.md` as agent-chosen, continue, and show the alternatives beside the delivery.

**Parallel work.** Never sit waiting on one job while other work is ready.

- **Ask once, at the start.** The host will not start subagents unasked, so the opening decisions ask whether you may hand mechanical jobs to subagents while you work; record the answer in the card. If nobody can answer, do those jobs yourself, but still run long jobs in the background.
- **Delegate** a job that is bounded and mechanical: named inputs, a named skill and script or operation, an explicit output path in the workspace, and a check that says whether it worked. Examples: separating masks and mattes; raster tracing, skeleton and centreline extraction; format, colour and alpha conversions; frame-folder checks and manifests; contact, temporal and review sheets; batch encodes with decode comparisons; delivery-spec, loudness and cut-lock checks; wedges and parameter sweeps on declared axes; a loaded skill's checks on named files; footage, font and audio inspection in `brief`.
- **Keep** everything that decides what the work is: interpretation, the three directions, choosing treatments, art direction, setting the ranges a sweep explores, ledger decisions, judging frames at size and speed, and every user stop.
- **Brief the subagent** with the skill to load, the handover items above, the exact output paths and the check to run, and have it report what it ran with each status. Look at its outputs yourself before building on them; its report is not a review.
- **Run independent jobs at once,** and start the next piece of work instead of waiting for a result it doesn't need. Each file has one writer at a time: a subagent writes only to the paths it was given.
- **Run long jobs in the background** (simulations, renders, encodes, generations), logging to `logs/` in the workspace. Check the log at natural breaks instead of polling it, and keep working on something that does not depend on the result.

**Hand off entirely** only when the user names another installed skill as the owner of a self-contained workflow. README badges and compact status marks run through this skill with `animating-icons-and-badges`.

## User stops

Show the work and record the answer in `project.md` at each stop. Keep each message to what the user must decide.

| Stop | Show | Ask |
|---|---|---|
| start | how you read the request | the opening decisions (How every turn runs), in one batch |
| end of `brief` | `interpretation-check.md` | correct any misreading, in one batch of one-line questions |
| end of `arc` | the three directions | select, combine or mutate |
| end of `storyboard` | the contact sheet and the plan lock | react to the roughs; confirm the medium |
| end of `lookdev` | the style frames at delivery size | approve or give notes |
| end of `experiment` | the prototype and the lock | approve the timing lock |
| end of `review` | the delivered files and the delivery note | accept, or name what to change |

## The project card

Create `project.md` in `coordinate`, fill it in `brief`, and keep it current. It is the single page a returning person reads.

```markdown
# Project: {{PROJECT}}

## Card
| Field | Value | Status (stated / inferred / missing) |
|---|---|---|
| Project | {{PROJECT}} | |
| Goal | {{GOAL}} | |
| Context / surface | {{CONTEXT}} | |
| Creative direction | {{CREATIVE_DIRECTION}} | |
| References / existing material | {{REFERENCES}} | |
| Required output | {{OUTPUT}} | |
| Constraints | {{CONSTRAINTS}} | |
| Sound | none / supplied track / to be made; whether it is the clock | |
| Directions carried | how many go forward to roughs (asked at the start) | |
| Accessibility | requested / not requested (silence = not requested); forms asked for | |
| Subagents | allowed / not allowed for mechanical jobs (asked at the start) | |

## Route
Library path · surface and its forced constraints · feasible media · behaviour (linear / looping / stateful / live) · formats · locked medium and renderer · time authority · write boundary

## Thesis
Causal proposition · falsifier · invariants · ranges · exclusions · motivated exceptions

## Phases
Status is todo, active, done, or done (existing) when the user brought the result; Evidence names the files.

| Phase | Status | Evidence |
|---|---|---|
| 0 coordinate | active | |
| 1 brief | todo | |
| 2 arc | todo | |
| 3 storyboard | todo | |
| 4 lookdev | todo | |
| 5 experiment | todo | |
| 6 specialists | todo | |
| 7 rendering | todo | |
| 8 delivery | todo | |
| 9 review | todo | |

## Stops
Fill Answer with the user's answer in their words, or "agent-chosen" with a matching Agent-chosen row.

| Stop | Shown | Answer |
|---|---|---|
| start | | |
| brief | | |
| arc | | |
| storyboard | | |
| lookdev | | |
| experiment | | |
| review | | |

## Route decisions
| Phase | Route | Loaded / skipped | Reason |
|---|---|---|---|

## Skills loaded
| Skill | Phase | Decision raised |
|---|---|---|

## Specialists
| Skill | Selected | What it adds here | Owns |
|---|---|---|---|

## Ledger
| Shared value | Owner |
|---|---|

## Agent-chosen
| Stop | Choice | Reason | Alternatives shown at delivery |
|---|---|---|---|

## Not run
| Check | Why | What would settle it |
|---|---|---|
```

## Workspace

Create the workspace with `workspace.py init` at a path the user names. Otherwise put it outside any repository the user is working in, or add it to that repository's `.gitignore` (init warns; it does not edit the file). Never write inside a skill folder.

```text
WORKSPACE/
  project.md
  00-coordinate/   doctor.md, route.md
  01-brief/        brief.md, ingredients.md, assets.md, footage.md, words.json, interpretation-check.md
  02-arc/          directions.md, selected.md, territories.json
  03-storyboard/   roughs/, contact-sheet.png, comparison.md
  04-lookdev/      frames/, review.md
  05-experiment/   motion/, temporal-sheet.png, experiment.md, lock.md, lock.json and the locked file
  06-specialists/  handoff.json, <skill>/ for each selected specialist
  07-rendering/    source/, frames/, manifest.json
  08-delivery/     output/, delivery-spec.json, delivery-note.md; accessible/ when accessibility is requested
  09-review/       review.md, sheets/
  logs/            background job logs
```

Use fewer auxiliary files when the work is small. Do not skip the interpretation check, the three directions, the visible roughs, the still and motion gates, the lock, the decoded delivery check or the final review.

## Choosing specialists

Specialists are drafted in `brief`, re-checked after `arc` and locked with the plan at the end of `storyboard`. `lookdev` and `experiment` may already call on them for a still or motion proof; phase 6 runs each one in full.

**Select.** The table is a map, not the decision. For every skill whose row could plausibly apply, open its SKILL.md, read its routing table and script list, and write down what it would materially add to the selected direction. Select every skill that would raise the quality of the result. Record each skill as selected or skipped, with a reason drawn from what it owns, never from its name. The "route elsewhere" column says which skill owns the core of an overlapping problem. When the neighbour also contributes, select both and split the work by owned values. Four skills that anchor phases (`structuring-and-editing`, `timing-and-easing`, `compositing-and-encoding`, `making-motion-accessible`) and the three direction skills also appear here, for when their craft carries production.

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

**Default ledger.** Copy this into `project.md` and adjust it to the selection. Each value keeps exactly one owner. When the named owner is not selected, the first selected skill that produces the value owns it.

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

**Order.** Run the locked file from `experiment` first; every specialist depends on it. Then space (3D scene contract, camera), then performers (characters, frame-by-frame, procedural, data, type, marks, badges, graphics, generative), then surface (colour, look lock). Run physics after whatever it collides with or is driven by. Use proxies to unblock parallel work and mark the assumption each proxy embodies. When an upstream value changes, reissue the downstream work before judging it.

**Calibration examples.** These show how the table resolves; they are not templates.

| Prompt | Specialists | Time authority | Why each was selected |
|---|---|---|---|
| "Four-second logo sting for our podcast intro, on the theme music" | `animating-logos`, `syncing-to-sound`, `grading-colour-and-light`, `timing-and-easing` | `syncing-to-sound` | the mark's geometry and signature timing; the music clock and hit points; the tagged video encode; the motion language the sting hits with |
| "Sixty-second social explainer of our quarterly metrics with voice-over" | `animating-data`, `designing-motion-graphics`, `animating-text`, `syncing-to-sound`, `structuring-and-editing`, `grading-colour-and-light` | `syncing-to-sound` (the voice-over) | value truth in the charts; the graphic system around them; type the viewer must read; speech timing; beats, reading time and cutdowns; the tagged MP4 |
| "Upload control: idle, dragging, uploading, done and error states" | `making-motion-interactive`, `animating-icons-and-badges`, `timing-and-easing` | `making-motion-interactive` | the state graph, interruption and progress truth; the 24 px state glyph's status meaning and pixel craft; the curve family the states share |
| "Scroll-linked hero: a paper boat crossing a stormy sea of product cards" | `animating-procedurally`, `directing-cameras`, `making-motion-interactive`, `developing-looks` | `making-motion-interactive` | the sea as an art-directed noise field rather than a fluid solve; scroll parallax; scroll ranges and runtime budget; a look that holds while moving |

## Routed workflow

| Phase | Job | Produces |
|---|---|---|
| `coordinate` | Check the host, library, surface and workspace | doctor report, surface constraints and feasible media, workspace, project card |
| `brief` | Gather language, structure, assets, activity and story material | filled card, ingredients, asset inventory, words, interpretation check, draft specialists |
| `arc` | Create three genuinely different visual narratives, each with its medium | directions, selected narrative and thesis |
| `storyboard` | Produce visible roughs, compare routes and lock the plan | roughs, contact sheet, comparison, locked medium, specialists and ledger |
| `lookdev` | Prove still design at delivery sizes and themes | approved style frames, quality review |
| `experiment` | Test timing, physicality and loop behaviour, then lock timing | moving prototype, temporal sheet, timing evidence, approved lock |
| `specialists` | Run the project's specialists in dependency order | specialist outputs, ledger, handoff matrix |
| `rendering` | Render natively and converge at the declared boundary | renderer source, validated frames or native build |
| `delivery` | Encode deliberately and decode-check what was written | final files, delivery note, requested accessible forms |
| `review` | Critique the integrated piece and close the gates | review, re-entry decisions, completeness gate |

In every route table, **When** is `always` or the trigger that makes the route a live decision. **Raise** is the decision to put to the skill, with the reference its own table will open for it. **Run** lists the scripts that decision is expected to drive, on real project inputs; the skill's routing may add others.

### 0. `coordinate` — host, library, surface and workspace

Run this before starting, and again when resuming in a new session or on another machine. In the first turn, run steps 1 and 2, then send the start stop; write the surface (step 3) from the answers, and run `workspace.py check` `--through coordinate` before `brief`.

1. **Library and workspace.** Resolve `<LIB>` and `<CM>` as described under Invocation, then create the workspace and `project.md` from the card template:

   ```bash
   python3 "<CM>/scripts/workspace.py" init "<WORKSPACE>" --project "<name>" --lib "<LIB>"
   ```

2. **Doctor.** Check the library (all 23 skills), Python, modules, binaries, a browser, ffmpeg's encoders and filters, and this skill's scripts; the report names the routes each missing item turns into `NOT RUN`.

   ```bash
   python3 "<CM>/scripts/workspace.py" doctor --lib "<LIB>" --self-tests --output "<WORKSPACE>/00-coordinate/doctor.md"
   ```

   numpy and Pillow back nearly every frame, sheet and image check; scipy the developing-visuals and compositing-and-encoding image tools; fontTools real font inspection (`font_probe.py`, `symbol_axes.py`); ffmpeg and ffprobe video input, encodes, loudness and delivery checks. The two library scripts that drive a browser read different override variables (`BROWSER_EXE` for `browser_frame_capture.py`, `BROWSER` for `rendered_state_check.py`). Install anything only with the user's go-ahead.

3. **Surface.** Write `00-coordinate/route.md`: the surface (where it plays, at which sizes, aspects and themes); the constraints the surface forces (a GitHub README cannot run JavaScript or autoplay video; email means GIF; a broadcast spec fixes the codec); the feasible media given the surface and the doctor; the behaviour (linear, looping, stateful or live); the required formats; the candidate time authority (an edit, an audio track or a runtime clock); and the write boundary (which of the user's files may change). Do not choose the medium here. Where the surface fully determines it, record that as a constraint.

   | Surface | Feasible media | Raster convergence |
   |---|---|---|
   | Web or app interface | CSS, WAAPI, JS, SVG or Canvas/WebGL in the product's own stack | browser capture, for review only |
   | README, docs, chat | SVG with SMIL, or GIF, APNG or WebP | frames |
   | Vector animation in native apps | Lottie; SMIL only inside web views | rendered for review |
   | Social, broadcast or presentation video | frames to MP4, WebM or a mezzanine codec | frames |
   | 3D or real-time engine | DCC or engine render, or an engine build | frames or the build |
   | Venue, projection, LED | per-output renders with calibration | frames per output |

   | When | Skill | Raise | Run |
   |---|---|---|---|
   | surface, runtime or authorised assets are not settled by the prompt | `directing-motion` | renderer and runtime feasibility, target surfaces, delivery adaptation → `production-feasibility-and-context` | — |

### 1. `brief` — language, structure, assets, activity, story material

Fill the card from the user's prompt and mark each field stated, inferred or missing. Inventory everything supplied: words (script, copy, product docs, a repository's README), structure (duration, states, screens, beats), assets (marks, fonts, footage, audio, data, earlier motion), activity (what actually happens: data changes, user actions, events) and story material. Keep what was observed, what is interpretation and what is invented in separate columns of `ingredients.md`.

| When | Skill | Raise | Run |
|---|---|---|---|
| always | `directing-motion` | audience outcome, causal proposition, story destination → `brief-and-causal-concepting`; subject language and observed-versus-invented grounding → `subject-research-and-language` | `subject_language.py extract` on the supplied text; `reference_ledger.py` when supplied assets carry use limits |
| a mark, symbol or brand identity is involved | `animating-logos` | authoritative assets, rights, type licences → `brand-intake-and-subject-language` | `repository_signal_extract.py` on a repository or document folder; `svg_mark_inspect.py` on supplied marks |
| real data drives any part of the piece | `animating-data` | keys, joins and how each entity changes → `data-identity-and-correspondence` | `data_join.py`; `data_summaries.py` for any summary the piece will show |
| a voice-over or other speech is supplied | `syncing-to-sound` | speech, phrase and caption timing → `speech-voice-and-type-timing` | `audio_motion_lab.py` on the WAV (convert MP3 or AAC to PCM WAV first, and record the conversion) |
| music or a sound cue is supplied | `syncing-to-sound` | descriptors, onsets and follower behaviour → `waveform-envelope-and-dynamic-cue-analysis` | `audio_motion_lab.py` on the WAV |
| supplied fonts or copy will be set in motion | `animating-text` | actual face selection, metrics, numerics → `message-hierarchy-and-motion-ready-type` | `font_probe.py` on each supplied font |
| still frames, plates or rendered sequences are supplied | `compositing-and-encoding` | what each file really is → `render-diagnostics-rollback-and-qc` | `sequence_qc.py inspect` on image files, `sequence_qc.py frames` on sequences |
| any media is supplied (footage, renders, sequences, GIFs, SVG, audio) | `coordinate-motion` | what each file really is, and the duplicates, mixed or variable rates, gaps and missing tags across them (Working practice) | `footage_probe.py` on all of them in one run, with `--md` `--output 01-brief/footage.md`; a supplied edit's exact rate and timecode are often the time authority |
| a supplied edit or reel will be cut into, matched, reconformed or replaced | `coordinate-motion` | its cut list, shot lengths, holds and dissolves, and both sides of every cut | `cut_detect.py`, then `review_sheet.py` with `--cuts` |
| supplied sound, or a supplied edit with sound | `coordinate-motion` | level, true peak, silence, channel faults and length against the picture | `loudness.py` |
| physical captures are supplied (stop motion, pixilation, drawing under camera) | `animating-frame-by-frame` | numbering, camera settings, exposure, focus, misfires and repeats → `stop-motion-capture-and-registration` | `capture_check.py audit` |
| supplied footage needs a visual survey | `developing-visuals` | contact sheets of existing assets → `contact-sheets-and-asset-selection` | `contact_sheet.py sheet --video`, `contact_sheet.py select` |
| many references or existing visual assets are supplied | `developing-visuals` | contact sheets of existing assets → `contact-sheets-and-asset-selection`; analysing references → `reference-analysis-and-defixation` | `contact_sheet.py sheet` |
| the piece must tell a story or explain something | `structuring-and-editing` | story question, causal scenes, stories from data → `premise-causality-and-story-question` | — |

Then send the user `interpretation-check.md` (first user stop). Correct material misreadings before `arc`. Draft the specialist selection into `project.md`, marked provisional.

### 2. `arc` — three genuinely different visual narratives

Write three directions in `directions.md`. Each has a premise; what acts and what changes (an established state, the pressure on it, the pivot and the visible consequence); a world grammar (invariants, ranges, exclusions and one motivated exception); a temporal structure (an ending, a loop return or a state graph); a first, next and last read; its hardest condition; the cheapest proof that could reject it; and its medium and likely specialists, chosen from the feasible media in `route.md`.

| When | Skill | Raise | Run |
|---|---|---|---|
| always | `directing-motion` | territories by mechanism, world grammar, motivated exception → `reference-world-and-territories`; causal thesis and falsifier → `brief-and-causal-concepting` | `territory_lab.py` on the three directions, declared on governing-relationship axes only |
| the piece is a finite sequence (it ends or loops) | `structuring-and-editing` | beats as change, pivots, residue → `beats-pivots-and-consequences`; endings and loops → `endings-loops-and-repeated-viewing` | `beat_sheet.py` |
| who knows what, and when, carries the piece (reveal, irony, explanation) | `structuring-and-editing` | concealment and reveals → `information-knowledge-and-reveals` | — |
| the motion responds to state or input | `making-motion-interactive` | states, events, ownership, mid-transition events → `state-model-and-feedback` | `state_machine_lint.py` |
| the three read as siblings, or the first answer came too easily | `experimenting-with-motion` | defixation and idea mutation → `defixation-and-idea-mutation` | `mutation_series.py mutate` |

Ask the user to select, combine or mutate (second stop). Write the decision to `selected.md`, and copy the thesis, falsifier, invariants, ranges, exclusions and exceptions into `project.md`. Re-check the specialist selection against the selected direction.

### 3. `storyboard` — visible roughs, route comparison and the plan lock

Make at least three visible treatments of the selected direction (thumbnails, boards, an animatic from real frames, or a rough motion sketch of the project's own subject). They should differ in mechanism (staging, point of view, literalness, construction), not finish. Build the contact sheet and show the user (third stop). In `comparison.md`, record their reaction, the chosen treatment and the strange part worth saving from the rejected ones.

| When | Skill | Raise | Run |
|---|---|---|---|
| always | `experimenting-with-motion` | several visibly different roughs, the cheapest test → `divergent-visible-roughs`; animatics from real frames, the time base → `motion-sketches-and-animatics` | `animatic_strip.py build` on the real boards or frames; once the roughs move, `variant_sheet.py compare` (flags cosmetic variants) and `variant_sheet.py sheet`; `experimental_motion_builder.py` only for `glitch` on real frames, or when the direction itself is an abstract oscillator, interference or poke study |
| always, before anything is drawn | `developing-visuals` | the visual thesis, translated from the causal thesis → `visual-thesis-and-world-rules`; structural against cosmetic options, wedges → `exploration-matrices-and-style-wedges` | `exploration_matrix.py plan`, `exploration_matrix.py sheet`, `variant_board_manifest.py` |
| always, at the plan lock | `directing-motion` | the medium's feasibility on the surface → `production-feasibility-and-context`; a close call between treatments → `critique-selection-and-convergence` | `direction_matrix.py analyse` only when a real trade-off remains after the hard gates |
| the piece has shots, beats or cuts | `structuring-and-editing` | animatics, rhythm of arrivals and rests → `animatic-editorial-rhythm-and-transitions` | `editorial_motion_builder.py storyboard`, `animatic_timing.py`, `staging_pattern_check.py` |
| camera or space carries the idea | `directing-cameras` | geography, camera zones, early shot tests → `spatial-model-and-staging` | `camera_path.py` |
| the space is 3D (layout, previs, blocking) | `animating-in-3d` | blocking, scale, occlusion → `spatial-blocking-and-staging`; the scene coordinate contract → `transforms-pivots-hierarchies-and-coordinates` | `camera_projection_math.py`; `coordinate_basis_convert.py` when a second package is involved |
| a character, machine or physical gag performs | `experimenting-with-motion` | preparation, exaggeration, supporting action → `characters-machines-and-physical-gags` | — |

**Lock the plan.** Write into `project.md`: the medium and renderer (from the chosen treatment, within the feasible media); the specialist selection with reasons; the ledger; and which of `lookdev` and `experiment` runs first. Write `08-delivery/delivery-spec.json` from the route's formats, starting from `<CM>/assets/delivery-spec.example.json`; every delivered file is checked against it. Stills go first by default for graphic, typographic, logo and illustrative linear work. Motion goes first by default for interactive, procedural, physics, performance, generative and 3D look-in-motion work. Override either default by naming the riskier unknown. Later phases may change the plan only with a recorded reason; `experiment` may reopen the medium when a physics or generative test shows it cannot hold.

### 4. `lookdev` — still design at delivery sizes and themes

Make polished style frames of the chosen treatment: establishment, pivot, and payoff or readable hold. Add a stress frame when density, deformation, material or contrast has a known failure condition the three states do not test. Prove each frame at the actual delivery sizes and aspects, and in light and dark where the host has both. When `experiment` ran first, build the frames from what it proved and re-prove them at delivery size.

| When | Skill | Raise | Run |
|---|---|---|---|
| always | `developing-visuals` | visual thesis and world rules, translated from the causal thesis → `visual-thesis-and-world-rules`; the frame set as temporal hypotheses → `style-frames-as-temporal-hypotheses`; value groups and read order → `value-structure-and-read-order` | `value_structure.py groups`, `value_structure.py ladder`, `styleframe_stress.py raster`, `layer_block.py mergers`, `contact_sheet.py sheet` |
| palette roles, light and dark themes, or colour carrying meaning | `grading-colour-and-light` | palettes and roles → `gamut-palettes-and-roles`; themes and the switch → `adaptive-dark-light-transitions` | `palette_builder.py` |
| a sequence of beats changes colour or light | `grading-colour-and-light` | value, palette and light across beats → `colour-script-and-sequence` | `colour_script.py plan` |
| always | `developing-looks` | the look thesis, anti-targets and falsifier, and controlled wedges → `look-thesis-and-wedge-plan`; material, texture, edges and light where they carry the look → `material-response-and-families`, `texture-scale-wear-and-attachment`, `edges-lines-and-stylised-cues`, `light-colour-and-atmosphere` | `look_wedge.py plan`, `look_wedge.py apply`, `look_wedge.py sheet`, `material_cue_lab.py bands`; record wedges and candidates only, because developing-looks does not approve a look from a still |
| a graphic layout system, or several aspect ratios | `designing-motion-graphics` | grid, scale roles, aspect recomposition → `graphic-grammar-and-composition`; bridge and representative frames → `style-frame-to-motion` | `layout_audit.py`, `frame_safe_area.py` |
| type leads the frame | `animating-text` | reading roles, type scale, optical alignment → `message-hierarchy-and-motion-ready-type` | `type_scale.py`, `type_box_audit.py` |
| a mark must work at small sizes | `animating-logos` | size-specific drawings, counters and gaps → `symbol-construction-and-optical-craft` | `mark_size_ladder.py` |
| accessibility is requested and covers contrast or colour vision | `making-motion-accessible` | contrast and colour vision → `colour-contrast-and-vision-simulation`; recognition at size → `recognition-under-reduced-vision` | `contrast_check.py`, `cvd_simulate.py`, `recognition_stress_sheet.py` |

`review.md` states what each frame proves, the checks that ran with their status, and what failed and changed. Show the frames and record approval or notes (fourth stop). No specialist starts on frames that fail at delivery size.

### 5. `experiment` — timing, physicality, loop behaviour and the lock

Answer the cheapest important temporal question before production: one question, declared invariants, real frames, judged at target playback speed and size. When this phase runs before `lookdev`, use a declared greybox or neutral look and never present it as the look. Make at least one moving prototype in `motion/`, build `temporal-sheet.png`, and record the question, invariants, observation and resulting design change in `experiment.md`.

| When | Skill | Raise | Run |
|---|---|---|---|
| always | `timing-and-easing` | the motion's job and continuity carrier → `purpose-and-state-change`; duration, easing, keyed track or spring → `timing-easing-and-spacing`; anticipation, force, path, deformation and follow-through → `animation-principles-and-physicality`; period, seam and repetition, when it loops → `loops-idle-and-repetition` | `motion_builder.py`, `bezier_profile.py` or `spring_response.py`, `choreography_timeline.py`, `deformation_sequence.py`, `kinematics_lab.py`, `loop_seam_audit.py` |
| always | `experimenting-with-motion` | the question, the factor under test, seeds → `experiment-design-and-factorial-comparison` | `experiment_design.py design`, `variant_sheet.py measure`, `variant_sheet.py sheet` for the temporal sheet |
| physical behaviour is the open question | `simulating-physics` | simulated, authored, captured or hybrid, and coarse proofs → `simulation-art-direction-and-integration`; units and scale → `physical-model-scale-and-units`; liquids, smoke or fire → `fluids-pyro-and-volumes` | `rigid_body_scale_check.py` for rigid and free-fall motion, `cfl_advection_budget.py` for grids, `timestep_stability_sweep.py` |
| a performer's weight or mechanics is the risk | `animating-characters` | balance, contact, weight transfer → `body-mechanics-and-weight`; spacing and holds → `timing-rhythm-and-appeal` | `body_mechanics_lab.py`, `spacing_chart.py` |
| authored drawn, cut-out or captured frames | `animating-frame-by-frame` | keys, breakdowns, spacing → `keys-breakdowns-and-inbetweens`; cadence and holds → `exposure-timing-and-holds` | `exposure_sheet.py check`, `exposure_sheet.py render`, `onion_sheet.py spacing` |
| a rule-driven system is the risk | `animating-procedurally` | which control matters, ranges, interactions → `parameter-experiments-and-sensitivity` | `parameter_study.py` |
| the medium is generated | `generating-with-ai` | whether a generator should own the operation → `capability-preflight-and-model-routing`; anchors → `keyframe-structure-and-conditioning`; drift → `long-horizon-drift-and-control` | `prompt_contract_lint.py`, `keyframe_anchor_planner.py`, `long_horizon_drift_metrics.py` |
| plates must be keyed, tracked or cleaned | `compositing-and-encoding` | the hardest matte → `matte-edge-and-premultiplication`; tracking → `tracking-matchmove-and-integration` | `matte_extract.py chatter`, `registration_flow.py track` |
| always | `developing-looks` | the integrated short test and motion proof → `style-frame-and-motion-proof`; delivery-chain proof → `look-lock-display-proof-and-handoff` | `lookdev_lab.py shimmer`, `output_proof.py proof` on a test encode |
| timing locks to sound | `syncing-to-sound` | the common clock and offsets → `audiovisual-synchrony-and-offset`; beat hierarchy and cue density → `rhythm-beat-and-cue-mapping` | `beat_grid.py` for constant tempo, `audio_motion_lab.py` onsets when tempo drifts, `cue_map.py` |
| input or state can arrive mid-flight | `making-motion-interactive` | interruption policy, retarget continuity → `interruption-reversal-and-retargeting` | `interruption_sim.py` |
| the camera moves | `directing-cameras` | path shape and progress, easing, orientation and roll → `camera-path-and-motion` | `camera_path.py` |
| accessibility is requested and covers camera comfort or motion exposure | `directing-cameras` | angular speed, optic flow, reduced alternatives → `spatial-comfort-and-accessibility` | `spatial_comfort_check.py` |

**Lock.** End the phase by locking what every specialist will depend on, in `lock.md` plus the locked file. For a linear piece, also write the locked cuts, hits and holds as `lock.json` (rate, tolerance in frames, events; the format is in `cut_detect.py --help`), so the render can be measured against the lock rather than eyeballed. Show it and record approval (fifth stop). The locked file is the first task in `handoff.json`. With a scratch voice-over the lock is provisional; when the final voice-over lands, reconform with `cut_diff.py` rather than re-timing by hand.

| When | Skill | Raise | Run |
|---|---|---|---|
| a linear piece | `structuring-and-editing` | the animatic, lengths and phrasing → `animatic-editorial-rhythm-and-transitions` | `editorial_motion_builder.py animatic`, `animatic_timing.py`, `beat_constraint_solver.py` |
| a linear piece timed to sound | `syncing-to-sound` | the common clock and offsets → `audiovisual-synchrony-and-offset` | `cue_map.py`, `av_sync_audit.py` |
| a loop | `timing-and-easing` | period, phase and seam → `loops-idle-and-repetition` | `loop_seam_audit.py` |
| interactive or stateful work | `making-motion-interactive` | the state graph → `state-model-and-feedback`; motion tokens → `tokens-roles-and-host-appearance` | `state_machine_lint.py`, `token_resolver.py` |
| always | `timing-and-easing` | the motion language the piece shares → `motion-personality-and-coherence` | — |

### 6. `specialists` — the project's specialists in dependency order

Run each selected specialist from the plan, in the order under Choosing specialists.

**Track.** Write `06-specialists/handoff.json` with one task per contribution, the lock first:

```json
{"base_dir": "/absolute/path/to/WORKSPACE", "tasks": [
  {"id": "lock", "owner": "syncing-to-sound", "depends_on": [],
   "deliverables": [{"path": "05-experiment/cue-map.json"}]},
  {"id": "mark-sting", "owner": "animating-logos", "depends_on": ["lock"],
   "deliverables": [{"path": "06-specialists/animating-logos/sting.svg"}]}
]}
```

Check it with `directing-motion`'s `handoff_matrix.py`. Set `base_dir` to the workspace's absolute path, because the script resolves a relative one against the current directory. When the plan is written, the check is for owners, unknown dependencies and cycles: `missing-deliverable` is expected then, and any other FAIL must be fixed. When a specialist's output is accepted, record its hashes with `workspace.py hash` `--task <id>` (it refuses to replace a different accepted hash without `--reaccept`); only recorded hashes let the matrix catch a changed file. Before `rendering` and in `review` the matrix must PASS.

The core three stay in the loop while specialists work:

| When | Skill | Raise | Run |
|---|---|---|---|
| always | `directing-motion` | specialist interfaces, dependency invalidation, integrated review → `specialist-orchestration-and-handoff` | `handoff_matrix.py`, `hierarchy_coherence.py` when departments compete for attention in one beat |
| always | `developing-visuals` | redlining specialists' output against the approved frames → `revision-and-redlining` | `design_drift_overlay.py measure`, `design_drift_overlay.py overlay` |
| always | `developing-looks` | the look across shots and departments → `look-lock-display-proof-and-handoff` | `look_lock.py params`, `look_lock.py signature` |

**Run each specialist.** Load it and hand over. Let its routing open the references, run its scripts on the real inputs and build from their output. Check its hard gates and completion standard. Write into `06-specialists/<skill>/`, then update the ledger and the deliverables in `handoff.json`. Before the next department finishes, review the integrated result against the thesis at representative fidelity; for cross-domain collisions, `directing-motion` → `specialist-orchestration-and-handoff`.

### 7. `rendering` — native renderers, one convergence boundary

Each owner renders with its own backend; do not invent a universal scene model. Converge at the boundary declared in the plan:

- **Raster or video output.** Write the frames as one numbered sequence with `frame_export.py sequence`, whose timing manifest declares the alpha and colour interpretation. Check the folder with `sequence_qc.py frames` and hash it with `sequence_qc.py manifest`, so a later rollback or partial re-render is exact. The frame readers tested (`frame_export.py`, `contact_sheet.py`) do not decode EXR, so convert EXR renders to PNG or 16-bit TIFF first and record the tool, transfer function and bit depth.
- **Native vector or runtime output** (SVG with SMIL, Lottie, CSS or JS, an engine build). The owning specialist's build is the deliverable. Capture frames from it for review.

| When | Skill | Raise | Run |
|---|---|---|---|
| raster or video output, or layers from more than one source | `compositing-and-encoding` | layer order and mattes → `layer-order-masks-and-mattes`; alpha and edges → `matte-edge-and-premultiplication`; export fidelity → `svg-raster-format-and-export-fidelity`; diagnostics and rollback → `render-diagnostics-rollback-and-qc` | `alpha_composite.py check`, `composite_effects_builder.py`, `frame_export.py sequence`, `sequence_qc.py frames`, `sequence_qc.py manifest` |
| always | `developing-looks` | supersampling, thin features, sample budgets → `renderer-sampling-and-supersampling`; the lock across shots → `look-lock-display-proof-and-handoff` | `supersample_proof.py plan`, `supersample_proof.py phase`, `look_lock.py signature` |
| a 3D render | `animating-in-3d` | shutter, temporal samples, convergence → `temporal-sampling-motion-blur-and-render-convergence` | `render_sampling_budget.py` |
| more than one colour space, or a view transform | `grading-colour-and-light` | the transform chain → `colour-management-proof-and-delivery`; view transforms → `hdr-wide-gamut-and-display-transforms` | `colour_pipeline_audit.py graph` |
| an external model or renderer runs | `generating-with-ai` | adapters into the pipeline → `production-adapters-and-debugging` | `renderer_adapter.py`, `generation_run_manifest.py` |
| native SVG with SMIL, or Lottie | `designing-motion-graphics` | declarative delivery and resources → `declarative-svg-and-lottie-delivery` | `svg_resource_pack.py check`, `lottie_assemble.py check`, `lottie_assemble.py render` |
| a browser or runtime deliverable | `making-motion-interactive` | frame intervals, controlled capture → `runtime-diagnosis-and-capture` | `browser_frame_capture.py`, `frame_scheduler_sim.py` |
| a linear piece with a `lock.json` | `coordinate-motion` | whether every locked cut, hit and hold lands where the lock put it, in frames | `cut_detect.py` with `--lock 05-experiment/lock.json` on the rendered frames or file, then `review_sheet.py` with `--lock` to see each event |

Keep renderer source in `07-rendering/source/`, editable and runnable.

### 8. `delivery` — encode and decode-check

Encode deliberately from the validated frames with the encoder the file's row names. Several skills also write MP4 from their own tools (`editorial_motion_builder.py`, `layer_block.py`, `chart_transition_render.py`, `delivery_variants.py encode`); use those for that skill's own outputs and review files. Decode what was written and compare it with the master, because what ships is the decoded file, not the intended frames. Then write the note.

| When | Skill | Raise | Run |
|---|---|---|---|
| GIF, APNG or WebP output | `compositing-and-encoding` | codec and host effects → `svg-raster-format-and-export-fidelity` | `frame_export.py apng`, `frame_export.py webp`, `frame_export.py gif`, `quality_metrics.py ssim` against the master, `sequence_qc.py inspect` on each delivered image file |
| any video output, before the encode | `compositing-and-encoding` | what the codec does to representative frames → `svg-raster-format-and-export-fidelity` | `frame_export.py delivery-test` |
| any video output (MP4, WebM, ProRes) | `grading-colour-and-light` | matrix, range, transfer tags and read-back → `colour-management-proof-and-delivery`; PQ or HLG → `hdr-wide-gamut-and-display-transforms` | `colour_delivery.py encode` (writes, reads back and compares); `hdr_delivery.py encode` and `hdr_delivery.py stats` for HDR |
| always | `coordinate-motion` | every delivered file against `08-delivery/delivery-spec.json`: container, codec, size, exact rate, frame count, alpha in use, colour tags, loop count, faststart, size limits, sound | `delivery_spec.py`, with `--md` for the delivery note; `footage_probe.py` on the outputs |
| sound ships with it | `coordinate-motion` | integrated loudness and true peak against the spec's target, silence, channel faults, length against the picture | `loudness.py` |
| it goes into someone else's edit or page with transparency | `coordinate-motion` | straight alpha, matrix and tags, proven by decoding the written file | `overlay_export.py` |
| drawn or exposure-sheeted frames | `animating-frame-by-frame` | delivered timing against the sheet → `frame-sequence-palette-and-delivery` | `sequence_encode.py encode`, `exposure_sheet.py read` |
| logo aspect or duration variants | `animating-logos` | manifests, variants, static partners → `delivery-variants-and-handoff` | `delivery_variants.py` |
| a compact file family for READMEs, docs or apps | `animating-icons-and-badges` | packaging and the embed snippet → `embedding-packaging-and-delivery` | `validate_badge_bundle.py` (set `require_static_pair` to false unless a static partner was asked for) |
| an interactive or runtime deliverable | `making-motion-interactive` | budgets, degradation and target validation → `runtime-performance-fallback-and-qa` | `latency_budget.py`, `frame_scheduler_sim.py` |
| it goes to an editor | `structuring-and-editing` | timecode and interchange → `timecode-editorial-interchange-and-conform` | `edit_interchange.py`, `timecode_conform_lint.py` |
| it must follow a changed cut | `structuring-and-editing` | comparing versions and moving work → `reconform-cut-diff-and-turnover` | `cut_diff.py diff`, `cut_diff.py migrate` |
| sound, speech or haptics ship with it | `syncing-to-sound` | channel loss, loop and playback checks → `multisensory-review-and-delivery` | `av_sync_audit.py` |
| data values appear on screen | `animating-data` | reading delivered pixels back → `verification-accessibility-and-handoff` | `frame_value_readback.py` on the decoded delivery |
| always | `developing-looks` | the look proofed through the delivered chain and target displays → `look-lock-display-proof-and-handoff` | `output_proof.py proof` on the delivered files, `output_proof.py coverage`; `look_lock.py regress` when anything changed after approval |
| accessibility is requested | `making-motion-accessible` | only the requested forms: flash rules → `photosensitive-flicker-and-flash-safety`; reduced motion → `reduced-motion-equivalence`; pause, stop and hide → `user-control-pause-and-repetition`; motion exposure → `vestibular-spatial-comfort`; alt text, captions and description → `essential-information-captions-and-actions`; proving the delivered file → `implementation-handoff-and-proof` | as requested: `flash_luminance_audit.py` on the decoded delivery, `motion_exposure_audit.py`, `inclusive_motion_builder.py reduce`, `inclusive_motion_builder.py compare`, `inclusive_motion_builder.py snippet`, `caption_text_timing.py`, `reduced_motion_audit.py`, `rendered_state_check.py page` |

When a reduced or static form is requested, it is a composed state that carries the complete idea, never an arbitrary frame; requested alt text is reviewed once and reused unchanged. `delivery-note.md` lists the files, sizes, durations, frame rate, play policy, colour and alpha interpretation, the location of the editable source, any requested accessible forms, any agent-chosen decisions with their alternatives, and everything `NOT RUN`.

### 9. `review` — integrated critique and the closing gates

Watch the integrated piece at intended playback speed, size and surface. Inspect the states most likely to fail: the densest composition, the smallest size, first and repeated viewing, the loop seam, the first and last frames, interruption, crops and aspect variants, silent playback, and any requested reduced variant. Separate mechanical defects from narrative and art-direction defects.

| When | Skill | Raise | Run |
|---|---|---|---|
| always | `directing-motion` | causal critique, hard-gated selection → `critique-selection-and-convergence` | `critique_triage.py` on the observed findings; `handoff_matrix.py` with every deliverable and its hash |
| always | `developing-visuals` | revisions as the smallest edit that owns the problem → `revision-and-redlining` | `design_drift_overlay.py measure` against the previous version |
| always | `developing-looks` | signature drift against the reference frames → `look-lock-display-proof-and-handoff` | `look_lock.py signature` |
| always | `coordinate-motion` | the delivered files at the size they are seen, and the five review channels (Working practice) | `review_sheet.py` with `--view-width` and `--count` on each delivered file, into `09-review/sheets/`; `workspace.py hash` with `--verify` |
| always | every skill loaded in this project | its constraints reminder and completion standard | its own checks, re-run on the delivered candidate |
| visible alternatives with real trade-offs remain | `experimenting-with-motion` | requirements, Pareto, weights and sensitivity → `critique-learning-and-convergence` | `candidate_pareto.py`; it filters, it does not choose the art |
| a claim about what viewers notice, understand or feel | `directing-motion` | the construct and the evidence collected → `audience-perception-and-research` | report untested viewers as `NOT RUN` |
| accessibility was requested | `making-motion-accessible` | conditions, scenarios, evidence kinds → `representative-conditions-and-inclusive-review` | report people and devices not tested as `NOT RUN` |

**Re-enter at the earliest responsible layer.** Give each observed finding one of `critique_triage.py`'s layers. It ranks findings with earlier layers weighted higher, but it does not invent them. Repair at the earliest layer and re-run every downstream phase the repair invalidates.

| Layer | Re-enter at |
|---|---|
| strategy | `brief` or `arc` |
| narrative | `arc` or `storyboard` |
| composition | `lookdev` |
| timing | `experiment` and its lock, or the specialist that owns the timing |
| motion | the specialist that owns the motion |
| render | `rendering` |
| polish | the owning specialist, or `lookdev` |

For high-stakes work, run the final critique as a fresh reviewer that sees only the card, the thesis and the delivered files, not the production history. Show the delivery and record acceptance (last stop).

**Completeness gate.** This proves the routed artefacts exist and are filled in, every stop has a recorded answer, the core three were recorded as loaded, accepted deliverables still match their hashes, a raster route has its manifest and requested accessible forms exist. It does not replace visual judgement, factual review or the user's approval.

```bash
python3 "<CM>/scripts/workspace.py" check "<WORKSPACE>"
```

Run the same command with `--through <phase>` at every phase boundary (How every turn runs). A phase marked `done (existing)` in the Phases table is waived and reported with its evidence.

## Quality bar

Avoid generic template motion, one animation applied to unlike objects, arbitrary bounce and overshoot, motion added only because a property can animate, excessive 3D, glow and gradients doing the work of design, impressive simulation without art direction, fake interaction, desktop-only components presented as production-ready, and shallow use of the skills.

Prefer a strong, specific concept, purposeful movement, excellent timing, meaningful continuity, deliberate restraint, specialist craft and surprising but intelligible ideas. The result should feel as though several excellent specialists made one piece together.

## Output contract

A complete run produces:

1. a filled project card with route, thesis, route decisions, specialists and ledger;
2. curated ingredients and a user-corrected interpretation;
3. three genuinely different directions and the selected or mutated one;
4. at least three visible roughs, a contact sheet, the comparison and the plan lock;
5. approved style frames proven at delivery sizes and themes, with a quality review;
6. at least one moving experiment, a temporal sheet, the design change it caused and an approved lock;
7. each selected specialist's outputs and a passing handoff matrix with recorded hashes;
8. editable renderer source and validated frames or a native build;
9. decoded, compared final files and a delivery note, plus any accessible forms the user requested;
10. a final review, with every finding resolved, accepted with a reason, or listed as `NOT RUN`.

## Constraints reminder

Before calling the work done, confirm that:

1. every step ran through its skill, with script values set from that skill's references and assets rather than guessed;
2. one thesis held from brief to delivery, and the interpretation was checked with the user or recorded as agent-chosen;
3. every conditional route and specialist has a recorded decision, and every skill that would raise the quality of the result was selected after reading what it owns;
4. three directions differed in a governing relationship before one was selected;
5. roughs, approved stills at delivery size, a moving experiment and the lock came before production;
6. each shared value had exactly one owner and the handoff matrix passed with hashes;
7. renderers stayed native and converged at the declared boundary;
8. accessibility work ran only where the user asked for it, and the requested forms were checked on the delivered files;
9. every status is `PASS`, `WARN`, `FAIL` or `NOT RUN` for a check that actually ran, on named files;
10. the user's files changed only inside the agreed write boundary;
11. no delegated output was built on before it was looked at in this context;
12. the core three were loaded at their phases and recorded under Skills loaded, and the work clears their floors;
13. every stop was shown and answered, or recorded as agent-chosen, before the next phase began, and `workspace.py check` passed at each phase boundary;
14. every render and every supplied file was probed and looked at before it was built on, and each review says which of the five channels ran.

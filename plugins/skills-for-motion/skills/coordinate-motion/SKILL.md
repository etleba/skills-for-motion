---
name: coordinate-motion
description: "Plan and run a whole motion-design project from prompt to delivered files across the 23 skills-for-motion specialists: brief and interpretation check, three directions, roughs, style frames, a motion experiment and timing lock, the project's specialists in dependency order, rendering, encoding and review. Use when someone wants a finished motion piece or system (animation, explainer, title or logo sting, kinetic type, character, data, 3D, procedural or interactive motion) that more than one motion skill should shape, or asks where to start, and when work in one motion skill reaches a question another owns. Not for a single value, diagnosis, check or conversion one motion skill answers (an easing, a GIF artefact, SVG to Lottie): go straight to that skill."
license: MIT
compatibility: "Bundled scripts need Python 3.10 or later (tested on 3.10 and 3.13) with Pillow, imageio-ffmpeg and numpy (requirements.txt). Some scripts also need ffmpeg on PATH for encode and decode checks, a local Chrome, Edge or Chromium for browser capture and Blender if you hand off 3D work."
---

# Coordinate Motion

Run a motion project the way a studio would: one direction, carried from the prompt to the delivered files by the right specialists in the right order, and finished to a standard worth showing. You hold the thesis, the directions, the stops and the judgement of the work; builders make, and you decide.

This file is the core and stays short on purpose. The work of each phase is in its own file under `references/`, and the craft is in the 23 motion skills. A request for a finished piece is a project, however small: scale the workflow down, never out. A request for one value, a diagnosis, a check or a conversion goes straight to the skill that owns it.

## Rules

1. **Stop at every stop,** because the person's answer decides what the next phase builds. The message holds the status line, the work at delivery size and the decisions needed as one batch of one-line questions; then the turn ends, and nothing that depends on the answer starts. Silence, or praise for an earlier stop, isn't an answer. Only an unattended run or "just make it" lets you choose, and the choice is recorded as agent-chosen.
2. **The skills do the work, and whoever builds loads them.** A builder is the agent whose files become the picture, whether that is you or a subagent. It loads the skills itself, reads the references routed to it in full, runs their scripts on the real inputs and leaves a receipt for each skill. Another agent's notes on a skill never count as the builder's use of it. Making a skill's result from memory, or writing a new script for a job a skill's script does, isn't allowed.
3. **Decide every route.** The core three (`directing-motion`, `developing-visuals`, `developing-looks`) load on every project, whatever the medium, at the phases whose routes name them. Record each conditional route in `project.md` as loaded or skipped, with a one-line reason taken from what the skill owns, never from its name. Choose every skill that would make the result better.
4. **Prove stills and motion before production.** Motion must not hide a weak still, and a still must not stand in for motion.
5. **Give each shared value one owner,** because two owners drift apart: timebase, motion language, camera, colour transforms, type, geometry, frame manifest.
6. **Report only what ran.** `PASS`, `WARN`, `FAIL` and `NOT RUN` describe checks on named files. They never stand in for looking at the work at real size and speed.
7. **Change the person's own files only inside the write boundary** agreed in phase 0 and written in `route.md`. Deliver what was asked, with editable source.
8. **Accessibility is opt-in** and overrides loaded skills: build or check only the forms the person asks for ([working practice](references/working-practice.md)).

When a loaded skill disagrees with this one, the skill wins, except on rule 8; note the drift in `project.md`.

## Start every turn here

```bash
python3 "<CM>/scripts/workspace.py" status "<WORKSPACE>"
```

`<CM>` is this skill's folder: the base directory the host reported when it loaded this skill. Write absolute paths into every command, because shell variables rarely survive between tool calls.

`status` prints two lines. The first opens your message to the person. The second, `Read now:`, is the full path of the file for the phase you are in. Read that file in full before doing the phase's work: when a phase starts, when you resume, and after the conversation has been compacted, because compaction keeps this page and drops the phase file.

With no workspace yet, read [phase 0](references/phase-0-coordinate.md) and open with `Phase 0/9 coordinate · next stop: start`.

## The phases

| Phase | Job | Stop: show this, ask, end the turn |
|---|---|---|
| 0 [coordinate](references/phase-0-coordinate.md) | find the library, make the workspace, settle the surface | `start`: how you read the request, and the opening questions |
| 1 [brief](references/phase-1-brief.md) | gather the words, structure, assets and facts | `brief`: the interpretation check |
| 2 [arc](references/phase-2-arc.md) | write three genuinely different directions | `arc`: the three, to select, combine or mutate |
| 3 [storyboard](references/phase-3-storyboard.md) | make visible roughs; lock the medium, the specialists and who builds | `storyboard`: the contact sheet and the plan lock |
| 4 [lookdev](references/phase-4-lookdev.md) | prove the still design at delivery size | `lookdev`: the style frames |
| 5 [experiment](references/phase-5-experiment.md) | prove the motion, then lock the timing | `experiment`: the prototype and the lock |
| 6 [specialists](references/phase-6-specialists.md) | build, each skill used in full, in dependency order | — |
| 7 [rendering](references/phase-7-rendering.md) | render natively, converge at one declared boundary | — |
| 8 [delivery](references/phase-8-delivery.md) | encode, decode what was written, compare | — |
| 9 [review](references/phase-9-review.md) | first-time viewers, the hardest frames, repairs, closing gate | `review`: the delivered files and the note |

Before starting a phase, check the one you finished. A FAIL means it isn't finished: fix what it names or, when it names a stop, ask.

```bash
python3 "<CM>/scripts/workspace.py" check "<WORKSPACE>" --through <phase just finished>
```

## Showcase is the level

Make every finished piece at showcase level unless the person asks for something plainer; then write `plain` and their reason in the card's Level row. Showcase means the piece passes these tests, each explained in [showcase](references/showcase.md):

1. one cause, which at least three elements answer in their own way;
2. one showpiece moment, with quieter work around it;
3. something already happening on the first frame;
4. something new for the viewer at least every 1.5 seconds, unless it is a named hold with a reason;
5. movement that explains the words or states it belongs to;
6. physical detail that someone in the trade would accept;
7. proof on the hardest frames, not the prettiest;
8. two first-time viewers who are told nothing, and whatever both of them name is fixed at its cause;
9. three review rounds at most, then the person decides.

Showcase isn't loud. A quiet piece passes by being exact: the same tests, with fewer events and longer named holds.

## Who builds

Build the piece yourself when there is one and no two of its sections can be made side by side. Otherwise use builders, one for each piece or cleanly joined section. Name every builder, including yourself, in the Builds table of `project.md`, and read [builders](references/builders.md) before the plan lock. In short:

- `workspace.py brief` writes the exact brief: the skills to load, each reference to read by full path, the scripts to run, the receipts to leave. Send that; a sentence asking an agent to "use the skills fully" doesn't work.
- The builder runs library scripts through `workspace.py run`, which logs each real run, and writes `receipts/<piece>/<skill>.json` as it goes.
- At handback you run `check --piece <piece>`. On FAIL the work goes back to that builder with the list. Never fill in a receipt for someone else.

## Other files, and when to read them

- [Choosing specialists](references/choosing-specialists.md): in `brief` for the draft selection, after `arc`, and at the plan lock. The selection table, default owners, order and worked examples.
- [Working practice](references/working-practice.md): in `coordinate`, then whenever footage, someone else's edit, a handover, accessibility or a missing tool comes up.
- [Core three](references/core-three.md): in `review`, as the minimum the work must clear.
- `assets/project-card.md` is the card `init` copies into `project.md`, the one page a returning person reads. `assets/builder-brief.md` is the text `brief` fills in. `assets/delivery-spec.example.json` starts the delivery spec.
- `scripts/workspace.py`: doctor, init, status, brief, run, check, hash. The other scripts in `scripts/` do jobs no single motion skill owns; run each as `python3 "<CM>/scripts/<name>.py"`, or through `workspace.py run --skill coordinate-motion` when building: `footage_probe.py` on every supplied file and every render, `cut_detect.py` for cuts and holds and against the lock, `review_sheet.py` to look, `loudness.py` for sound, `delivery_spec.py` on every delivered file, `overlay_export.py` for work that goes into someone else's edit. Each takes `--help` and `--self-test`.

## Before you call it done

1. `status` was run this turn, and the phase file it names was read.
2. Every stop was shown and answered, or recorded as agent-chosen, before the next phase began.
3. Every builder left a receipt for every skill it owed, and `check` passes for the whole project.
4. The showcase tests were judged on the delivered file, or the card says `plain` and why.
5. Every render and supplied file was probed and looked at before anything was built on it.
6. Every status describes a check that ran, on a named file.

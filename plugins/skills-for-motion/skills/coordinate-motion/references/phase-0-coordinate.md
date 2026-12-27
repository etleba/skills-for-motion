# Phase 0: coordinate

Settle the host, the library, the surface and the workspace, and ask the opening questions. It ends at the `start` stop.

Run it before starting, and again when resuming in a new session or on another machine. In the first turn do steps 1 to 3 and send the start stop; write the surface (step 4) from the answers, then run `workspace.py check` with `--through coordinate`.

## Find the library

Load one motion skill (in Claude Code, the Skill tool with `skills-for-motion:directing-motion`; in Codex, `$directing-motion`). The host reports its base directory; that directory's parent is the library root, written `<LIB>` in these files. Check that it is the copy you mean to use, because a host can hold two versions and load the older one. With no skill mechanism, use the folder this skill sits in and read `<LIB>/<name>/SKILL.md` directly.

## Steps

1. **Library and workspace.** Create the workspace where the person says. Otherwise put it outside any repository they are working in, or add it to that repository's `.gitignore` (init warns; it doesn't edit the file). Never write inside a skill folder.

   ```bash
   python3 "<CM>/scripts/workspace.py" init "<WORKSPACE>" --project "<name>" --lib "<LIB>"
   ```

2. **Doctor.** Check the library (all 23 skills), Python, modules, binaries, a browser, ffmpeg's encoders and filters, and this skill's scripts; the report names the routes each missing item turns into `NOT RUN`.

   ```bash
   python3 "<CM>/scripts/workspace.py" doctor --lib "<LIB>" --self-tests --output "<WORKSPACE>/00-coordinate/doctor.md"
   ```

   Use one Python for everything: the one that has the modules. `init` writes its path under Route, and `brief` passes it to builders, because the first `python` on the path is often a bare one. numpy and Pillow back nearly every frame, sheet and image check; scipy the developing-visuals and compositing-and-encoding image tools; fontTools real font inspection (`font_probe.py`, `symbol_axes.py`); ffmpeg and ffprobe video input, encodes, loudness and delivery checks. The two library scripts that drive a browser read different override variables (`BROWSER_EXE` for `browser_frame_capture.py`, `BROWSER` for `rendered_state_check.py`). Install anything only with the user's go-ahead.

3. **Start stop.** Send the opening questions (below) and end the turn.

4. **Surface.** Write `00-coordinate/route.md`: the surface (where it plays, at which sizes, aspects and themes); the constraints the surface forces (a GitHub README cannot run JavaScript or autoplay video; email means GIF; a broadcast spec fixes the codec); the feasible media given the surface and the doctor; the behaviour (linear, looping, stateful or live); the required formats; the candidate time authority (an edit, an audio track or a runtime clock); and the write boundary (which of the user's files may change). Do not choose the medium here. Where the surface fully determines it, record that as a constraint.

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

## The start stop

Say in two or three sentences how you read the request and what will come out of it, and that it will be made at showcase level unless they want something plainer. Then ask, in one batch of one-line questions, only what the prompt and the supplied files leave open:

1. Where it plays and for how long: the placement (a feed, a site hero, a broadcast slot, someone's edit), the length or loop, the sizes and aspects.
2. The target format. When it goes into an edit: that edit's exact frame rate (25, 24000/1001…), frame size, codec and whether it needs alpha. Otherwise: the files to deliver.
3. Sound: is there a track, voice-over or music to time to, and is it the clock?
4. Source files: the mark, fonts, palette, guidelines, footage or data the piece must be built from rather than imitated.
5. Subagents: may builders make whole pieces or sections side by side, and may mechanical jobs go to a smaller, faster model? The host won't start either unasked.
6. Directions to carry: three are always written; should one go forward to roughs, or two or three side by side?

Record the answers in the card and in the Stops table, in the person's words.

## The workspace

```text
WORKSPACE/
  project.md
  00-coordinate/   doctor.md, route.md
  01-brief/        brief.md, ingredients.md, assets.md, footage.md, words.json, interpretation-check.md
  02-arc/          directions.md, selected.md, territories.json
  03-storyboard/   roughs/, contact-sheet.png, comparison.md
  04-lookdev/      frames/, review.md
  05-experiment/   motion/, temporal-sheet.png, experiment.md, lock.md, lock.json, changes.md and the locked file
  06-specialists/  handoff.json, <skill>/ for each selected specialist
  07-rendering/    source/, frames/, manifest.json
  08-delivery/     output/, delivery-spec.json, delivery-note.md; accessible/ when accessibility is requested
  09-review/       review.md, viewers/, sheets/
  receipts/        <piece>/ with brief.md, runs.jsonl and one <skill>.json per skill
  logs/            background job logs
```

Use fewer auxiliary files when the work is small. Keep the interpretation check, the three directions, the visible roughs, the still and motion gates, the lock, the receipts, the decoded delivery check and the final review.

The workspace is the project's memory. When you resume, read `project.md`, run `status`, and carry on from the first phase that isn't done. A workspace made with an earlier version still opens; `check` lists what to add to bring it up to date.

**Existing results count.** When the person brings an approved direction, storyboard, style frames, brand motion guidelines, a locked animatic or a locked edit, mark that phase `done (existing)` in `project.md` and name the evidence, rather than running it again.

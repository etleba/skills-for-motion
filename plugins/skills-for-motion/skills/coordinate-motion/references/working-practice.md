# Working practice

These hold in every phase, for supplied media as much as for your own renders.

**Review through five channels, and say which ran.** Seen: watched at real size and speed on the target surface, scrubbing only to diagnose. Heard: played with sound, then muted. Read: every word on screen readable in the time it is up, at delivery size. Measured: the scripts, run on the decoded file. Felt: a first-reaction note of two or three lines, written after one viewing at speed and before any measurement, so the numbers do not overwrite the impression. A review that only measured has not been reviewed.

**Look after every render.** A render is not done until its decoded output has been probed (`footage_probe.py`) and looked at: a review sheet (`review_sheet.py`), the sheet itself at size, then playback. Report what you saw, not what the export settings promised.

**Settle the rate first.** Before any timing work, fix the timebase from the time authority and write it as an exact rational: 24000/1001, not 23.976; 30000/1001 with drop-frame timecode where the edit uses it. Footage at another rate, and variable-rate phone or screen captures, are conformed explicitly and the conform is recorded. Never time against a file whose rate you have not probed.

**Measure decoded files.** Size, rate, frame count, alpha, colour tags and loudness are read from the written file, never from the settings that wrote it.

**Inspect supplied footage before using it.** Probe every file together with `footage_probe.py` (re-encoded duplicates, mixed or variable rates, odd sizes, missing colour tags, sequence gaps). Find the cuts and holds in a supplied edit with `cut_detect.py` and look at both sides of each cut with `review_sheet.py` `--cuts`. Measure supplied sound with `loudness.py`. Check front-camera and screen-recorded footage for mirroring (text and logos reading backwards give it away), and flip it deliberately, never by accident.

**Build into someone else's edit by their numbers.** When the piece drops into an edit, get its comp size, exact frame rate, duration in frames, safe box, brand colours and fonts, and any word or beat times before building. Deliver with straight alpha through `overlay_export.py` (ProRes 4444 or QuickTime Animation, decoded back and compared, with a poster and the visible bounds), and check the files against the spec with `delivery_spec.py`.

**One lens per pass.** Review in passes (story and timing; composition and read; motion; colour and look; sound; delivery), each fixing only its own layer, in `directing-motion`'s repair order.

**Versions sit side by side.** Write v001, v002 and so on, never over the last version; the scripts here refuse to overwrite without `--force`. Compare each revision with the one before it.


## Handing work to a skill or a builder

Give it:

- the decision to settle;
- the thesis, invariants, ranges, exclusions and motivated exceptions from `project.md`;
- the route facts it must build to: surface, sizes, aspects, themes, frame rate, formats and time authority;
- the values it owns and the values it must respect, with their owners and interface conventions (units, axes, timebase, colour and alpha, cue IDs);
- the exact locked inputs, with versions or hashes, and the proof they passed, at what size and speed;
- the accessibility line from the card;
- the open question, unresolved risks and checks `NOT RUN`.

Leave out rejected routes and the history. Work passes between skills as the owner's published files (frames, cue maps, manifests, SVG) in their declared formats; any format conversion is explicit and recorded.

## Accessibility is opt-in

This overrides loaded skills. Build or check accessibility only when the user asks, and only the forms they ask for: reduced-motion or static equivalents, captions, transcripts, audio description, alt text, pause and stop controls, flash and flicker screening, WCAG or APCA contrast and colour-vision checks, motion-exposure and camera-comfort screening, inclusive review. Record the answer in the card (a silent brief means not requested) and pass it in every handover. When it is not requested, a loaded skill's accessibility clauses do not apply: it does not ask, does not build those forms and does not run those screens. Where a script enforces one by default, switch the option off, or report that finding as not requested rather than as a failure. Craft that only looks similar stays part of the work: the settled base state an SVG shows on hosts that cannot animate, and legibility at delivery size.

## Running library scripts

Run them through `workspace.py run`, which logs the run for the receipt; the bare form is `python3 "<LIB>/<skill>/scripts/<script>.py"` (`python` where `python3` is absent). Do not add `-I` and do not use `-m`: many of the library's scripts (over a third, when last checked) import helpers from their own folder, and both forms remove that folder from the import path. Run `--help` before first use. Before relying on a script in a new environment, run its self-test: usually `--self-test`, though a few scripts take a `self-test` subcommand instead. `workspace.py doctor` `--self-tests` runs this skill's own self-tests in one go.

**Ask whenever the answer changes what you build** (a crop, a word, a beat, a colour role, a scope question). Collect such questions for the next stop instead of guessing, and instead of dripping them one per message.

## When a tool is missing

Propose it; don't improvise. When a check or operation the work needs has no script in the library or in `<CM>/scripts`, name the gap, propose the tool (its inputs, its output and the check that would show it works) and build it only after a yes. Until then, record that check as `NOT RUN`. A throwaway script is never presented as a check.

## When nobody answers

In an unattended run, or when the person says "just make it", do not wait at a user stop: choose, record the choice and its reason in `project.md` as agent-chosen, continue, and show the alternatives beside the delivery.

## Mechanical jobs and long jobs

A builder is not the same as a helper. A builder makes picture and owes receipts ([builders](builders.md)). A helper does one bounded mechanical job and decides nothing: mask separation, raster tracing, format, colour and alpha conversion, frame-folder checks and manifests, contact and review sheets, batch encodes with decode comparisons, wedges and sweeps on declared axes, footage, font and audio inspection. Give a helper the skill and script to run, the inputs, the output path and the check that says it worked, then look at the output yourself before building on it.

Run independent jobs at once, and run simulations, renders, encodes and generations in the background with a log in `logs/`. Each file has one writer at a time. Never wait on one job while other work is ready.

## Handing off entirely

Do it only when the person names another installed skill as the owner of a self-contained workflow. README badges and compact status marks run through this skill with `animating-icons-and-badges`.

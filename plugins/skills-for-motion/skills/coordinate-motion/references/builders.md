# Builders, briefs and receipts

A **builder** is the agent whose files become the picture: whoever writes the scene, the timeline, the vector file or the component. It can be you or a subagent. This file says what a builder owes and how that is checked. Read it before the plan lock.

## Why it works this way

Reading done by one agent doesn't reach the agent that builds. Notes on a skill arrive as a summary, so the builder works from memory: it opens no reference and runs no script, while the project card says the skill was used. Asking for full use in words doesn't fix it either, because the same sentence can lead one builder to read dozens of references and another to read two. So the reading, the running and the building belong to the same agent, and a file proves it.

## What a builder does

- Loads the skills itself: those routed `always` in the phases it covers, which include the core three and `timing-and-easing`, and the specialists listed for it in the Builds table.
- Reads the references routed to it in full, and reads or skips with a reason every other reference those routes and its specialists hold.
- Runs their scripts on the piece's real inputs and builds from what they return.
- Works through one skill at a time and writes that skill's receipt before opening the next. A long build is compacted many times, and the receipts are what the builder rereads.
- Hands back proof: the files, the hardest frames, and a `check --piece` that passes.

A later piece in a series inherits settled values, such as the curve family, type sizes and palette. It doesn't inherit the reading, because a new subject asks new questions of the same references.

You keep the thesis, the choice between directions, every stop and the judgement of the result.

## Name the builders

Fill the Builds table in `project.md` at the plan lock:

```markdown
## Builds
| Piece | Builder | Phases | Skills |
|---|---|---|---|
| direction | lead | coordinate-storyboard, review | |
| film | builder-1 | lookdev-delivery | animating-text, simulating-physics |
```

One agent doing everything is one row: `film | lead | all | …`. Between them the rows must cover every phase, and every selected specialist must sit in some row. So must every conditional route recorded as loaded: add its skill to the row that covers that phase, your own included, and it owes a receipt like any other. "Loaded" with no receipt fails.

A builder accounts for every reference in its own specialists: read, or skipped with a reason. The first row that covers `specialists` also accounts for the skills every project loads, leaving out any reference that another piece's receipt for that skill already read or skipped. So no reference in a loaded skill goes unmentioned, and nobody repeats the lead's reading. Use short names without spaces; the piece names the folder in `receipts/`.

## Send the brief

Write the task in a file: what this piece is, what it must show and in what order, the locked inputs by full path, the values it must respect and who owns them, where it may write, the machine's limits, and what is still open. Then:

```bash
python3 "<CM>/scripts/workspace.py" brief "<WORKSPACE>" --piece film --task "<task file>"
```

It fills in `assets/builder-brief.md` with every skill, reference and script by full path and saves it as `receipts/<piece>/brief.md`. Send the builder one line: "You are `<builder>`. Read `<path to brief.md>` in full and follow it." It can read the same file again after a compaction. When you build the piece yourself, write the brief anyway and work from it.

## The receipt

`receipts/<piece>/<skill>.json`, written by the builder as it works:

```json
{
  "skill": "timing-and-easing",
  "piece": "film",
  "agent": "builder-1",
  "read": [
    {"ref": "timing-easing-and-spacing",
     "used": "a sentence or phrase copied exactly from the reference",
     "settled": "the lid opens over 14 frames on a decelerating curve"}
  ],
  "skip": [
    {"names": ["loops-idle-and-repetition", "loop_seam_audit.py"], "reason": "the film plays once"}
  ],
  "made": ["05-experiment/lock.md", "07-rendering/source/film.js"]
}
```

- `used` is copied from the reference, at least 20 characters, so a file that was never opened can't be claimed. Pick the line that changed something.
- `settled` says what that reading decided here. "Nothing changed, because …" is an honest answer.
- `skip` takes references and scripts; one reason can cover several names that share it. References routed `always` can't be skipped, because they decide things every piece has.
- `made` lists the files where this skill's work can be seen, relative to the workspace or absolute.
- Script runs aren't typed in. Run each script through the workspace, which records the command, inputs, outputs and exit code in `runs.jsonl`:

```bash
python3 "<CM>/scripts/workspace.py" run "<WORKSPACE>" --piece film --agent builder-1 \
  --skill timing-and-easing choreography_timeline.py -- --input "<real input>" --output "<where it goes>"
```

Self-tests, `--help`, runs on the library's own example files, crashes and unusable input (exit 2) are logged but don't count.

## Accept or return

```bash
python3 "<CM>/scripts/workspace.py" check "<WORKSPACE>" --piece film
```

It fails when a receipt is missing or empty, belongs to another agent, names a file, reference or script that doesn't exist, quotes words the reference doesn't contain, leaves a reference or routed script unaccounted for, skips something without a reason, or skips every script of a skill that is routed `always`, since at least one of those suits any piece. It warns when a specialist ran no script, or when more than half a skill's references were skipped: read those reasons before you accept.

On FAIL, send the list back to the same builder. Don't fill in the receipt yourself. When it passes, look at the work: a receipt shows that a skill was used, not that the piece is good.

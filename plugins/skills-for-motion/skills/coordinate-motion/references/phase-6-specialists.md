# Phase 6: specialists

Build the piece. Each selected specialist is used in full by whoever builds, in dependency order, and leaves a receipt. This is the longest phase and the one where skills used to be skipped, so work from the receipts, not from memory.

If builders make the pieces, read [builders](builders.md) now, send each one the brief that `workspace.py brief` writes, and accept nothing until `check --piece` passes.

Run each selected specialist from the plan, in the order given in [choosing specialists](choosing-specialists.md).

## Track the handoffs

Write `06-specialists/handoff.json` with one task per contribution, the lock first:

```json
{"base_dir": "/absolute/path/to/WORKSPACE", "tasks": [
  {"id": "lock", "owner": "syncing-to-sound", "depends_on": [],
   "deliverables": [{"path": "05-experiment/cue-map.json"}]},
  {"id": "mark-sting", "owner": "animating-logos", "depends_on": ["lock"],
   "deliverables": [{"path": "06-specialists/animating-logos/sting.svg"}]}
]}
```

Check it with `directing-motion`'s `handoff_matrix.py`. Set `base_dir` to the workspace's absolute path, because the script resolves a relative one against the current directory. When the plan is written, the check is for owners, unknown dependencies and cycles: `missing-deliverable` is expected then, and any other FAIL must be fixed. When a specialist's output is accepted, record its hashes with `workspace.py hash` `--task <id>` (it refuses to replace a different accepted hash without `--reaccept`); only recorded hashes let the matrix catch a changed file. Before `rendering` and in `review` the matrix must PASS.

## Routes

The core three stay in the loop while specialists work. In the route table, **When** is `always` or the trigger that makes the route a live decision. **Raise** is the decision to put to the skill, with the reference to read for it. **Run** lists the scripts that decision drives, on real project inputs. An `always` reference is read in full; every other reference is read, or skipped with a reason in the receipt.

| When | Skill | Raise | Run |
|---|---|---|---|
| always | `directing-motion` | specialist interfaces, dependency invalidation, integrated review → `specialist-orchestration-and-handoff` | `handoff_matrix.py`, `hierarchy_coherence.py` when departments compete for attention in one beat |
| always | `developing-visuals` | redlining specialists' output against the approved frames → `revision-and-redlining` | `design_drift_overlay.py measure`, `design_drift_overlay.py overlay` |
| always | `developing-looks` | the look across shots and departments → `look-lock-display-proof-and-handoff` | `look_lock.py params`, `look_lock.py signature` |

## Run each specialist

One skill at a time, finishing each before opening the next:

1. **Load it.** Read its SKILL.md in full.
2. **Read.** Follow its routing table for this piece. Every reference the skill has is either read in full or skipped with a reason; `brief` and `check --piece` list them.
3. **Run.** Set its scripts' inputs and options from those references and run them on the piece's real inputs with `workspace.py run`. A run on placeholder data to tick a box is worse than an honest skip.
4. **Build from the output.** Let the result change something. When a reading or a run changes nothing, say so in the receipt.
5. **Check** its hard gates and completion standard. Write into `06-specialists/<skill>/`.
6. **Write the receipt,** then update the ledger and the deliverables in `handoff.json`.

The skills meet in one motion system. The curve family, duration scale and stagger rules come from the lock; a specialist that departs from them records why. Keep iterating the actual output, not notes about it: after each skill, render the affected frames and look.

Before the next department finishes, review the integrated result against the thesis at representative fidelity; for cross-domain collisions, `directing-motion` → `specialist-orchestration-and-handoff`.

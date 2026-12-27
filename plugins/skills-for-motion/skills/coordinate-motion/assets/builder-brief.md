# Builder brief: {{PIECE}}

You are `{{AGENT}}`, the builder of `{{PIECE}}`. Your files become the picture, so you load the skills, read their references and run their scripts yourself. Work in the phases {{PHASES}}.

If your conversation is compacted, read this file again, then run the check at the end: it lists what is still owed.

## Read first

1. `{{WS}}/project.md`: the card, the thesis, the ledger and the locked choices.
2. The phase files, each one when you reach it: {{PHASE_FILES}}.
3. `{{CM}}/references/showcase.md`: what the finished piece is judged on.

## The task

{{TASK}}

## The skills, one at a time

For each skill, in this order: load it through your host's skill mechanism, or read its SKILL.md at the path below when there is none or when the host loads a copy from another folder. Read the references. Run the scripts on this piece's real inputs. Build from the results. Write the receipt. Then open the next skill.

Read a reference to its end. When a file comes back cut short, read the rest in a second call.

{{SKILLS}}

## Run the scripts through the workspace

```bash
"{{PY}}" "{{CM}}/scripts/workspace.py" run "{{WS}}" --piece {{PIECE}} --agent {{AGENT}} --skill <skill> <script>.py -- <its arguments>
```

Use `--help` first to see its inputs. Take the values you give it from the references and this piece. A script that doesn't suit the piece is skipped with a reason; don't run it on placeholder data.

## Write a receipt for each skill as you finish it

`{{WS}}/receipts/{{PIECE}}/<skill>.json`:

```json
{"skill": "<skill>", "piece": "{{PIECE}}", "agent": "{{AGENT}}",
 "read": [{"ref": "<reference name>", "used": "<at least 20 characters copied exactly from it>", "settled": "<what it decided in this piece>"}],
 "skip": [{"names": ["<reference or script.py>"], "reason": "<why this piece doesn't need it>"}],
 "made": ["<file where this skill's work can be seen>"]}
```

## Hand back

Run this until it no longer fails, then look at the piece at delivery size and speed, hardest frames first:

```bash
"{{PY}}" "{{CM}}/scripts/workspace.py" check "{{WS}}" --piece {{PIECE}}
```

Report, briefly: the result of that check; the files, by full path; the hardest frames, by number, and what you saw in them; two or three things in the piece that are different because of a skill; and everything `NOT RUN` or still open. Don't mark a stop as answered, and don't change the thesis: raise it instead.

# Brand, symbol and logo motion: production worksheet

Fill in the lines that apply to this job and leave the rest out. Keep the commands you actually ran, with their outputs, beside the files.

## 1. The job

- Mark or symbol, and its master file and version:
- Where it will be seen (sizes, hosts, durations, sound or muted):
- What the motion must say about the subject, in one sentence of actions, not adjectives:
- Identifying relation (late reveal, order, rhythm, transformation, speed):
- What must not change (geometry, lockup, clear space, colour, type, motion):
- Rights and licences checked (marks, fonts, audio), and what is NOT RUN:

## 2. Intake

- Subject language read (README, naming, outputs, imagery) and terms kept, with where they came from:
- `repository_signal_extract.py --repo ...`: ran / not needed
- Assets inspected: `svg_mark_inspect.py MARK.svg` result, counters, hazards:

## 3. Symbol and sizes

| Size and ratio | Counters kept | Thinnest part (device px) | Blur survival | Contrast and colour vision | Action |
|---|---|---|---|---|---|
| 16 at 1x | | | | | |
| 24 at 2x | | | | | |

Commands: `mark_size_ladder.py ladder ... --sizes ... --dpr ...`, `modifier`, `polarity`.

## 4. States

| State | Settled drawing | Meaning without colour | Reduced-motion form |
|---|---|---|---|
| | | | |

## 5. Motion

- Layers (element ids) and pivots:
- Timeline file and engine (SMIL or CSS):
- Duration, build easing, overshoot, hold (from `signature_timing.py measure`):
- Short forms: target durations, `retime` mode, shortest faithful duration found:

## 6. Variants

| Aspect | Duration | Lockup | File | Safe area ok |
|---|---|---|---|---|
| 16:9 | | | | |
| 9:16 | | | | |

## 7. Build record

```
mark_motion_builder.py ...
signature_timing.py ...
delivery_variants.py encode ...
```

## 8. Checks run on the delivered files

| Check | Tool | Result (PASS, WARN, FAIL, NOT RUN) | Notes |
|---|---|---|---|
| Layers equal the original | `svg_mark_layers.py` | | |
| Last frame equals the artwork | `mark_motion_builder.py render` | | |
| Decoded files match the manifest | `delivery_variants.py check` | | |
| Brand rules on measured values | `signature_timing.py check` | | |
| Viewed at real speed and size, on (display, size) | | | |

## 9. Delivery

- Files and static partners:
- Alt text and link target:
- Unresolved limits and what was not tested:

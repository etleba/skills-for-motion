# Symbol States and Icon Axes

> **Load when:** a symbol has states (toggle, selected, progress, warning), a modifier badge, filled and outlined variants, a variable-font axis (fill, weight, grade, optical size), a custom symbol that must sit in a host's type system, or the symbol responds to interaction.

A moving symbol changes state without replacing its identity or relying on colour alone. Design each settled state first, then the movement between them.

## 1. State semantics

List the stable states and what each means: the action, the result or the status. Each settled state must be legible alone, without movement. A transient frame must not look like a third unintended state. Keep toggle state, action feedback, progress, warning and decoration separate; mixing them is how a pulse is read as an error.

The reduced-motion form keeps the same meaning: a quick swap or a short opacity change that still tells action, result and state, with the settled state as the base and nothing left moving. Verify the settled state of every variant on its own.

## 2. Filled or outlined

Decide per symbol, size, polarity and state. A filled drawing can erase the gap that identifies a symbol; a thin outline can disappear at small size. Recognition differs from icon to icon: for many drawings the two read alike, a few read better as outlines because their characteristic cues are on the outer edge, and filled forms often read better reversed (light on dark), so test the symbol in hand rather than applying a rule. The worst combination is outline plus reversed contrast at a small size. Common conventions use filled for selected or active and outlined for unselected; use them only when they carry meaning, and mix the two only to signal state.

Preserve the diagnostic outer or inner features whichever you choose, and choose a state contrast that remains understandable throughout the transition, including when it is paused or motion is reduced. Compare with `scripts/mark_size_ladder.py ladder` (light and dark columns plus solid silhouette) and `scripts/mark_size_ladder.py polarity MARK.svg --outdir out`, which also shows a light-on-dark version with reduced weight so you can judge whether the reverse form needs its own drawing.

## 3. Base plus modifier

Build a stateful symbol from a recognisable base object plus a distinct modifier (a package plus a tick, a clock, a cross). Balance the modifier's position, overlap, separation and apparent weight at each size while keeping the base's contour recognisable.

Put the base and the modifier in one SVG, each with an id, and run `scripts/mark_size_ladder.py modifier SYMBOL.svg --modifier badge --base body --gap 3 --sizes 16,24,32,48,96 --outdir out`. It writes the symbol with a knock-out gap around the modifier (`state-symbol.svg`), the version without it, and a sheet, and reports per size: the share of the base ink that remains outside the knock-out (`base-eaten` below 80 percent), the real gap in device pixels (`gap-closes` under one pixel), the modifier's thinnest part (`modifier-thin` under 1.5 px) and the area of the modifier against the base. `smallest_clean_size_px` is the smallest size with no warning; below it use a size-specific drawing or drop the modifier. The modifier needs its own temporal treatment too (it arrives with the consequence it signals, not before), and the combined state must read as one state.

## 4. Variable axes

For a variable symbol font, read the real axes first: `scripts/symbol_axes.py axes FONT.ttf` lists each axis tag, range and default, the named instances and the metrics. Names and ranges come from the file; do not assume that a fill, weight, grade or optical-size axis exists or what its range is.

Then sweep it: `scripts/symbol_axes.py sweep FONT.ttf --glyph NAME --axis wght=300:700 --steps 9 --outdir out` (several `TAG=lo:hi` entries move together; `--fixed TAG=value` pins others). The report gives per step the contours, counters, ink area, bounds, advance width and overlap with the previous step, and flags:

- `counter-count-changes` and `contour-count-changes`: the shape loses or gains an inner shape;
- `area-reverses`: ink rises then falls, so the axis is not a clean weight or fill change, or a polarity flips;
- `advance-drift`: the advance moves by more than `--advance-tolerance` em, so neighbouring text or controls shift while the symbol animates;
- `jump`: neighbouring steps overlap less than `--jump-iou`; for thin strokes this is sensitive, so look at the sheet before concluding.

Animate only the range that holds, one axis at a time and then in combinations, and provide a static alternative for hosts without variation support. Optical size changes spacing and detail with size; if a font lacks the axis, use static optical masters.

## 5. Custom symbols from a host template

To make a symbol that lives in the host's type or control system (a font-based symbol set, native controls) start from the host's actual template and required masters. Counts of masters and variants in documentation are summaries; inspect the current template and interpolation requirements.

`scripts/symbol_axes.py interpolate light.svg regular.svg heavy.svg --positions 0,0.5,1 --at 0.25,0.75 --baseline-y 90 --em 100 --cap-height-em 0.7 --outdir out` checks that the masters are compatible (same subpath count, segment types, closed flags and winding) and refuses with the exact mismatch if not; otherwise it writes each requested weight and checks it against the host: the symbol should not hang more than 0.1 em below the baseline, and its height should match the cap height when it sits beside text. Inspect the requested weights and scales in the host's own rendering before export. When the masters are incompatible, redraw the one that differs from a copy of another master so subpath count, segment types and winding match; when the symbol hangs below the baseline or misses the cap height, move or scale the masters, not the exported weights, and interpolate again. Where the host takes only static symbols or the template is not available, draw each needed weight on its own and check each in the host the same way.

## 6. Interaction

- **State machine.** Represent a complex symbol with explicit states, guarded transitions and, where needed, nested or concurrent regions. Map real inputs and events to motion. Decide who owns each visual value and side effect, and define cancellation, re-entry and completion, rather than letting independent animations invent state.
- **System truth.** Respond at once to activation, but let the system's truth set the committed state. Do not animate to success before the action succeeds. Support interruption and reversal for toggles and rapid repeats.
- **Stable target.** Keep the active target and hit area fixed even if the visible geometry moves.
- **Honest choices.** Check that visual and temporal presentation does not mislead: false urgency, concealed information, unequal discoverability, or a transition that steers an action. Correct the actual hierarchy, timing, labels and recovery path so the choices and consequences are understandable.
- **Haptics.** Give a haptic event a communicative job, calibrate timing, intensity, duration and repetition on the real actuator and task, compare with and without it, keep it optional and supply a visual cue where haptics are unavailable.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| A clever transition between ambiguous states | settled meanings unclear | fix each still first |
| Success shown before success | animation tied to input, not result | tie the committed state to the system |
| The symbol seems to move away from the pointer | visible bounds changed, target did not | keep the target fixed |
| Weight changes shift the text | advance drift | fix the advance or compensate |
| Modifier merges with the base at 16 px | gap closes | size-specific drawing |

## Completion checks

- [ ] Every settled state is legible alone and in the reduced form.
- [ ] Filled or outlined was decided per symbol, size, polarity and state, and checked on the ladder.
- [ ] The modifier sweep gave a smallest clean size, and smaller sizes have their own drawing.
- [ ] Axes were read from the font and swept over the range actually used.
- [ ] Interaction states have owners, guards and a reversal path.

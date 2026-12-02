# Experiment Design and Factorial Comparison

> **Load when:** a choice depends on how several factors act together, a range has to be bracketed to its failure edge, seed noise has to be told from a real difference, or a comparison needs people as well as frames.

These rules are those of the procedural parameter study (designs, seeds keyed by purpose, infeasible runs kept out of averages), adapted for creative comparison. `python experiment_design.py` designs, renders and measures the runs, then reads the effects.

## Decide the question before the design

| Question | Design | Why |
|---|---|---|
| Does this one factor matter, and where does it break? | `oat` around a default, or a bracket | cheap; one factor at a time |
| Which of many factors matter at all? | `morris` | elementary effects screen many factors with few runs |
| Do two factors interact? | `factorial` (every combination) | the only design that shows an interaction directly |
| Many factors, little budget | `fractional` | half the runs; some interactions aliased, and the report says which |
| What does the whole space look like? | `lhs` or `random` | coverage without a grid; `stratified` also balances listed values |
| Does it survive the extremes? | `stress` | each factor at multiples of its default, then corners of interacting sets |

A grid larger than `limit` is refused, because cutting its first rows leaves the leading factors unexplored. Raise the limit, choose `lhs` or `morris`, or set `allow_truncate` for an evenly spaced subset with a warning.

## Procedure

1. **Write the space.** `assets/experiment-space.schema.json`: each factor as a list of values (the middle one is the default) or `min`, `max`, `steps`, `scale`, with a unit. Add `replicates` so every point is rendered with its own `seed`; without replicates the noise cannot be measured. Declare `unit`: what counts as one independent observation.
2. **Design.** `python experiment_design.py design --input space.json --output design.json`. Every point has an id from its parameters; render external work into a folder named by that id.
3. **Run and measure real output.** `run --design design.json --scene sketch --output runs.json` renders a built-in rough per point; `--frames-root renders/` measures renders you made; `--command "python model.py"` runs any program that reads parameters as JSON and prints metrics. Metrics come from the frames: motion energy, moving time, path length, settle time, foreground area, edge density, hold time, flash transitions. `--cache runs.json` resumes.
4. **Analyse.** `analyse --input runs.json --response path_length_diag [--block scene] [--noise-floor 0.01] [--unit render]`.

## Reading the effects

- **Main effect:** for a two-level factor, the mean response at the high level minus the mean at the low level, over a balanced design.
- **Interaction:** half the difference between a factor's effect at the high level of another and at its low level. If an interaction beats the noise, do not read those factors' main effects alone: the factor does one thing in one setting and another in the other.
- **Noise:** the pooled standard deviation over replicates (same factor settings, different seeds). An effect is called within noise when it is smaller than the t-quantile times its standard error; the report says so per term. With no replicates it declines to say.
- **Nuisance:** a factor you do not care about but cannot remove, such as the scene or the clip, is a **block**. `--block scene` removes each block's mean before the effects are computed and reports the share of variance the block carried. Estimate effects within blocks, never across them.
- **Aliasing:** a fractional design reports its defining relation, such as `I = ABCD`, and its resolution. At resolution 3 a main effect shares its estimate with a two-factor interaction. Read it as "this or its alias" and spend runs to separate them when it matters.

## The unit of observation

The unit is the thing that can vary independently. Frames of one render are not independent: they share the render's seed, clip and settings, so a thousand frames are one observation. Count renders (seeds) when the question is about the system, viewers when it is about perception. Each cell wants at least two independent units; the report flags `pseudo-replication` for frames and `one-unit-per-cell` for single renders.

## Bracketing one parameter

To find the useful range and its failure edge, hold the scene and viewing condition fixed and vary one parameter in an `oat` design. Pass constraints, for example `--constraint path_length_diag:max=2.5`, and read the bracket: the contiguous range around the default that passes and the first failing value on each side. Retest interactions only after each parameter's edge is known. Several confounded changes at once teach nothing about which one failed.

## Behavioural comparison with people

When an experimental change is meant to improve use, preference alone is not evidence. Control assignment, exposure, content and competing changes; capture task success, errors and time as well as any click or preference measure; inspect the uncertainty before attributing a result to the motion. `python experiment_log.py audit --input record.json` checks the plan against the runs: held variables really constant, moved variables really varied, evidence files present. A small panel's spread is wide; report it rather than a bare mean.

## Failure signatures

| Seen | Cause | Correction |
|---|---|---|
| "The best setting" fails on another seed | one seed treated as representative | replicates; analyse noise |
| A big effect vanishes in another scene | scene not blocked | `--block scene` |
| Two factors "do nothing" alone | interaction | factorial; read the interaction row |
| Effects without error bars | no replicates | add `replicates` or a noise floor |
| Huge n from a few clips | frames counted as observations | unit = render or viewer |
| Aliased terms in the report | fractional design | add the runs that separate them |

## Completion checks

- [ ] The question chose the design; the grid was not silently cut.
- [ ] Replicates, blocks and the unit of observation are stated.
- [ ] Effects were read with the noise they have to beat; interactions were checked before main effects were trusted.
- [ ] The range edge for each parameter in the final choice is known.
- [ ] The record's plan matches the runs that were made.

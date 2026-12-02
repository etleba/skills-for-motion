# Rule Grammars and Generated Choreography

> **Load when:** generating a family of forms from rules (buildings, ornaments, symbols, modular sets, layouts), choreographing many elements from groups and phrases, building rhythm and stagger procedurally, or generating type behaviour from rules.

Contents: grammar before sampling; expanding a grammar; auditing a family; modules and implicit shapes; choreography from groups and phrases; grouping, rhythm and stagger; procedural type; failure signatures; completion checks.

## Grammar before sampling

When the work is a family rather than one result, define the grammar first: production rules, parameter ranges, invariants, termination and a seeded replay policy. Then:

- separate structural variation (topology, massing, event order, hierarchy) from surface variation (noise, texture, jitter); surface noise must never rewrite structure;
- let global composition constrain local variation: the facade decides the floors, the floors decide the windows;
- write deliberate exceptions as explicit branches with their own conditions, not as random breaks nobody can explain;
- when instances are cheaper to search than to author, search the compact rule and parameter space (see the parameter experiments reference) instead of hand-picking seeds.

A family is coherent when a reviewer can say why two variants belong together and which rule made them differ. Test that by rebuilding a representative scene from the rules alone and seeing where interpretations diverge; refine controls and examples there while keeping expressive range.

## Expand a grammar

Write the grammar to `assets/variation-grammar.schema.json` (checked by `scripts/_schema_check.py`) and run `scripts/variation_grammar.py expand --input grammar.json --output shapes.json --svg preview.svg`.

- **Axiom:** starting boxes with a symbol, position, size and rotation.
- **Rules:** per symbol, weighted alternatives. Each alternative has optional `when` conditions and an ordered list of `ops`.
- **Operations:** `split` along x or y by relative sizes into named symbols (an empty name leaves a gap); `repeat` a symbol along an axis at a target size, adjusted to fill exactly; `scale`, `translate` and `rotate` by fixed values or [min, max] ranges.
- **Context:** `zones` are named rectangles (joints, faces, ground, background tiers); `in_zone` and `not_in_zone` restrict an alternative to shapes whose centre lies in or out of them, so generation respects where the form must work. `depth_lt`, `min_size` and `max_size` gate by depth and size.
- **Stopping:** `max_depth`, `min_size` (shapes smaller stop) and `max_shapes` (a budget). Symbols without rules are terminals.

Each shape's random draws come from a stream keyed by its path in the derivation ("0/2/1"), so editing one branch does not reshuffle the others, and a seed replays exactly on any machine. The report lists shapes, counts per symbol and how often each alternative fired. WARN `budget-reached` means growth was unbounded for that seed; WARN `no-rule-allowed` means shapes had rules but none allowed in their context, so they stopped where they were.

## Audit the family

Add `--family 8` to expand eight consecutive seeds and audit them together:

- `never_fired`: alternatives whose conditions never held; a branch nobody sees is a design that does not exist;
- `identical_pairs`: seeds that produced identical results; the grammar has too few real choices;
- shape counts per seed, to spot runaway growth and collapse.

Check invalid states (a door hanging in mid air, a window across a joint), topology breaks and sensitivity near parameter boundaries by looking at the SVG previews of the extremes, not only the middle.

## Modules and implicit shapes

- Build interoperable modules with deliberate size, orientation, curvature and functional variants, including corners and transitions; vary their sequence and context, and reserve unique pieces for emphasis. Reuse strips of surface or construction detail across compatible modules, checking scale and joins.
- When forms must blend, offset, round or morph continuously, represent them as implicit (signed-distance) shapes and combine them with distance operations; choose the sampling resolution and iso-value deliberately, and extract an explicit proxy when the next stage needs geometry.

## Choreography from groups and phrases

Many elements move with intent when space is divided into tagged groups and time into phrases, and each group-phrase pair gets a transformation. Run `scripts/variation_grammar.py choreograph --input chor.json --output tracks.json` with:

- `elements` ({id, x, y}, for example the output of a scatter) or a `grid` {cols, rows, gap};
- `groups`: `by` column, row, ring (with `centre`) or attribute, and a `count`;
- `phrases`: named {start, duration} spans;
- `assign`: rows of {phrase, groups, prop (dx, dy, rot, scale, opacity), from, to, ease, stagger, max_total_stagger, order (x, y or a point to radiate from), amplitude_jitter, offset_jitter};
- `fps`, `seed`, `min_gap`, `synchrony_limit`.

It samples every element's track and reports collisions closer than `min_gap`, the peak number of simultaneous motions and when it occurs (a sweep over every start and end), and frames where more than `synchrony_limit` elements reach their fastest moment together. Emergent synchrony makes a crowd read as one pulse; break it with offset jitter or a different stagger order. Decide boundary semantics before trusting the concurrency count (does a motion ending at 0.8 s overlap one starting at 0.8 s? here, no), and remember the count is not attention or render cost; look at the frames it names.

## Grouping, rhythm and stagger

- **Grouping.** Synchrony, shared speed and direction, the same easing, a common origin, matched offsets and persistence all make elements belong together. Use them to bind what should group, and oppose them to separate neighbours that should not.
- **Rhythm.** Establish a recurring unit, then vary one controlled dimension (spacing, scale, orientation, content, speed or duration) to build expectation without losing the pattern. Reduce a repeated design to an ordered sequence of sizes and intervals and vary it by omission, reversal or scaling, so the rhythm travels without copying outlines. When a repeated action changes one consequential thing on each return (effort, damage, response), decide when to escalate, reverse or stop before the repetition wears out.
- **Stagger.** Order the offsets by meaning (reading order, distance from a cause, hierarchy), control delay and overlap, and cap the total with `max_total_stagger` so the last item still arrives while it matters; as counts grow, shrink the step rather than the cap.

## Procedural type

- Map the counters, joins, strokes and terminals that make each glyph itself, and keep or deliberately hand off those features through procedural deformation; use a cut or match when interpolation cannot stay readable.
- Track apparent letter gaps through scale, rotation, depth and blur, and adjust spacing at intermediate states so letters neither collide nor open holes.
- Drive variable-font axes inside the real font's ranges, one axis at a time before combinations, and correct reflow or broken glyphs.
- Generate a type scale from a base and ratio, then hand-tune sizes, weights and spacing per role where the progression fails.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Variants look alike | few real choices | `--family`; read `identical_pairs` |
| A rule never shows | its conditions never hold | `never_fired`; widen or move the zone |
| Generation explodes on some seeds | no size or depth stop on a self-rewriting rule | `max_depth`, `min_size`, read `budget-reached` |
| Generated forms ignore joints or ground | no context zones | add zones and `not_in_zone` conditions |
| The crowd pulses as one | shared phase or order | offset jitter, change stagger order |
| Elements collide mid-move | paths not checked | `min_gap`; change offsets or amplitudes |

## Completion checks

- [ ] The grammar states rules, ranges, invariants, stops and seeds; structure and surface variation are separate.
- [ ] Expansion came from `variation_grammar.py expand`, and a family of seeds was audited for unused branches, duplicates and growth.
- [ ] Choreography came from `choreograph`, with collisions, peak concurrency and synchrony read and the named frames inspected.
- [ ] Rhythm, stagger and procedural type keep the recognisable pattern and the read.

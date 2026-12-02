# Data Identity and Correspondence

> **Load when:** deciding which mark in one data state is the same thing as which mark in the next, before any geometry is interpolated: keys and joins, entities that persist, arrive, leave, come back, are renamed, merge or split, or change what they are.

A smooth transition between the wrong pairs is a lie told well. Build the correspondence from the data first; only then move anything.

## Contents
- Define the entity and its key
- Join the snapshots
- Read the join report
- Renames, merges and splits
- Reclassification and reused keys
- Aggregates and individuals
- Following an entity through the move
- When to cut instead
- Failure signatures
- Completion checks

## Define the entity and its key

1. **Name the unit of observation.** One row is one what: a country-year, a test run, a household? The key must identify that unit, not a row number or a screen position.
2. **Choose the key fields** (`"id"`, or a composite such as `["region", "year"]`) and keep their type consistent: the number 1 and the string "1" are different keys, and silently merging them joins the wrong entities.
3. **Check uniqueness.** A key that appears twice in one state is a duplicate or an accidental many-to-many join; it creates two marks that look like one motion bug. Deduplicate or aggregate first.
4. **Never infer correspondence from screen position** when a key exists. Proximity matching pairs the wrong marks as soon as values cross.

## Join the snapshots

Run `scripts/data_join.py` on the states in order (two, or a longer sequence):

```json
{"key": "id", "identity_fields": ["category"], "compare": ["value"], "tolerance": 0,
 "snapshots": [{"id": "2023", "rows": [...]}, {"id": "2024", "rows": [...]}],
 "mapping": [{"kind": "rename", "source": "Gwent", "target": "Newport", "between": ["2023", "2024"]}]}
```

`data_join.py states.json --output join.json`. A chart-transition spec (the input of `transition_plan.py`) is accepted as it stands, joined by its `chart.key` (a line chart's points by series and x) with its `mapping`, so the join and the plan always read the same data. Key errors (mixed key types, a key list given as a string, missing or empty keys) stop it with exit 2 before anything is compared; duplicate keys are a FAIL finding.

Each snapshot is compared with the **previous** one, so an entity that leaves and returns is seen as a re-entry, not as a persistent mark. The report also keeps the comparison with the first snapshot (keys persisting, added and removed since the start; the keys common to all; the union), which is what a "since the beginning" summary needs.

## Read the join report

| Class | Meaning | Visual treatment |
|---|---|---|
| `persist` | same key in both states | the same mark moves or changes; never destroyed and recreated |
| `enter` | key only in the later state | appears where it lands, at its value, in an entrance stage |
| `exit` | key only in the earlier state | leaves where it stood, at its value, in an exit stage |
| `reentered` | key left earlier and is back | confirm it is the same entity before treating it as continuous |
| `renames` | declared old key to new key | one continuous mark with its label changing |
| `merges` / `splits` | declared parts to whole, whole to parts | an explicit gather or divide stage |
| `changed` | persisting keys and the fields that changed, with numeric deltas, each also as a share of the largest change in its field (`normalised`); `change_order` lists the keys largest change first, a diagnostic that never decides the staging | the value stage |
| `unchanged` | persisting keys with nothing changed | hold still while others move |

`object_constancy` (persisting keys over all keys in the transition) says how much there is to track. Near 1, animate the change; near 0, most marks are replaced and a cut or a side-by-side may communicate better.

Missing values are not exits. A key present in both states whose value became unavailable persists: its mark stays and shows the missing state (see `domain-change-uncertainty-and-missingness.md`). Fading it out as if removed tells the viewer the entity is gone.

## Renames, merges and splits

Exits and entrances that are really the same entity, or parts of one, must be declared, because no key can show them:

- **rename** (`source` leaves, `target` arrives): one mark, its label changes;
- **merge** (`sources` leave, `target` arrives): the parts gather into the whole; state the aggregation (sum, mean, maximum) because it decides what the whole's first value is;
- **split** (`source` leaves, `targets` arrive): the whole divides into its parts where they will stand.

`data_join.py` checks each mapping against the keys that really exist on each side, refuses a key that is merged twice or both merged and split, and removes the mapped keys from the exit and entrance lists. `transition_plan.py` then stages merges before the layout changes and splits after it (see `staged-statistical-transitions.md`).

## Reclassification and reused keys

- **Identity fields** are the fields that define what an entity is (its category, unit, definition). When one changes for a persisting key, the report flags a reclassification: show it as a labelled change, not a smooth move, and do not carry the old category colour forward.
- **A reused key is not proof of continuity.** A re-entered key, or a persisting key whose every compared field changed (`possible-replacement`), may be a different entity under an old code. Check the source; if it is new, give it a new key.
- **Persistent colour and labels** stay only while their meaning is stable.

## Aggregates and individuals

When the transition changes grouping (individuals into regions, months into years), decide what the viewer must follow: individuals, the aggregates or only the result. All three cannot stay fully trackable. Common choices:

- follow aggregates, with individuals fading as they gather (merge);
- follow a few highlighted individuals and let the rest become texture;
- cut to the new grouping and keep the old one as a small reference.

When marks are instances standing for records (a dot per household, a particle per event), keep each instance's identity tied to its record through any recycling or reuse of slots: a recycled slot must not look like the same record moving. A fixed random seed does not keep identity if records are inserted or reordered; key the instance to the record.

## Following an entity through the move

- **Crossing paths swap identity.** When two marks of the same colour pass through each other (a reorder of bars, points crossing), the eye can lose which is which. `frame_value_readback.py render` reports such moments as `marks-overlap`. Stagger the reorder in reading order, lift moving marks onto separate lanes, keep labels attached, or give the marks a distinguishing outline while they move.
- **Stagger only in a meaningful order** (left to right, by rank). A stagger in arbitrary order suggests a ranking the data do not contain.
- **Labels and colour travel with their mark**, never with a position.
- **Check the densest case:** the largest update, the most crossings, the most marks.

## When to cut instead

Animation helps a viewer relate the new state to the old one; it does not guarantee they notice the change. Compare three treatments on the real content:

1. a cut, with the before state available;
2. an animated correspondence;
3. a non-motion cue (a highlight, a delta label, a ghost of the old value).

Test whether viewers notice the change and relate it to the right prior state. Simultaneous changes can still hide the important one; intermediate frames do not guarantee comprehension. Keep identity when the entity persists; signal replacement explicitly when it does not. Provide a static before-and-after, or direct labels, wherever animation is unavailable.

## Failure signatures

| Signature | Cause | Fix |
|---|---|---|
| Marks swap places mid-transition | joined by row order or position | join by key |
| Two marks for one entity | duplicate keys, many-to-many join | deduplicate or aggregate first |
| An entity "dies" and a twin is "born" | rename or merge not declared | mapping in `data_join.py` |
| A missing value fades like a removal | missing treated as exit | persist with the missing state |
| A returning code animates as continuous | reused key | confirm identity; new key if different |
| Viewers lose a bar during a sort | same-colour crossing | stagger, lanes, outlines; check `marks-overlap` |

## Completion checks

- [ ] The unit of observation and the key are written down; key types are consistent and unique.
- [ ] `data_join.py` ran on the real states; its FAILs are resolved and its WARNs answered.
- [ ] Renames, merges and splits are declared, with the aggregation for merges.
- [ ] Missing values persist as missing; reclassifications are labelled.
- [ ] The densest, most-crossing update was watched at speed and read back.

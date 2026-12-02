# Subject Research, Distinctive Language, and Narrative Grounding

Use this reference when the work must feel inseparable from a real subject, repository, organisation, product, place, person, or supplied story rather than merely matching a visual category.

## Build the subject model from observable material

Prioritise material that reveals how the subject actually behaves or speaks:

- names, commands, subsystem terms, product states, errors, examples, rituals, and recurring actions;
- README/opening language, captions, headlines, dialogue, filenames, test scenarios, user-visible copy, and audience language;
- existing imagery, symbols, spatial conventions, materials, and characteristic behaviours;
- contradictions between stated identity and observable consequence.

Separate three layers:

1. **observed/supplied:** directly present in the source or witnessed behaviour;
2. **interpretation:** a plausible creative reading grounded in those observations;
3. **fictional invention:** a deliberate addition made for the work.

Never present an interpretation or satirical exaggeration as a factual claim about the subject.

## Extract distinctive language

The goal is not keyword frequency. It is language that would sound unusually at home in this subject and unusually out of place in a generic project.

1. Give high information-bearing fields more influence: name, description, opening copy, commands, named subsystems, unusual filenames, test scenarios, errors, and brand language.
2. Split snake_case, kebab-case, and camelCase for matching while preserving the original compound for display.
3. Down-weight repeated generic terms. Use logarithmic or another diminishing frequency transform so the twentieth occurrence does not count twenty times the first.
4. Reward terms and phrases that recur across independent documents or contexts.
5. Preserve meaningful multiword phrases and original spelling/case for memorable identifiers.
6. Keep a rare specific term when it carries more subject identity than a frequent generic noun.
7. Inspect each high-ranked term in context before using it as a visual or narrative anchor.

When deterministic extraction helps, use `scripts/subject_language.py`. Its ranking is a navigation and ideation aid, not proof that a term represents the subject's meaning. `extract` reads one JSON file: `documents` (each with a unique `id`, a `field` label that defaults to `body`, and `text`), `field_weights` (field label to a number above 0; a field not listed counts as 1.0) and `generic_terms`. Give the identity-bearing fields in step 1, such as name and opening copy, clearly more weight than body text (the script's self-test uses 4 against 1); if one field's boilerplate dominates the top terms, lower its weight, and if the terms you recognise as the subject's own rank low, raise the field that holds them. The script drops every listed generic term and any phrase made only of listed words, so when a generic word still ranks, add it to `generic_terms` and rerun; `--top-k` (default 50, up to 500) only trims the list.

## Route language into creative vocabulary

A subject term is a query, not a finished direction.

1. State what the term means in its source context.
2. Identify the visual, material, spatial, temporal, sonic, character, or narrative relationship it suggests.
3. Search a supplied domain-vocabulary index only when that can expand a live creative decision. The index is a JSON file the project supplies: an `entries` array whose items carry `id`, `category` and `text`, and optionally `keywords`, `source` and `relationship`. None ships with this Skill; with none, the lookup is `NOT RUN`, so note the missing index and go from step 2 to step 5 with the relationships you identified yourself.
4. Inspect suggestions in context and retain only structurally useful correspondences.
5. Convert the chosen relationship into a visible rough, timing test, style frame, or production rule.

Do not run a large design-language extraction when a bounded vocabulary lookup answers the question. Bound the lookup with one subject term or phrase per `--term` and with `--per-category` (default 5, allowed 1 to 50): keep the default, and change the terms before raising the cap when a category returns nothing useful. Do not accept a suggestion merely because it shares words with the query: the lookup matches words, not meaning, and misses entries that use other words or non-Latin text, so read each returned entry's text and source before using it.

## Contradictions and satire

When the subject contains a productive mismatch:

- state the subject's presented purpose or language;
- state the observable behaviour or consequence that creates the tension;
- preserve both long enough to test whether the collision is real, contextual, or based on a hidden assumption;
- for satire, imitate recognisable language/forms faithfully enough that the audience can identify the target, then extend the same internal logic until the consequence becomes visible;
- escalate the same contradiction rather than adding unrelated ridicule.

If a factual claim is necessary, verify it. Satire can work through structure, wording, juxtaposition, and consequence without inventing evidence.

## Elicit concrete story and performance material

When a supplied story or setting is still abstract, ask for details that can become production decisions:

- spatial arrangement and what was near or far, open or blocked, stable or changing;
- visible actions, contacts, resistance, support, effort, pace, and interruption;
- light, sound, texture, temperature, material, and recurring objects;
- what the subject wanted, what opposed it, what choice changed the state, and what consequence remained.

Keep supplied details distinct from imagined reconstruction. Treat this as creative source development, not as a claim about the historical accuracy of a recollection.

When useful, observe a safe reference performance of a movement. Note load, support, resistance, breath, contact, and the sequence of effort. Separate mechanically observed behaviour from the exaggeration or symbolism chosen for the final animation.

## Adapt narrative to motion rather than transcribing it

Preserve the source's causal or emotional destination while reconsidering what the destination medium can show:

1. identify the event, relationship, or value change that must survive;
2. decide what can move into action, staging, sound, type, or environment instead of explanation;
3. recompress or reorder chronology when the new medium changes suspense, reading, or available time;
4. prototype the revised sequence;
5. revise writing and imagery together when the visual construction changes what still needs to be said.

A faithful adaptation preserves the useful relationship, not the source's original paragraph, panel count, shot length, or software convention.

For direct address, decide whether gaze belongs on the viewer/lens or on an in-world counterpart. Set eyeline and camera accordingly and test the actual framing. A near-lens look can read as an error when direct address is intended; an on-lens look can break an intended in-world relationship.

## Tonal drift and event pattern

For a gradual tonal shift, choose a small set of environmental or sensory cues and vary them while another channel retains its original register. Control strength, accumulation, and ambiguity so the discrepancy becomes noticeable at the intended point. A tonal drift can be subtle; it does not require deception about the actual state of an interface or service.

When recurrence itself matters, compare events across more than one relevant time window. Separate:

- isolated events;
- bursts or clusters;
- sustained holds;
- periodic recurrence;
- changes in participation or source.

Do not infer a meaningful rhythm from a single window or from a display animation that invents events between observations.

## Service-state grounding

For motion that explains a service or system, map the visible journey to the underlying actions before timing the sequence:

1. list user-visible stages;
2. align each with the underlying action, dependency, or handoff;
3. mark what is observable now, delayed, recoverable, unknown, or invisible;
4. decide which state change deserves visible motion and which needs a truthful stable label;
5. test failure, delay, retry, and partial-completion paths.

Do not animate inferred backend success. A beautiful progress story must still represent what the system actually knows.

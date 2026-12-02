# Brand Motion Language

> **Load when:** you are deriving timing, physicality, rhythm and transformation rules from an identity; writing the rules a team applies to new assets; auditing a preset or token set; or building a mark's behaviour from what the subject does.

A motion language is a small set of relationships that makes new assets recognisable without copying old ones. Derive it from what the subject does, state it so it can be tested, and check it against measured motion.

## 1. Derive behaviour from the subject's actions

"Energetic" and "trustworthy" do not tell anyone what to animate. Take the subject's characteristic acts from the intake (it stacks, it passes a packet, it folds pieces, it sorts, it waits) and write the behaviour concretely:

| Part | Write down |
|---|---|
| Relationship | what acts on what (a small part hands over to a larger one) |
| Conditions | when it happens (on arrival, on error, on completion) |
| Entry | how it begins (a preparation, a cut, a growth from the centre) |
| Sustain | what holds and what keeps moving |
| Exit | how it ends and what stays |

Run `scripts/signature_timing.py measure ANIMATION --output sig.json` on what you build. The measurement states when ink first appears, when the mark becomes identifiable, when motion peaks and stops, the rhythm of its pulses, the easing of the build and any overshoot. If the numbers do not show the behaviour you wrote, the animation does not express it: change the build until they do, or rewrite the behaviour if the measurement shows a better one. When the subject has no characteristic act to borrow (a holding company, an abstract service), derive the behaviour from its central tension (section 2) or from the mark's own construction (how its parts meet, divide or turn), and say which source the language came from.

## 2. Compress a central tension into a symbol

Find the tension the subject lives with (speed against safety, many against one, raw against ordered). Draw or choose a symbol in which that tension is visible, then derive the transformations and the reveal from the relation inside it: a formatter's mark might show a crooked line snapping straight; a router's might pass one part to the next. Draw a new symbol when there is no mark yet or the mark holds no relation that can move; choose an element of the existing mark when one already carries the tension, so the motion strengthens what people know. Test for decoration by swapping the subject. If the motion would suit another brand equally well, it is not derived from this one. Transformation mechanics are in the correspondence reference.

## 3. Rules, ranges and counterexamples

Write rules as testable lines: an invariant (the mark never rotates more than 15 degrees), a controllable range (build time 0.4 to 0.9 s), a counterexample (no bounce on error states). Tie each to the read it protects and give each an exception only with a reason.

`scripts/signature_timing.py check --rules rules.json --measurement sig.json` evaluates the rules against measured values. The file is `{"rules": [{"id", "field", "op", "value"}], "active_exceptions": [{"id", "reason"}]}`; operators are `== != <= >= < > in not-in exists`. A rule whose field is not in the measurement is reported as not evaluated, and a waived rule is listed with its reason. Useful fields include `duration`, `identity_s`, `identity_fraction_of_duration`, `settle_s`, `hold_s`, `overshoot`, `pulse_count` and `easing`.

## 4. A small family, with variation on purpose

- **Archetypes.** Direct response, enter and settle, exit, emphasis, relocation, reveal or transformation, ambient. Keep their relationships coherent and let distance, size and context change the parameters.
- **A recurring unit with a controlled change.** Establish the unit, then vary one dimension (spacing, scale, orientation, content, speed or duration) to build expectation without losing the pattern.
- **Hero behaviour is scarce.** Spectacle on every control erodes recognition; keep it for moments that deserve it.
- **Territories first.** For open work, start from several genuinely independent territories, apply a different mutation to the promising fragments of each, regroup by resulting concept, move useful discoveries between branches, and keep only enough parent context to know what changed. Turn the strongest into a visible rough.

## 5. Audit presets and curves

A library preset brings its own distance, overshoot, blur and implied importance. Inspect a preset's unit, path, easing, duration, overshoot and blur, replace what conflicts with the subject's meaning, and re-measure the result.

Evaluate easing as a time-to-progress curve. A CSS-style cubic-bezier maps time to progress through its x polynomial, so a given time must be inverted for x before the y value is read; `signature_timing.py measure` fits the build to the named curves (`build_easing_fit`) and `mark_motion_builder.py` inverts the curve for you. Read the curve at its ends: the onset, the arrival, the end slopes and any overshoot beyond 1. One engine limit matters: SMIL `keySplines` must stay within 0 to 1, so `mark_motion_builder.py sting` samples an overshooting segment into short linear steps for SMIL and keeps the exact curve for CSS.

## 6. Physicality that serves the identity

- **Preparation.** Choose the form of the lead-in (a physical load, a glance, environmental information, a held expectation) and its length against the action and payoff. Omission, reversal and a false preparation are legitimate when the reading needs them.
- **Push one feature.** Exaggerate the pose, path, timing contrast or physical response that must read, keep what must stay recognisable, and compare original and pushed at the real size. If amplitude does not improve the read, change the hold instead.
- **Follow-through.** Separate the driven part from what is attached. Tune stiffness, damping, inertia and phase, or hand-author the settle, and inspect starts, reversals, contacts and stops for detachment, wobble and accidental synchrony.
- **Agency.** Changes of speed, direction and response to events suggest self-direction. Match the degree to the brand: a mascot may seem to decide; a corporate mark should not.
- **Supporting actions.** A blink, glance, breath or weight shift comes from the behaviour and the beat, not from an independent endless loop. Compare the scene with and without each one for attention and meaning.

## 7. A little narrative, where the size and time can hold it

A mark can carry cause and change: a visible goal, a resistance, a choice and a changed state. Build the beats in that order, link each to the next by cause or contradiction rather than by sequence, and check that a viewer can say what the subject wanted and what changed; if they describe only movement, the scene is illustration. Useful devices, each only when the shot can bear it:

- the viewer sees a clue the subject misses, then the subject notices: hold the clue in view for at least one beat before the subject reacts, keep the subject's action going so the gap is visible, and check with someone unfamiliar that they saw the clue before the reaction;
- sincere text against a visibly contrary action, with time to infer the gap, or restrained text while the pictured consequence grows;
- an established routine broken by one desire or obstruction it cannot contain, so each attempt to continue exposes a contradiction;
- satire built from the subject's own language, forms and priorities, extended by its own logic, ending on a readable consequence.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Every asset has the same overshoot | one number used as proof of consistency | give each archetype its own range and test the whole family |
| Hero motion in routine controls | no frequency rule | see the short-forms reference for repeat frequency |
| Rules that cannot be checked | adjectives written as rules | rewrite with a field, an operator and a value |
| Preset copied from a library | importance and distance implied by the preset | measure it, then adjust or replace |
| Motion fits any subject | not derived from actions | return to section 1 |

## Completion checks

- [ ] The behaviour is written as relationship, conditions, entry, sustain and exit, and the measurement shows it.
- [ ] Rules are testable and `signature_timing.py check` ran on measured values.
- [ ] Archetypes share principles without sharing parameters; hero behaviour is reserved.
- [ ] Reduced and static behaviour still reads as the same identity.

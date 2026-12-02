# Visual Thesis and World Rules

> **Load when:** the brief names moods and adjectives but no visual argument; a style, world or identity must be chosen before design starts; or a set of design rules has to be written, tested, bent or carried onto an existing character, world or medium.

## Contents
- Write the thesis
- Test the thesis
- Turn it into world rules
- Symbols, personality and cultural reading
- Starting from something that already exists
- Bending a rule
- Failure signatures
- Completion checks

## Write the thesis

A visual thesis is a causal sentence, not a style name: **because the story is about X, experienced through Y, the world will behave visually like Z.** It states the experience the audience should have and the observable visual behaviour that produces it. "Contemporary fairy tale whose detail loosens away from the acting" is a thesis. "Painterly and cinematic" is a mood.

Fill this worksheet in one pass, in plain words, before drawing anything. Leave a field open and say so rather than padding it.

1. **Communication problem:** one sentence.
2. **Audience and viewing condition:** who, where, how long, screen, sound, access needs.
3. **Point of view:** whose perception organises the world, and what do they notice first?
4. **Audience sequence:** what they should notice, infer, feel and remember, in that order.
5. **Primary visual tension:** order against wildness, intimacy against scale, evidence against memory, human against machine.
6. **World invariants:** three to seven relationships that stay broadly true, each stated as a relationship ("detail is densest where the acting is") and not as an object.
7. **Variable axes:** what may change by character, place, time, emotion or world state.
8. **Prohibited defaults:** the visual habits that would dilute the thesis, including the generator or template default if one is in play.
9. **Proof scenes:** the easiest, the hardest, a transition and an exception.
10. **Production hypothesis:** how the look might be made, with the uncertainty named.

When the work is a brand system or a title sequence, replace the protagonist with the brand property or the viewer's action. When the work is short and repeated, the audience sequence is shorter, but the tension is still named. When the brief cannot yet support one thesis, write two or three competing ones and let the proof scenes decide between them; when the character, world or identity already exists, start from its recognisable relationships instead ("Starting from something that already exists" below).

## Test the thesis

- **Prediction.** A good thesis predicts choices in at least six domains: proportion, environment, edge, colour and light, material, camera, timing, type and effects. A modeller, an animator, a lighter and a motion designer should each be able to say one thing they would do differently because of it. If only the painter can use it, it is a finish.
- **Competitor test.** Swap in a competitor's brief or another episode. A thesis that still fits is an adjective stack; add the specific tension and the exclusion.
- **Exclusion test.** State what is deliberately absent. A thesis without exclusions cannot reject an attractive idea, so it will not protect the work.
- **Prediction by a reviewer.** Show someone the thesis and four unseen design choices; they should be able to say which belong. If they cannot, the rules are too vague.
- **Difficult-frame test.** The thesis must say something about the hardest proof scene, not only the hero frame. Use `references/exploration-matrices-and-style-wedges.md` to turn its variable axes into a matrix, and `references/style-frames-as-temporal-hypotheses.md` to choose the proof frames.

## Turn it into world rules

Write each rule as a conditional relationship, not a style command. For each domain the work needs (composition and camera, character, environment, props and graphics, shape, line and edge, value and colour, material and detail, type, effects, timing, sound relationship, delivery) record:

| Field | What it says |
|---|---|
| Intent | the viewer or story function the rule serves |
| Invariant | what normally happens |
| Allowed range | what may vary without breaking the reason |
| Forbidden default | the habit it excludes |
| Positive example, counterexample | one frame or sketch each, so the boundary is visible |
| Exception trigger | the condition under which breaking it improves the work |
| Verification | the test that shows it holds (partial-view recognition, squint, greyscale, final-size playback) |

A rule that cannot name its reason is a coordinate, not a rule. Keep the set small enough that someone can remember it; move detail into the domain references (`shape-language.md`, `edge-language.md`, `detail-hierarchy.md`, `value-structure-and-read-order.md`).

Check that the invariants are relationships. "The villain has a pointed hat" breaks as soon as the hat is hidden; "forces that threaten the home are angular and asymmetric, the home is round and symmetric" carries into posture, props, shadows and camera.

## Symbols, personality and cultural reading

- **A telling symbol (central tension).** Compress the story's tension into one graphic relationship, such as a mass pressing against a frame, and derive the transformations and the reveal from it. A symbol chosen because it looks apt, and then animated in general, is decoration.
- **Personality by whole combinations.** Build several coherent combinations of form, colour, type and behaviour, each a hypothesis about a personality, and test each combination as a whole with the intended audience. Changing one channel at a time cannot show how channels combine.
- **Borrowed relationships and meaning.** Before borrowing a formal or symbolic relationship, separate the perceptual structure (rounded against angular, large against small) from the learned meaning attached to it in one culture. Test the meaning in the audience's context. Do not let body, disability, ethnicity or gender stand in for moral meaning, and treat "circles are friendly" as a hypothesis to test in this world.
- **A variable mapped to a scene.** To express a real quantity as density, weather, terrain or growth, write the mapping and its limits (what range, what happens beyond it), and keep an exact reading available where the scene alone cannot carry the number.

## Starting from something that already exists

For an existing character, world or identity, list the relationships that make it recognisable and separate them from inherited weaknesses (a pose set, a prop, a rendering habit that only exists because of an old pipeline). Keep the first; adapt the second to the new narrative or medium. For translation across media, state the relationship (mass distribution, edge hierarchy, rhythm) and rebuild it from the new medium's affordances: paper cut-out, stop motion, vector motion, real-time engine and generated imagery each have different edges, depth and controls. Copying the surface of one medium into another is the usual failure.

When a motif returns, preserve enough of its form to recall the first occurrence and change its relationship, consequence or reading. Inspect whether viewers notice the callback without being told.

## Bending a rule

Break a rule only when the story benefit is named, the viewer can still orient, the contrast with the baseline is meaningful and the downstream cost is accepted. Then:

1. Prototype the break beside its baseline, not alone.
2. Test orientation through the transition: does the viewer know where they are after the change?
3. Decide whether it is a one-shot exception, a sequence state or a permanent evolution of the world.
4. Treat repeated exceptions as a sign that the rule is wrong or underspecified, and rewrite the rule.

## Failure signatures

| Signature | Likely cause | Correction |
|---|---|---|
| The thesis is a list of adjectives | no causal tension | write the because-through-like sentence and the exclusion |
| Every candidate fits the thesis | no prohibited defaults | add the exclusions and the counterexample frames |
| Artists reproduce one hero frame only | rules written as coordinates | rewrite as relationships with ranges and tests |
| A late shot needs a hand-made exception | no proof scene covered it | add the hardest case to the proof scenes and re-test the rule |
| Exceptions become the default | no baseline beside the break | decide one-shot, state or permanent and put the baseline in the next frame |
| A symbol means something else to the audience | meaning assumed from one culture | test in context and change the form, not the caption |

## Completion checks

- [ ] The thesis names the experience, the visual behaviour and what is excluded.
- [ ] It predicts concrete choices in six or more domains and in the hardest proof scene.
- [ ] Each rule has a reason, a range, an exception trigger and a test.
- [ ] Borrowed meanings were tested against the audience's context.
- [ ] Every deliberate break is shown beside its baseline and classed as shot, state or permanent.

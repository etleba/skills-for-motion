# Characters, Machines and Physical Gags

> **Load when:** using characters, contraptions, small worlds or physical comedy as the experiment engine; varying anticipation, exaggeration or supporting action; or checking that a gag reads on first view and still works on repeated ones.

## Construct the gag causally

A gag is a causal chain with a surprise in it, not random deformation. Establish the **setup** (what the viewer comes to expect), the **expectation**, the **mechanical or character action**, the **reversal or surprise**, the **consequence** and the **recovery**. Teach the rule before breaking it: if the viewer has not learned the physical rule, the break is not a surprise, it is noise. Anticipation is how the rule is taught.

## Personality through mechanics

Machines and objects acquire character through how they move: acceleration, hesitation, overcompensation, joint limits, failure modes, sound and secondary action. Keep the physical rules consistent enough that the audience can predict them. Exaggerate contact, force and silhouette rather than speed alone: increasing speed makes a thing faster, not funnier. Personality built only from a face or decoration, with no mechanics behind it, is a sticker.

## Preparation: load, deny, reverse, repeat

Prepare a meaningful action through physical loading, a gaze or pose change, environmental information or a held expectation. Tune the preparation's visibility and duration against the action and the payoff, then use it as a variable. Make each of these a separate branch of the same gag and compare them:

- **Loaded:** the normal preparation, sized to the payoff.
- **Shortened:** less warning, more surprise.
- **Denied:** no preparation, the action just happens.
- **Reversed:** the preparation points one way and the action goes the other.
- **Repeated and false:** the preparation recurs without the action until the audience stops believing it.

`python animatic_strip.py build --input gag.json` with `alternates` re-times one beat and renders each version of the whole sequence side by side, so the timing of the preparation is compared as moving pictures. `python variant_sheet.py measure` gives each version's first change, peak and settle times for the comparison.

## Pushing a pose

Amplify the pose, expression, trajectory, timing contrast or physical response that carries the gag, while preserving the feature that must stay recognisable. Compare the original with the pushed version at the real exposure and viewing size. If amplitude alone does not improve the read, reduce the competing action or change the hold: a pushed pose that is held too briefly is invisible, and one that competes with other movement is lost.

## Supporting action

A performed supporting action (breathing, a glance, a blink, a weight shift, a fidget, an environmental reaction) clarifies character, intention or situation. Schedule it from the observed behaviour and the dramatic beat, not as independent perpetual loops, and compare the scene with and without it for attention and meaning. `python variant_sheet.py compare --variant with=a/ --variant without=b/` shows what the action adds in motion energy and timing. A supporting action that steals the core read, or that runs on a loop unrelated to the beat, has to go.

## Stage for the read

Protect the key cause and consequence from simultaneous competing motion. Use holds around recognition moments. Choose a camera and framing that make the spatial mechanism legible. Review first-view comprehension and repeated-view charm separately: a gag that reads once and tires, or one that only rewards the third viewing, needs different fixes. Keep dangerous or violent physical behaviour clearly stylised for its context.

## Failure signatures

| Seen | Cause | Correction |
|---|---|---|
| The surprise lands as noise | no setup before the break | teach the rule first |
| Everything moves on the punchline | no ownership of the moment | hold the rest |
| Personality is only a face | no mechanical behaviour | add acceleration, hesitation, limits |
| The pushed pose reads the same | amplitude only | change hold or remove competition |
| A blink or glance steals the beat | independent loop | schedule from the beat; compare with and without |
| It works once and tires | first-view logic only | check repeated viewing separately |

## Completion checks

- [ ] Setup, action and consequence are clear in space and time.
- [ ] The physical rule is coherent enough to support the break.
- [ ] The punchline timing was compared with at least one alternate, including a denied and a shortened preparation.
- [ ] A pushed pose and a supporting action were each compared with the plain version at real size.

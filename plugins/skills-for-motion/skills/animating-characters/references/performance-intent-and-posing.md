# Performance Intent and Posing

> **Load when:** define action, objective, attitude, key poses, silhouettes and line of action before interpolation.

## Start from intention

- Define what the character wants, knows, resists, notices, or decides in the moment. Pose choices should emerge from that action/attitude rather than from generic 'appealing' silhouettes.
- Separate external action from internal state. The same reach can be eager, reluctant, cautious, exhausted, deceptive, or automatic.
- Identify the story beat where intention changes; that change should be visible in pose, timing, gaze, or effort.

## Build readable poses

- Prioritise line of action, balance, silhouette, head/gaze, hand/foot intent, and asymmetry.
- Use contrapposto, compression/extension, and clear weight distribution where appropriate, but avoid forcing every pose into one formula.
- Pose negative space deliberately so limbs and props do not merge at important reads. To judge it, fill the negative shapes (between arm and torso, between the legs, between hand and prop) in a flat colour and compare their size across key and in-between poses; adjust the pose so the gaps that carry the read keep a comparable area and open or close in a deliberate order, rather than only keeping a minimum distance between limbs.

## Design pose-to-pose logic

- Choose keys around decisions, contacts, direction changes, and emotional pivots rather than evenly distributing them in time.
- Let anticipation clarify action direction and motive; let settle/follow-through reveal material and emotional residue. Tune the anticipation to the action: large or long enough that the direction reads before the action starts, small or short for a quick or expected move, omitted when surprise is the point, reversed (prepare one way, go the other) for misdirection, and repeated as a false start when the audience is meant to be wrong-footed. Replay at speed: if viewers cannot say what is about to happen, the preparation is too small or short; if they are ahead of the action, it is too long or too clear.
- Preserve continuity of gaze and intention even when the body moves through complex arcs.

## Review performance

- Read poses as still silhouettes first, then watch transitions at speed.
- Remove facial detail temporarily to test whether body intention survives.
- Check whether exaggeration improves the intended read or merely increases amplitude.

## Failure modes to catch

- Building attractive poses with no clear intention.
- Evenly spacing keys instead of placing them on decisions/contacts.
- Using symmetry that erases attitude or weight shift.
- Relying on facial animation to rescue an unreadable body performance.

## Deterministic aids

- `scripts/spacing_chart.py`  -  Analyse spacing progression and timing accents from key positions.
- `scripts/pose_timing_sheet.py`  -  Lay out pose, hold, breakdown, contact and accent timing on a frame clock and report each interval in frames and seconds; it sorts poses by frame first, so it will not flag entries out of order, and it does not total the duration.
- `scripts/arc_path_audit.py`  -  Measure authored joint/object path curvature, reversals and discontinuities.

## Completion checks

- [ ] Character intention and beat change are explicit.
- [ ] Key poses read in silhouette and support balance/weight.
- [ ] Transitions preserve gaze/intent rather than merely interpolate anatomy.

## Turn a static design into an animatable performance specification

A turnaround or character drawing is not enough when the asset must perform. For each required action, specify the camera-relative silhouette, contact points, articulation/deformation needs, important dimensions, appearance states and likely failure poses.

Include at least one neutral/base state, one extreme action state and one difficult contact or overlap state. If the design works only in the hero view, decide whether to change the structure or author a bounded view-specific cheat. Do not discover at final animation that an arm cannot reach its prop, a face disappears in profile or a signature gap closes in every useful pose.

## Stress the body or prop through required actions

Test holding, striking, pushing, sitting, turning, locomotion, handoffs and other story-specific actions before committing the rig/model. Trace failures to the actual cause: leverage, joint placement, appendage reach, collision volume, contact spread, balance or camera projection.

For rigid or miniature bodies with limited articulation, concentrate expression in the channels that can move: whole-body orientation, timing, gaze analogue, replaceable parts, camera, lighting, sound or a dedicated contact appendage. Simplify competing background motion so those limited cues can carry the acting. The failure signature is a miniature or rigid performer that reads as an object being moved: the viewer cannot say what it wants or when that changes. Test with the competing motion removed: show the shot to someone who has not seen the brief and ask what the performer wants and when it changes; if they cannot say, enlarge, or move earlier, the orientation, timing, camera or light change that carries the beat before adding new motion, then restore the surroundings and ask again.

## Preserve structural support while stylising

Study the real support and articulation relationships that make the body readable, then choose what to compress, exaggerate or omit. Preserve enough load path, joint logic and mass relation that poses can communicate weight even when anatomy is deliberately abstract.

Test the stylised structure from several views and during action: overlay the posed model on the approved design in each view, mark where mass, angles, spacing, asymmetry or gesture have shifted, draw the correction on the overlay and rebuild only the parts that support it, then repeat in the next view rather than tracing one projection literally. A design can look convincing in one drawing while its support logic collapses under rotation, foreshortening or contact. When it collapses, restore the load path, joint logic or mass relation that failed (the part that carries weight, the joint that has to bend, the mass that has to read as heavy) and compress or exaggerate something that does not carry the pose; if no view holds, change the structure or author a bounded view-specific cheat, as above.

## Check whether form and behaviour agree

Compare what the depicted form implies with how it actually moves. A heavy blocky body, delicate elastic form, mechanical joint system or floating ethereal character creates different expectations about acceleration, deformation and response.

When form and behaviour conflict unintentionally, test changes to motion and stylisation separately while holding the other appearance cues stable. Choose the combination that preserves the intended character rather than assuming more physical realism is automatically better.
## Use gaze as a directed performance action

Give gaze a target and a reason. Coordinate eye/head/body orientation with the audience's opportunity to follow the look and the event at the destination. Across cuts, verify the eyeline still points to the intended screen-space/world-space relation.

Direct address is a distinct choice. If the character is meant to address the viewer, place the eye line relative to the actual camera/lens and framing; near-lens gaze can read as accidental avoidance. If the character addresses another in-world subject, preserve that target rather than drifting toward the camera.

## Create apparent agency through response, not random motion

For characters, mascots and animate objects, self-directed agency can be suggested by changes in speed, direction and response to events. Compare the motion with a passive version. Agency becomes readable when movement appears contingent on what the character notices, chooses or resists, not merely because the path is irregular.

Match the degree of apparent intention to the concept. A branded symbol may need only a slight anticipatory response; a speaking character may need explicit gaze, decision and follow-through. Too much autonomous motion can contradict the intended role.

## Translate internal state into observable behaviour

Choose posture, gaze, gesture, facial change, contact or environmental interaction that the camera can actually reveal. Test the intended emotional shift from the performed image, not from the animator's knowledge of the backstory.

Shot distance changes which channels can carry emotion. In a wide shot, posture, spacing and direction may dominate; in a close-up, eye, mouth and small timing changes become available. Restraint is often more specific than adding a generic emotion pose. If the shift does not read from the performed image, move it into a channel the shot distance makes available (posture, spacing or direction in a wide shot; the eyes, mouth or a small timing change in a close-up) or change the framing, then test again with someone who does not know the backstory.

## Act out mechanics before abstracting them

When load, effort, resistance or a physical metaphor is uncertain, perform or record the action. Observe support, breath, preparation, force path, recoil and recovery. Use the observation as evidence about mechanics, then decide deliberately what to exaggerate, compress or contradict for the fictional body.

Reference is not a tracing obligation. Preserve the useful cause and timing relationship, then restage it for the character's proportions, personality, camera and world rules. The failure signature is an acted take that has lost its mechanics: the restaged movement has no preparation, force path or recovery (a lift with no breath or effort, a push the body does not lean into), or it reads as a traced copy that does not fit the character. To check, play the animation beside the acted clip and compare the order of effort (preparation, force path, recoil, recovery): each stage seen in the observation should still be there unless you removed it on purpose.

## Additional completion checks

- [ ] Static design information has been converted into action, contact, deformation and view requirements.
- [ ] The body/prop has been stressed through the actual performance tasks it must support.
- [ ] Stylisation preserves the structural relationships needed for weight and articulation.
- [ ] Form and motion communicate a compatible material/behaviour model unless the contradiction is intentional.
- [ ] Gaze has a target and survives the relevant cuts or camera relation.
- [ ] Apparent agency comes from contingent response, not arbitrary noise.
- [ ] Emotional state is readable in the channels available at the shot scale.
- [ ] Acted reference has been interpreted rather than copied literally.
## Preserve character-design identity under motion

When adapting an existing character, world or brand figure, identify the relationships that make it recognisable before preserving literal surface detail. Test mass ratios, silhouette gaps, characteristic asymmetry, motif placement and motion behaviour through the required poses. Inherited weaknesses are not automatically identity.

For a character family or crowd, compare distributions of proportion, centre of gravity, dominant axes, symmetry and motif density. Keep enough common structure for family recognition while varying members so neighbouring silhouettes do not collapse into one repeated template. Test it with colour, labels and surface detail removed: show the flat silhouettes at scene scale to viewers who have not seen the designs and ask them to sort the figures by family and tell members apart. A figure sorted into the wrong family means weak shared structure or overlapping proportions, members that cannot be told apart mean too little variation, and one motif that decides every sort is overdominant, so share it more evenly or reduce it.

Make detail inherit a parent mass, construction line or performance function. If removing fine texture makes the form unreadable, add a meaningful middle-scale structure before restoring ornament. During motion, protect the gaps and structural divisions that carry articulation or recognition.

## Check learned gesture and cultural meaning

A pose, gaze, hand sign, proximity or direction can carry culturally learned meaning that is not explained by mechanics alone. When the performance relies on such a cue, test the intended interpretation with relevant audience context rather than assuming a universal emotional or symbolic reading.

Separate perceptual structure from learned meaning. A silhouette may be mechanically clear while the gesture communicates the wrong social relation. Change the cue, staging or context when the learned interpretation conflicts with the intended action.
## Stage ensembles and exploratory tableaux

When several characters perform in one field without a compulsory cut sequence, give each local action a clear read while controlling phase, spacing and salience across the whole scene. Do not make every character peak simultaneously.

Use repeated action classes for background populations, vary timing and silhouette within them, and protect the focal subject from constantly similar neighbouring motion. Review both the whole field and individual loops so roaming attention finds coherent activity without losing the intended hierarchy.
## Constrain procedural character variation by performance

When form or crowd variation is generated procedurally, keep the rules aware of articulation, face, ground contact, deformation zones and performance role. A valid random transform that closes an elbow gap, moves a handhold, hides the face or breaks the support base is not a usable character variant.

Generate variation hierarchically from stable identity rules, then stress representative variants through required poses and contacts. Preserve local hand-authored overrides for focal characters or performance-critical regions instead of forcing every asset through one procedural rule.
## Keep motivated exceptions distinct from the baseline performance language

When a character temporarily departs from an established pose, timing or movement vocabulary, state what causes the departure and whether it is an accent or a lasting state change. Place the exception beside the normal behaviour and test the transition both ways. If the audience loses identity or orientation, strengthen the shared carrier instead of making the exception more spectacular.

A useful exception reveals a change in situation, effort, emotion or control. An unmotivated exception simply teaches the viewer that the performance rules are unreliable.

## Research the real subject for performable behaviour

When portraying an existing person, animal, machine, craft or organisation, study its own characteristic actions, language, constraints, rhythms and interactions before inventing generic motion. Choose observations that can become performance: how it starts, stops, carries load, attends, repeats, fails, recovers or relates to other actors.

Separate observed behaviour from the fictional interpretation you build from it. The goal is not documentary copying, but a more specific performance vocabulary than category stereotypes can provide.

## Preserve action geography across camera changes

Establish the action axis, screen direction and eyeline relationship for important interactions. Across cuts or camera crossings, preserve those relations unless the shot deliberately re-establishes them. A correct body pose can still communicate the wrong target or direction if the camera changes the viewer's inferred geography.

When crossing the axis is necessary, use movement, a neutral/re-establishing view, a clear spatial landmark or another readable cue so the audience understands the new orientation before a consequential action depends on it.

## Explore alternatives by changing the performance mechanism

When the performance direction is still open, make alternatives that differ in a consequential axis: objective, pose strategy, camera relation, contact solution, timing rhythm, degree of physicality, facial/body balance or response to the environment. Hold enough context fixed to understand what changed.

Use cheap blocking first, then carry promising alternatives through the difficult action, camera and delivery condition. A different expression on the same staging is not automatically a different performance solution. Once a direction is chosen, run its hardest action (the tightest contact, fastest move or closest face) as a short test through the real downstream treatment (material, light, effects, comp and output sampling), or a stand-in with the same mattes, blur and edge treatment, before polishing the rest; if the test loses a contact, face or gap that the blocking showed, change the pose or staging now. The developing-looks Skill owns the material and light stages of that test.

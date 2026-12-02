# Hierarchy, grouping and figure-ground

> **Load when:** deciding what the viewer reads first, second and last in a frame; correcting an element that competes with the focus; making elements read as a group (or not); checking which shape owns a boundary during a transition; finding detail that fights the focal read.

## Contents
- Test the structure before finishing
- Competition: reduce the rival before boosting the focus
- Grouping cues in motion
- Figure, ground and boundary ownership
- Boundaries that touch
- Edge density and detail
- Rules borrowed from neighbouring decisions
- Failure signatures
- Completion checks

## Test the structure before finishing

Low-level contrast, brightness and movement attract the eye, but attraction is not communication: define the semantic anchor first, then let contrast and timing reinforce it. Run the cheap structural tests while a frame is still flat.

1. **Thumbnail**: reduce to the smallest delivery size. Does the hierarchy survive?
2. **Blur**: blur until detail disappears. Are the value masses and the focal relation still clear?
3. **Silhouette and value groups**: reduce to flat black and white, then to three or four value groups. Does figure-ground hold, and is the focus a distinct mass?
4. **One-second recall**: show the frame for a second, hide it, and ask what was remembered. If it is not the intended anchor, look for competing meaning, concentrated contrast, central bias, a face or text elsewhere, movement left over from the previous frame, or a sound cue.

`python scripts/review_sheets.py thumbs frame.png --out-dir thumbs --size 96x54 --blur 0.02 --groups 4` makes one sheet with the delivery-size thumbnail, the blur, the greyscale, the value groups, a silhouette (`--silhouette-threshold`) and an edge map. The value groups are the luminance ranges with the least spread inside each, so a flat background stays one group and the figures' tones still separate; judge the sheet, since the percentages only say how much of the frame each group holds. For recall tests use the same viewer instructions every time; the method compares versions within a project and does not measure comprehension.

When the intended order is known, state it and observe a brief first read: list the order you intend, show the frame briefly to an unfamiliar viewer, isolate the competing saliency cues, and retest only the smallest correction. Saliency is not comprehension; a viewer can fixate the loudest thing and still understand the message.

## Competition: reduce the rival before boosting the focus

Making the intended cue larger often makes the frame worse. Correct competition relationally:

1. Measure it. `python scripts/layout_audit.py weights --scene scene.json --t 2.4 --intended title,hero,badge --focal title` scores each element's visual weight from size, contrast with the background, saturation, speed and any authored weight, ranks them against your intended order and names competitors above 80 per cent of the focal weight (`--threshold` changes that).
2. Reduce the competitor first. The report lists the levers that would bring it to 60 per cent of the focal weight (its area, contrast, saturation or motion) and what boosting the focus instead would cost, which is usually the larger change.
3. Compare size, contrast, colour, isolation and timing as separate levers, and keep supporting information legible and accessible while it is quietened.
4. Check it over the sequence, not on one frame. The weight model is an explicit proxy for finding contests; the recall test is the judgement.

## Grouping cues in motion

Motion adds grouping cues to proximity and similarity: simultaneous entry or exit, matched speed or direction, shared easing, a common transformation origin, a repeated offset, a shared mask or container, persistence across cuts. A group can be scattered in space and unified in time; adjacent elements with different behaviour read as unrelated. Decide the intended groups and give each the same cues; where groups must be told apart, change at least one cue (offset them, ease them differently, move them in different directions).

`python scripts/track_timeline.py groups events.json` reads events with a `group`, optional `ease`, `speed`, `direction` and `origin`, and reports per group the onset spread, duration spread, mixed easings and direction spread (splits are flagged), and pairs of groups whose cues are so alike they will merge (`--onset-tol`, `--duration-tol`, `--direction-tol`, `--speed-tol` set the tolerances). A regular stagger is not a split: the group reads as one wave.

## Figure, ground and boundary ownership

The viewer must settle what is figure, what is ground and where the boundary lies, through value, edge, overlap, scale, enclosure, texture and movement. In motion the roles can reverse: a field becomes a mask, a letter becomes a window, negative space becomes the subject. Decide whether a reversal is intended.

1. Pause at transition midpoints. If ownership is ambiguous, say whether the ambiguity is meaningful or accidental.
2. For a shape growing to fill a container, measure the exchange: `python scripts/svg_path_morph.py check --source d:... --target d:... --container 0,0,200,200 --frames 20` reports the share of the container the shape covers per frame, when it crosses half, and the frames where it holds 40 to 60 per cent. A long ambiguous band is a decision to make: speed through it, hold it, or mask it. The share is a proxy for ownership, not a perception measure.
3. Where a figure's contour bounds layered imagery or painted abstraction, tune how much of the inner image may be obscured and test recognition over the actual reveal, not on the still.

## Boundaries that touch

Locate boundaries that touch or align during motion and separate the intended from the accidental: a deliberate connection, a clear depth overlap, an ambiguous contact. `python scripts/layout_audit.py contact --scene scene.json --joins joins.json --gap 3` samples the scene over time and reports pairs whose outlines overlap or come within the tolerance, marking the ones with similar fill (`--colour-distance`) as ambiguous. Tangencies without contact read as accidents; overlap with clearly different fills is a depth relation. `--no-overlap` treats any overlap as a finding, which suits a layout where a leaving element must clear before an arriving one enters. Fix ambiguity by changing pose, camera, separation or contour, not by sharpening.

## Edge density and detail

Busy detail competes with the focus. `python scripts/layout_audit.py edges --image frame.png --focus 96,110,736,220 --target 320x180` takes the Sobel edge magnitude, finds the clusters above the 90th percentile of block energy, and compares the share inside the focal region with its area; `--target` downscales to the delivery size first so detail that vanishes is not counted. Thin, soften, group or demote clusters outside the focus, and re-measure at the delivered size.

## Rules borrowed from neighbouring decisions

- **Silhouettes of subjects and props**: flatten them to solid shapes and compare pose, gaps and overlap across the states and camera views that matter; identity and action failures show up before any detail.
- **Simplification by role**: simplify according to focal role, depth and behaviour, keeping the form and material cues that make the reduction convincing; indiscriminate detail removal produces flatness.
- **Boundary classes**: classify visible boundaries by what they communicate (silhouette, turning form, contact, material, depth, graphic action), assign clarity, continuity and contrast by role, and remove strong boundaries that compete without adding information. Compare neighbouring materials on value, hue, roughness, edges and texture, and adjust only the conflicting channel.
- **Value and mass**: build a composition from binary masses to grouped values to type to colour and advance only when the read survives the simplification. Strip a design to its few dominant masses and essential gaps and compare weight, overlap, axis and identity in several views and an action pose. Allocate a dominant family of forms, subordinate forms that support it and one scarce contrasting form for focus. Draw the principal force, base, gesture, gaze and counterbalancing axes and subordinate competing points. Make each detail inherit a parent mass, subdivision or flow, or justify it as counterpoint. If removing fine texture leaves an unexplained mass, add meaningful intermediate divisions before restoring finish.
- **Background classes**: build a small number of background silhouette and movement classes, vary spacing and rhythm within them, and stop the focal subject being surrounded by similar flankers.
- **Depth of focus**: put focus on the story target and inspect the transition through neighbouring depths; broaden or redirect it when essential action, text or boundaries vanish or shimmer.
- **Feature search**: assign visual features to the distinctions the viewer must detect, test whether irrelevant variation in another channel interferes, tell reinforcing one meaning through several cues from encoding independent quantities, and test conjunctions as well as single-feature pop-out.
- **Perceived quality**: diagnose it along simplicity, variety, colour treatment and execution quality, not as one attractiveness score, then correct the weakest of the four and compare again rather than polishing everything at once.
- **Eye tracking**: when real gaze data exist, define the task and areas of interest, check the tracking quality, compare the intended and observed sequence, time to the relevant fixation and dwell, and read the gaze beside comprehension and action. Gaze alone does not show understanding.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Frame feels busy | several primary contrasts, weak grouping, edge density everywhere | blur and weights test, cluster, demote, create a quiet field |
| Focal point shifts accidentally | competing motion or meaning | stage entries, reduce secondary change, measure with `allocate` |
| Elements that should belong look unrelated | different timing and easing | give one group the same cues; check with `groups` |
| Adjacent elements look like one | same cues | change onset, ease or direction |
| Transition midpoint is confusing | ownership exchange unresolved | measure the share, hold, speed through or mask |
| Polished but weak composition | finish began before structure | rebuild in flat masses; static-frame gate |

## Completion checks

- [ ] Thumbnail, blur and silhouette tests were run before finish, and a recall test on the frames that matter.
- [ ] Competitors were reduced before the focus was raised, and the result checked over time.
- [ ] Intended groups share cues; separate groups differ in at least one.
- [ ] Ownership at every transition midpoint is either clear or deliberately ambiguous.
- [ ] No unintended tangency or similar-fill contact remains, and detail clusters outside the focus were addressed at delivery size.

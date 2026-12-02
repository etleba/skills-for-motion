# Silhouette Hierarchy

> **Load when:** the outer read of a character, prop, place or shot has to be protected across pose, size, overlap, blur and camera; gaps and negative space must survive motion; forms touch or merge; or a subject mask has to be extracted and compared.

## Contents
- Design the outer read first
- Tests and what they show
- Extract and measure silhouettes
- Follow the silhouette through time
- Protect the negative space
- Contacts, tangents and cut-outs
- Separation, effects and crops
- Environments
- Failure signatures
- Completion checks

## Design the outer read first

Establish the primary mass, the secondary appendages, the focal direction and the negative spaces before any internal detail. At the intended viewing size the hierarchy should read from silhouette and value masses alone. Use asymmetry and directional weight on purpose. If the outer read fails, adding detail, outlines or colour treats a symptom: change the pose, the staging, the camera or the form (`form-refinement.md`).

## Tests and what they show

| Test | How | What it exposes |
|---|---|---|
| Black shape | fill solid black on white, then invert | pose, contact, merged limbs, lost gaps. A failure is a structural warning, not proof the final art cannot work |
| Two and three values | add one or two internal groups for face, hands, costume or light | whether value can carry information without contour overload |
| One-second recall | show a pose or shot briefly and ask what action or subject was seen | action that reads late; use it comparatively, not as a threshold |
| Peripheral glance | view off-centre or small | crowding and focal competition |
| Crop resilience | 16:9, 9:16, square and safe-area variants | gaps or hierarchy that collapse when cropped; re-stage instead of cropping |
| Reduced reading | low contrast, colour-vision simulation (`value_structure.py ladder` on a frame of the pose), small screen, reduced acuity | a silhouette or value hierarchy that relies on hue alone |

Neither a silhouette nor a blur proves personality, internal balance or meaning; a pose that reads as a blob in black may still work when the internal values return, and a clean silhouette can hide a confusing performance.

## Extract and measure silhouettes

`scripts/silhouette_lab.py extract a.png b.png --outdir sil/ --sheet sheet.png` finds the subject in each image, writes a solid black-on-white silhouette and measures it: area, bounding box, centroid, extent, solidity (area over the convex hull), enclosed holes, principal axis, mirror symmetry and an eight-band width profile. `--mode` chooses how the subject is found: `alpha`, `background` (distance from the border colour, mapped through a soft `--ramp`; the default when there is no alpha), `threshold` (luminance, with `--invert` for light subjects on dark), or `auto`. `--fill-holes` fills tiny enclosed gaps (a cursor, text, a highlight close to the ground colour) so they are not counted as negative space; `--keep all` keeps detached pieces.

Recovering a mask from a raster asset is a judgement. Choose the region and ramp, inspect the bounds and the share of partly covered pixels (the report warns above 3 percent), check fine and translucent edges over contrasting backgrounds, and prefer an existing alpha channel or vector source where one exists. A background-distance mask fails when the subject has areas close to the ground colour; the report's hole count then describes the mask, not the design. The report also warns when the silhouette runs into the frame edge (an amputated outline misreports mass) and when it has several components.

## Follow the silhouette through time

Check transition silhouettes, not only the keys. Large deformation, rotation, foreshortening, blur and camera change can destroy the hierarchy for a few frames. Plan anticipation, contact and reveal poses around the clearest read, order a **pose ladder** (neutral, broad action, compressed, stretched, contact, emotional) by clarity and performance before rig or animation effort is spent, and watch a monochrome edit of the whole sequence for hierarchy changes, closed gaps, blur and effects that merge masses or let a foreground shape take over.

`scripts/silhouette_lab.py sequence frames/` reports, for each frame, area, centroid, solidity, holes and components, and against the previous frame the area ratio, centroid shift (as a share of the previous bounding-box diagonal), centroid-aligned overlap, closed gaps and merges or splits. Thresholds are `--max-area-ratio`, `--max-shift` and `--min-iou`. `--contours spec.json` reads authored polygons (`{"frames":[{"t":0,"points":[[x,y],...]}]}`) and reports area, centroid, area ratio and centroid shift without an image. Where blur erases a pose, preserve the key pose, reduce the blur or use a graphic smear.

## Protect the negative space

Classify every void:

- **identity gap:** essential to recognising the form;
- **articulation gap:** allows movement and separation of parts;
- **hierarchy gap:** isolates a focal detail;
- **environmental gap:** creates a path, courtyard or frame;
- **incidental gap:** may close without loss.

Protect identity and articulation gaps through pose, contact and camera changes, and track them through an animation test; do not open every overlap, because indiscriminate openness flattens the form. If a protected gap closes, design a cheat or an alternate pose.

`scripts/silhouette_lab.py gaps frames/ --protect arm=REGION --scales 1,0.5,0.25 --hull-overlay bays.png` measures enclosed holes and open **bays** (the area a convex hull would bridge) in every frame and at each reduced size. A `--protect` region that is not at least `--min-open` (0.3) open in any frame or at any size fails the report. Without protected regions it warns when gaps close between frames or vanish at the smaller sizes. The overlay draws holes in blue and bays in red; the report gives solidity and the hull-added fraction, which show how much a convex proxy, mask or exclusion zone would overstate the form. When the bays are a large share of the hull, do not use a convex proxy for collision, masking or an exclusion zone around the form: trace the real outline, or split the form into convex parts, so the bays stay open. Regions are in the pixels of the file you pass in.

## Contacts, tangents and cut-outs

- **Tangency audit.** Mark every place contours touch or align and classify each as an intended connection, a depth overlap or an accidental tangent. Correct accidental ones by pose, camera, spacing or contour, in that order. `silhouette_lab.py tangency a.png b.png --image composite.png` classifies two subjects as separate, tangent, depth overlap with enough value separation (`--value-delta`, 8 L* by default) or merged, with the contact length.
- **Flat cut-outs.** Flatten the subject and environment into independently movable cut-outs, move the subject through the planned staging and test where contours merge. `scripts/layer_block.py mergers` does this per frame for layered elements (`style-frames-as-temporal-hypotheses.md`).
- **Crowding, hiding or low separation.** When an important hand, face or prop is hard to identify, ask which it is: *occlusion* (physically hidden), *low separation* (value, colour, edge or depth cues too weak) or *crowding* (visible but confused by similar neighbours at the available size). Compare the target alone and among its real neighbours, at actual size, exposure and attention position. Crowding is not cured by sharpening; change spacing, flanker similarity, pose, camera or exposure.

## Separation, effects and crops

Establish separation through pose, background mass and value first, then assign key, fill, rim and atmosphere by narrative priority. Compare with the rim light removed: if the form falls apart, the structure depends on the rim and the pose or ground needs repair. A rim should support a sound silhouette and not outline every object alike. Define **exclusion zones** around faces, hands, contact points and identity gaps where particles, smoke or graphic lines are reduced or composited separately, and recheck the final composite for effects that erase the gap.

## Environments

Reduce a location to its skyline and major voids and identify the common masses, landmarks, paths and focal exceptions; test from the story cameras, not only from orthographic design views. A navigable place needs landmarks, circulation, camera zones, scale and modular density with lighting and continuity conditions, or the scenery is attractive but cannot be staged in.

## Failure signatures

| Signature | Likely cause | Correction |
|---|---|---|
| The black shape is a blob | closed gaps, weak mass hierarchy | open identity gaps, separate appendages |
| Clear alone, unclear in the shot | neighbours, background, crowding | restage, change spacing or value |
| Characters confuse | similar outer ratios and axes | change proportion, spread, negative-space pattern |
| Action reads late | weak anticipation or contact pose | exaggerate the gesture, hold the clearest pose |
| Hero silhouette fine, in-betweens merge | only keys reviewed | run `sequence`; adjust the in-between or add a smear |
| Outline added to fix a merger | staging problem | change pose, camera or spacing |
| A crowd merges | similar tight flankers | tier and diversify classes |
| Everything holds with rim light on | structure unresolved | repair pose and background, then re-add the rim |

## Completion checks

- [ ] Primary and secondary masses read at target size from the silhouette alone.
- [ ] Transition silhouettes were measured and reviewed, not only keys.
- [ ] Identity and articulation gaps are protected through frames and reduced sizes.
- [ ] Accidental tangents and mergers are corrected by staging, not outlines.
- [ ] Mask extraction was inspected over contrasting backgrounds; the source alpha or vector was preferred where it existed.

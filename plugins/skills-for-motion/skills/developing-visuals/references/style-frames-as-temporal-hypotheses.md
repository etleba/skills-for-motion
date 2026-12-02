# Style Frames as Temporal Hypotheses

> **Load when:** style frames or target images are being chosen, built, reviewed or handed on; a still has to become a motion plan; a frame set must cover other formats, languages or production routes.

## Contents
- What a style frame has to answer
- Choose the frame set
- Break the target into what binds it
- Annotate and block the implied motion
- Develop still and motion together
- Type in the frame
- Format, layout and space
- Route, medium and viewing conditions
- Failure signatures
- Completion checks

## What a style frame has to answer

A style frame looks static but implies a before and an after. A cropped object implies entry, a depth layer implies a camera move, directional type implies a transition, reserved negative space implies information or a future subject. Ask whether the image holds the **motion affordances** the sequence needs:

- separable depth planes;
- a credible origin and destination for the camera;
- elements that can enter, exit, reveal, rotate, transform or persist;
- a hierarchy that survives the intermediate states;
- enough negative space for overshoot, type and crop changes;
- a plausible transition mechanism into the next scene.

A frame that cannot answer these may still be fine key art or a mood image. It is not yet a production target. Hierarchy in the frame should also align perceptual emphasis with meaning: the brightest, sharpest or largest element should usually deserve the attention it attracts (`value-structure-and-read-order.md`).

## Choose the frame set

Treat the set as a **sample of the whole visual system**: adequate when it makes the important decisions and failure conditions inspectable. Pick the smallest set that covers materially different states.

| Frame class | Question it answers | Common error |
|---|---|---|
| Identity | what is the clearest expression of the direction? | the most spectacular but least typical image |
| Opening or entry | how is the viewer introduced to the system? | assuming the hero is also a good opener |
| Quiet | can it hold attention at low density? | filling silence because the frame looks empty in a deck |
| Peak | how does it behave at maximum intensity? | every element equally loud |
| Typography | does real copy integrate with image and hierarchy? | short placeholder copy |
| Transition | what visual logic connects states? | only settled compositions |
| Wide or environment | can the language organise space and scale? | close-up texture carrying the style |
| Close or material | does finish hold under scrutiny? | a hero crop that fails at other angles |
| Risk | does the hardest production condition work? | deferring it until after approval |
| Responsive | does the idea survive another aspect or platform? | cropping after lock |

Include minimal, maximal and missing-content cases for data-bound or user-supplied content, and harsh-output cases (heavy compression, a dark display). More frames are not more persuasive: redundant frames invite micro-comparison.

To choose frames from an existing sequence by measurement, `scripts/contact_sheet.py select` takes frames or a video (`--video clip.mp4 --every 1.0`, needs ffmpeg), keeps the first and last, and adds the quietest, densest, largest change (transition) and harshest tonal extreme, then fills the count with frames farthest from those chosen on tone, contrast, detail, colour and change. Each pick carries its reasons. Key states are not the temporal sample rate: judge timing in playback. Choose by class from the table when the sequence does not exist yet; use `select` when there is footage, an animatic or a block to sample, then check its picks against the classes, because a measurement cannot see a type or risk frame.

## Break the target into what binds it

A target image should represent a real production condition and expose enough structure to take apart. Label what is **binding**: framing, value structure, edge treatment, palette, material, detail, lens or effect behaviour. Pair the still with component studies and a breakdown, and, for title and motion work, with timed type and transition studies, because a finished still cannot prove transition logic, type behaviour or rhythm. Where there is no time for component studies, the minimum is a copy of the still with the binding qualities labelled and one reduced rebuild; where the still came from a generator or a paint-over, start with the layered-build audit below, because its components are not yet known.

**Layered-build audit.** Classify every visible component as source, generated asset, geometry, material, light, type, effect, grade or paint-over, with its resolution, rights, colour space and animation method. No critical feature may stay in an unknown-magic category at handoff, and receiving artists must not have to reverse-engineer the frame by eye. Rebuild a reduced version in the target production environment to prove it. When a flattened target has to become controllable production elements, record for each element the animation method, colour interpretation, resolution and camera coverage so hidden paint-over and uneditable generated features are found early.

## Annotate and block the implied motion

1. **Annotate.** Draw the camera path, subject paths, persistent elements, reveals, depth planes, masks, transition anchors and attention transfers over the still. Rule: every important movement should originate from a relationship already in the frame or from an explicit off-frame event. "Parallax", "push in" and "make it dynamic" are not plans.
   `scripts/layer_block.py annotate STILL --spec annotations.json --output overlay.png` draws them numbered and colour-coded, and reports what is undescribed: no camera or subject path, fewer than two separable depth planes, annotations outside the frame, fewer than two attention transfers (the first, second and third read need a cue each).
2. **Block.** Build a five-second flat-layer test before committing to finish: separable RGBA layers with keyframed position, scale, rotation and opacity, easing, and an optional camera move with per-layer parallax. `scripts/layer_block.py block --spec block.json --outdir frames/ --strip strip.png --gif block.gif` writes numbered frames, a contact strip, a GIF with exact frame timing (running centisecond rounding, so a 12 fps block still totals its intended length) and, with `--video`, an MP4 when ffmpeg is present (otherwise reported NOT RUN). Layers are resampled premultiplied, so soft edges do not darken. The contract is `assets/layer-block.schema.json`. A camera move with the same parallax on every layer is reported as a flat slide.
3. **Check mergers.** `scripts/layer_block.py mergers --spec block.json` classifies every frame between a subject layer and its neighbours as separate, tangent, depth overlap with enough value separation, or merged, and lists the frames to fix. Fix a merger by pose, staging, spacing or camera. An outline will not cure it.

Still, a block shows whether the composition can move and where it merges; it does not judge timing quality or finish. When the question is depth or camera and the still cannot be split into planes, block in grey geometry in the 3D application instead; when the question is the timing of cuts more than the layers, a drawn animatic answers it first.

## Develop still and motion together

Alternate story or motion boards with designed frames so that staging and the visual system revise one another before finish. After each block, return to the still and ask which of its strongest qualities disappear in the edit; then repair the still, not the block. Test the motion-to-still direction too: pick the frame where the block reads worst and design that frame on purpose.

## Type in the frame

Type is language, image, object and duration at once. Judge it through five roles: semantic (title, name, locator, statistic), graphic (anchor, texture, mask, counterweight), temporal (entrance, hold, transformation, exit), production (editable text, custom lettering, 3D object, baked image) and delivery (safe area, contrast, compression, localisation, subtitle coexistence). Compose image and type around the dominant event, not type on top of a finished image.

Test with **actual copy**, not placeholders: build a matrix of the shortest, median and longest realistic strings, upper and lower case, numerals, punctuation and translated samples, at target size and duration. The system must work for the worst realistic string without destroying the hierarchy. A weighted-word layout needs an explicit weight-to-size relationship, the drawn bounds of each shaped word measured with the delivered font (character counts mislead), candidate positions searched with overlaps and boundary violations rejected, and a report of any words omitted when the canvas cannot hold them.

## Format, layout and space

- **Aspect ratios.** Recompose focal hierarchy, type and spatial relationships for each materially different aspect and content density, holding identity relationships fixed and not coordinates. Crop variants must keep identity and any intended off-frame continuation (a shape that continues past the edge must read as deliberate), and be tested through motion and in the alternate formats.
- **Scaffold.** Define margins, modules, baselines, alignment families and spans, then decide whether the scaffold stays fixed, moves, deforms or changes state. A fixed scaffold under moving content is a design choice; a scaffold that moves must move for a reason.
- **Empty space.** Reserve empty regions for a stated job: isolation, a reading rest, an entry, a direction, a continuation, or an image made by absence. Space that is filled before it can serve a beat is lost.
- **Spacing vocabulary.** Derive distances from the content and type rhythm, giving different distances to internal padding, related items, components and larger regions. Compare linear, hybrid and geometric progressions, and keep explicit exceptions for optical alignment and grouping. Re-evaluate the relationships after the layout reflows.

## Route, medium and viewing conditions

- **Practical, simulated or hybrid.** Compare on the defining texture, control, variability, setup, cleanup, rendering and edit needs. Choose the route that preserves the defining imperfection while keeping the controls you need, and compare a practical plate, a digital approximation and a hybrid in the intended composite. Analogue texture added as a generic overlay at the end is the failure.
- **Missing material.** When the intended vocabulary has no usable source, capture controllable replacement plates and process them into that vocabulary.
- **Live-action or reference footage as the base.** Decide first which source facts survive and which are stylised. Establish joints, silhouettes, contact points, occlusion ownership and key contours; propagate or interpolate only as assistance, key topology and ownership changes by hand, and repair temporal chatter without sterilising the authored line. Composite over the target background and keep a reversible mapping back to the unpainted source.
- **Projection.** Choose perspective or orthographic from the intended depth and scale reading and relate filmback, field of view, framing and subject distance. Moving the camera, changing focal length and changing orthographic scale are different decisions with different consequences for depth and parallax.
- **Colour approval.** Approve colour relationships under a named working and viewing transform on a calibrated output. When a frame looks different on two screens, trace the mismatch through file interpretation and display before calling it taste.

## Failure signatures

| Signature | Likely cause | Correction |
|---|---|---|
| The frame works only when settled | no motion affordances | annotate, block, add depth planes or construction |
| The hero frame stands for the system | frame set is one class | add quiet, type, transition and risk frames |
| Placeholder type, real copy breaks it | no copy matrix | test shortest and longest strings |
| Every department reads the frame differently | binding relationships unlabelled | label binding qualities, add a breakdown, rebuild a reduced version |
| The block merges forms at the move | layers touch | run `mergers`, change pose or staging |
| Crops lose the idea | cropping after lock | recompose per aspect, test continuation through motion |

## Completion checks

- [ ] The frame answers the motion-affordance questions, or is labelled key art.
- [ ] The set includes the difficult classes (risk, type, transition, responsive).
- [ ] Binding qualities and the build of every critical component are recorded.
- [ ] A flat-layer block exists, with mergers checked and parallax set by depth.
- [ ] Type was tested with real, shortest and longest copy.
- [ ] Alternate formats were recomposed, not cropped, and tested in motion.

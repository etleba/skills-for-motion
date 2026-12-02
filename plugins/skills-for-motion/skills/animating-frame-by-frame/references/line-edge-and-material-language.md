# Line, Edge and Material Language

> **Load when:** deciding what the lines, edges, shading, texture and material marks of drawn or handmade frames are for and how they behave through time: line roles and weight, lost and broken contours, contact and rim cues, highlights and painted shadow, grain, weave and brush direction, imperfection, texture scale, or which layer should own a cue

## Give every boundary a job

Classify each visible boundary by what it tells the viewer: silhouette, a turn in the form, contact, a change of material, depth, or graphic action. Then set its clarity, continuity and contrast by that role, and take out any strong boundary that competes without adding information. A silhouette edge can stay firm and continuous; an internal turn can fade; a contact line can darken where the weight lands. Decide the rule once for the shot and apply it to every drawing, because an edge that changes its job between frames reads as flicker.

| Decision | Rule | Test |
|---|---|---|
| Line weight | choose one driver: physical scale, screen size, material, or focal importance; say how it responds when the object is near or far | close and far views, and a camera move, with each stroke still attached to the same part |
| Outline from the surface | derive colour, width or visibility from the surface and its light: heavier and darker in shadow and at contact, lighter and thinner on the lit side; keep a local override for an expressive exception | rotate the light or the view and watch the outline keep its logic |
| Thickening chosen strokes | widen only the strokes that need it (the silhouette, a focal contour) by dilating a mask of those strokes with a disc, not the whole drawing; dilation closes counters and small gaps, so check eyes, letters and holes | compare with the original at delivered size; `scan_cleanup.py lines --close` bridges gaps for paint regions, it does not thicken |
| Lost edge | let selected contours dissolve into the neighbouring value or a painterly mark while the edges that carry focus and the internal groups stay | the edge-present and edge-removed versions side by side, in context |
| Broken contour | tie gap size, orientation, density and spacing to brush direction, material clumps, the light and the focal role; leave enough aligned fragments for the eye to complete the line | at speed: breaks that crawl along the contour sparkle, so attach them to the form or redraw them on purpose each boil step |

## Where a cue should live

Decide which layer owns each cue before drawing it everywhere. In a purely drawn shot the owner is the drawing, the paint layer or the plate. In a hybrid with 3D or captured elements it can also be base geometry, displacement, the shader, an outline pass, light or the composite. Place a cue where it survives: critical structure such as a silhouette, a contact or a deformation belongs upstream, in the drawing or the model, and moves downstream only if the downstream treatment can preserve it. When an outline filter or a procedural line drops a contact or merges a silhouette, redraw or re-key that part rather than strengthening the filter. Replace small geometric detail (stitches, rivets, fine pattern) with drawn surface marks when the final viewing size and the animation control favour it, keeping the form-critical geometry; test the drawn detail in motion, since marks that do not travel with their surface swim.

Assign each mark to what it follows: form (hatching that wraps the volume and moves with it), light (a highlight or shadow that moves when the light does), object (a scratch or label that stays on its part) or camera (paper grain that stays on the frame). State the intensity and scale controls, and test the temporal behaviour: a mark assigned to the wrong carrier slides or crawls.

## Edges between things

- **Contact.** Reinforce intended contact with converging contours, a local occlusion or a contact shadow, and remove those cues where separation is the intent. Compare the drawings at the moment of contact and the moment of release; a shadow that arrives early reads as floating.
- **A boundary between materials** needs thickness, a bevel or seam, overlap, transmission and wear, not only a change of colour. Test it under raking light, which exposes the join. A paper edge needs the thickness and cast shadow of the actual paper at the shot's scale.
- **Rim and highlight marks** are selective, irregular graphic marks, not an outline of the lit side. Shape and colour them for the form, control their extent and breakup shot by shot, keep the primary mass intact, and compare with the unaccented drawing. Design a stylised highlight by its shape, colour, threshold, breakup and motion, and decide what to retain, simplify, paint or suppress so it keeps its relation to the form. Painted light that is tracked through a shot is covered in the rotoscope reference.
- **Brush-shaped shadow.** Give a light-responsive shadow a painted irregularity with a stated amount that can differ by shot or world; tie the irregularity to the light and the surface so it moves with them, unless the boil is meant to move it.

## Form, planes and detail

- **Turning planes.** Block the major planes of a form with flat values, turn it under broad and then grazing light, and tell arbitrary bumps (remove or simplify) from missing structural turns (strengthen). Draw the plane structure first and the surface marks after.
- **Detail inherits.** Each detail should inherit a parent mass, a subdivision, a flow or a rhythm, or be justified as a focal counterpoint. Move or remove details with neither. In motion, a detail that does not travel with its parent shows as swimming.
- **Stroke identity.** Keep a stroke the same stroke from drawing to drawing. Choose by what the stroke must do: follow a surface (it moves with the surface), break at a contour (it stops where the form turns away) or follow a rigged curve (it keeps one identity through a deformation). Popping and crawling appear where stroke assignment switches or where a stroke is not broken at an occlusion. Re-key the stroke, or break it at the occlusion, instead of smoothing it.

## Texture and imperfection

- **Orient the marks by their cause.** Grain, weave, scratches, brush marks and fibres follow manufacture, growth, flow and deformation. A texture applied as a fixed overlay while the subject moves shows as a shower-door effect; either draw it with the subject, or keep it fixed to the paper on purpose and leave it off the subject.
- **Texture in bands.** Separate texture into broad, intermediate and fine bands. Toggle each at the final size, viewing distance and cadence: the broad band sets the material, the intermediate band the scale, and the fine band is often invisible cost or shimmer, especially on ones. Keep what shows.
- **Find the smallest cue set.** To learn which cues carry a material, remove them one at a time and ask viewers to name the substance and its scale; include an equal-value greyscale variant to expose any dependence on colour. Restore the smallest combination that works under the intended light and motion.
- **Imperfection has a cause.** Locate each imperfection in construction, application, use, medium or capture (a brush streak that follows the stroke, graphite smudge where a hand rested, a fingerprint in clay, a seam) and put it where that cause would put it. Random noise laid over a clean drawing is not imperfection.
- **Bracket one parameter.** Hold the shot and viewing condition fixed and vary one parameter across a range (boil amplitude of 0.5, 1, 2, 4 px; grain scale; line weight) to find the useful range and the failure edge. Then retest the interactions. `line_boil.py make` and `measure` give the amplitude numbers for the boil cases; see the loops reference.

## Failure signatures

| Seen | Likely cause | First move |
|---|---|---|
| Lines look thick then thin through a move | weight driven by two rules | pick one driver; redraw outliers |
| Texture swims across a moving subject | overlay fixed to the frame | draw it with the subject or remove it from the subject |
| Broken contour sparkles | breaks not attached to the form | tie breaks to the surface or redraw them on a cadence |
| Contact looks like floating | contact cue arrives late or is missing | add the shadow or converging line at contact; compare at contact and release |
| A fine texture shimmers on ones | the fine band is below what cadence can carry | drop the fine band or hold it |
| A detail drifts off its part | detail not tied to a parent mass | redraw it from the parent |

## Completion checks

- Each boundary type has one rule and it holds in every drawing of the shot.
- The line weight rule was checked close, far and through a camera move.
- Texture bands and imperfections were toggled at final size and cadence, and each remaining one has a cause.
- Rim, highlight and shadow marks were compared against the unaccented drawing.
- The shot was watched at speed for swimming, crawling and popping.

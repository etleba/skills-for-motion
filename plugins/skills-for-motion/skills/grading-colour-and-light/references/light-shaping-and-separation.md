# Light Shaping and Separation

> **Load when:** light has to make a subject read: separating figure from ground, assigning key, fill, rim and atmosphere by story priority, finding out whether a look depends on one light, lighting to diagnose form and surface rather than to flatter, ordering edges by role and depth, reading contact and release, shaping rim light and stylised highlights, painting or drawing light and shade onto drawn and stylised characters, or timing light cues that move attention.

## Build separation from structure, then light it

Light cannot rescue a read that the pose, silhouette and values do not already carry; it can only strengthen or soften one. Work in this order:

1. **Reduce to values.** `scripts/colour_script.py thumbs --frames shot/ --every 12 --values 3 --out thumbs.png` lays each beat's middle frame beside its value groups (posterised Oklab lightness, with group boundaries shared by every beat so the beats compare) and a squinted version (blur sigma is the width divided by `--squint`). Squinting removes detail and leaves the masses. `one-value-dominates` (more than 80% of a frame in one group) means the hierarchy rests on texture. Repair focal, mass and depth separation here: put the subject against a contrasting value mass, change the pose until the silhouette reads, simplify the background's values.
2. **Build up in stages.** Two flat values (subject and ground), then grouped values, then the real type and graphics, then colour, then finish. Advance a stage only when the intended read survives at the stage before; when a glow, a blur or a rim starts doing the job of hierarchy, go back a stage.
3. **Assign the lights by narrative priority.** Key for form and the main read; fill for the level of the shadows (the key-to-fill ratio sets the mood); rim or back light for separation where value cannot do it; practicals and atmosphere for depth and place. Give the most separation to what the story needs seen, less to the rest; lighting every contour equally flattens priority.
4. **Find out what the read depends on.** Keep light passes separate and run `scripts/light_pass_mix.py variants --pass key=key.hdr --pass fill=fill.hdr --pass rim=rim.hdr --mask subject.png --out variants.png`. The sheet shows the full mix, each pass removed and each pass alone, all at one exposure (no auto-exposure hides a missing light); `--variant` asks for others, such as `-rim,-fill` or `key+fill`. `separation_kept` under 0.6 when a pass is removed is `depends-on-pass`: the subject keeps less than 60% of its separation without that light. That is acceptable when the light is part of the design and will always be there; otherwise it is a staging problem lit over, and it returns the moment the light moves.
5. **Measure the boundary.** `separation --input frame.png --mask subject.png` compares a band just inside the mask edge with a band just outside it in Oklab, overall and in angular sectors, because an overall mean hides a local merge. `weak-separation` and `local-merge` (with the angle where it merges, 0 degrees to the right, 90 down) use `--min-separation` (0.08 Oklab distance) as a review level. Check the frames where the subject crosses a similar background, not one hero frame.
6. **Quiet the competitor first.** When something else pulls the eye (a bright texture, a busy background, a second moving highlight), reduce its contrast, chroma, size, isolation or motion before raising the focal cue; raising the hero further often makes the frame louder without changing the order. Recheck through the sequence, and keep supporting information readable.

`mix` builds the lit frame from the same passes: `--gain name=stops`, `--tint name=#hex`, `name=3200K` (Planckian) or `name=D5600K` (daylight), one `--exposure`, a `--view` transform for the PNG (filmic by default; `.hdr` and `.npy` outputs stay scene-linear), and each pass's share of the light overall, on the subject and on the background.

## Light to diagnose, separately from lighting to present

A beauty rig flatters; a diagnostic rig exposes. Approval needs both, and they must not be one rig. The diagnostic suite, each kept at the same camera, exposure, output transform and reference objects:

| Rig | Reveals |
|---|---|
| broad | value and roughness separation without harsh contrast |
| hard grazing, from the side and from above | normal and displacement scale, highlight break-up, edge quality, missing or arbitrary turns of form |
| reflection-rich | metals, coatings, anisotropy |
| low-key | shadow behaviour, separation in the dark, noise |
| high-key | highlight clipping, pale materials, translucency |
| the intended shot rig | the narrative use |

`light_pass_mix.py relight --normals normals.png --out-dir relit/` renders a normal map (with `--albedo` and `--mask` when given; a neutral `--grey` albedo otherwise, to judge form rather than colour) under every rig in the suite at one fixed exposure, with grey and chrome reference balls in each, and a contact sheet (`--green down` for normal maps whose green channel points down). `--intended rig.json` adds the shot's own rig; `--rig` takes one preset or a JSON file (`assets/script-specs.json` has one: directional lights by azimuth, elevation, softness, intensity and colour, a sky-and-ground hemisphere, and a surface roughness and Fresnel). `form_signal` measures how much the shading varies across the surface; `flat-under` names rigs under which the form barely reads, a warning that the design relies on one light direction. Render a wedge only when it answers a named question.

A shader ball and the production geometry have different jobs. The ball tests the material under known conditions; the production asset tests folds, thin zones, concavities and silhouette in the views the shot uses. Run both normal passes through the same rigs: when the ball looks right and the asset does not, the fault is in the geometry, its mapping or the setup, not the material.

Form under light:

- **Turning planes.** `planes --normals normals.png --planes 8 --out planes.png` groups the surface into its major planes and paints each flat, reporting `fragment_fraction`: the share of the surface in pieces too small to read as structure (`noisy-planes`). Simplify bumps that do not belong to the structure, or strengthen the turns that do, then look again under grazing light from several directions.
- **Surface transitions.** Classify each significant transition as broad, compressed, sharp, discontinuous, pinched, blended or overlapping, and redistribute them so the highlights describe the construction and the scale. A form smoothed everywhere reads inflated as the light moves across it; a form faceted everywhere reads hard; a mix placed by construction reads as built.

## Order edges by role and by depth

Every visible boundary says something: a silhouette, a turning form, a contact, a change of material, a step in depth or a graphic action. Give each the clarity, continuity and contrast its role needs, and remove strong edges that compete without adding information.

- **Lose edges on purpose.** Let selected contours dissolve into neighbouring values or painterly marks where value, temperature and context keep the shape recognisable, and keep the edges and internal groups that focus and identity depend on. Compare the edge-present and edge-removed versions in context and in motion; decide where the lost edge must come back (as the subject turns into the light, at its key pose).
- **Recede with depth.** Through haze and atmosphere, edge contrast, crispness and chroma fall with distance. `light_pass_mix.py depth-edges --input frame.png --depth depth.npy --layers 4` (larger depth is farther unless `--near-is-high`) reports, per depth layer from near to far, edge contrast, edge crispness, mean lightness and chroma, and flags `recession-break-edge-contrast`, `-edge-crispness` or `-mean-chroma` where a farther layer outdoes a nearer one. Keep a break only when it is a deliberate focal or landmark exception, and measure again after the grade, which changes all three. Otherwise lower the farther layer's edge contrast and chroma, soften its edges or add atmosphere between the layers, then measure again. Without a depth pass, crop the layers side by side in greyscale and compare them by eye; the script only makes that comparison repeatable.
- **Focus on the story.** Set focus on the story's target and inspect the transition through neighbouring depths as the focus or the subject moves. When essential action, text or a needed edge vanishes or glitters in the defocus, widen the depth of field, rack at a different moment or move the element.
- **Quieten background texture selectively.** Busy texture behind the action can be flattened into painterly patches by an edge-keeping filter (Kuwahara and its variants) applied only to background or distant regions, instead of a global blur that also softens shapes the read needs. Compare shape, depth and motion with the unfiltered frames: these filters can shimmer from frame to frame on moving or noisy backgrounds, so judge them at speed.
- **Let lines respond to light.** A constant black outline detaches a figure from its light. Derive outline colour, width or visibility from the surface under it and the light on it (thinner or lighter on the lit side, darker or warmer in shadow, absent where the shape is already clear), keep local overrides for expressive exceptions, and test with the light rotating and the view changing.

## Read contact and release

Contact reads through a small set of cues: a contact shadow tight under the touching point, local occlusion in the crease, and contours that converge at the touch. Strengthen them where weight must read (feet, hands, props, objects set down); remove them where the object should float or the separation is the point. Judge them on the contact and release frames themselves; a middle frame says nothing about either.

`light_pass_mix.py contact --frames frames/ --masks masks/ --contact 12,13 --release 20` compares, for every frame, the ground just beside the lower quarter of the object's mask with a ring farther out, and reports the darkening there. `contact-without-shadow` (a declared contact frame darkens less than `--min-darkening`, 0.1) and `release-still-shadowed` (a released frame still darkens, which reads as touching) are the two failures; `--radius` sets the ring in pixels. The shadow must arrive on the contact frame, not one late, and leave on the release.

## Shape rim light: physical rim or graphic marks

A physically lit rim follows a back light around every edge it reaches, which reads as a halo and flattens priority. A painterly rim is a set of irregular marks placed where separation is needed, with the primary mass left readable.

`light_pass_mix.py rim-marks --input beauty.hdr --mask subject.png --out marks.png --composite comp.png` turns the subject's lit edge band (or a dedicated rim pass given as `--input` without a mask) into marks:

| Option | Controls |
|---|---|
| `--coverage` (0.4) | the share of the rim kept as marks |
| `--rim-floor` (0.25) | rim strength below which there is no rim to break up |
| `--breakup` (12 px) | the size of the gaps and marks |
| `--irregularity` (0.6), `--softness` (0.05) | how ragged the marks are, and how soft their edges |
| `--colour`, `--intensity` | the mark's light (hex or kelvin), separate from the key |
| `--motion track`, `boil` (with `--boil-every`), `screen` | for `--frames` with `--masks`: marks follow the subject's mask centre, re-seed every few frames as hand-made boil, or stay fixed in the frame (they swim) |

It writes the marks as RGBA, the frame with the marks added, and a pair with the unaccented frame beside it: compare the two. `coverage-missed` means the rim band is too small or too uniform for the target. `marks-swim` (while tracking, more than half the marks change between frames) means the subject is turning, so the break-up must be attached to the surface upstream (texture coordinates) rather than to the frame.

Design stylised highlights the same way: choose their shape (a graphic shape or a physical lobe), colour (tinted by the light, warmer or cooler than the key), threshold (where they appear at all), break-up and motion (sliding with the light, snapping between positions, or holding), and what to keep, simplify, paint over or suppress. A highlight must keep its relation to form and light; one that slides independently of both reads as a sticker.

## Paint and draw light on drawn and stylised characters

When the light is authored rather than rendered, the same rules hold: one stated light direction and temperature per shot, shapes that describe form rather than outline, and marks attached to the surface through the motion.

- **Painted light shapes on drawn animation.** Paint key, bounce, ambient, occlusion and rim shapes as separate layers for each drawing, from the shot's light direction. Track or interpolate them between keys as an aid, and key them again wherever the drawing's structure changes (a turn, a hand crossing the body); interpolation across a change of structure slides light over the wrong form. Keep the volume the drawing intends, and keep agreement with the background painting: same direction, same temperature, shadows of the same density.
- **Inked shade.** Build shadow from deliberate solid dark masses first, then tapered line groups that vary in width, spacing, length and direction to follow the turning form and the material. Keep irregular clusters of marks for texture that has a purpose. Inspect the tonal gradient at final size, where line groups merge into tone, and how the marks attach from frame to frame, where they can crawl.
- **Hatching driven by flow and light.** In compositing, take hatch orientation from an authored flow field on the surface and hatch density or weight from the light (a lighting pass, or the angle between surface and light), so hatching follows the form and changes as the light does. Test with the light moving: hatching that keeps its density while the light changes reads as a pattern printed on the object.
- **Brush-shaped shadows.** Shape shadow terminators and cast shadows with a brush response, with one control for how irregular they are per world or shot, so moving shadows join the hand-made look instead of leaving the brush only on the contours. The shadow must still move with its light; the brush pattern stays attached to the surface or the world.
- **Brush-shaped normals and reflections.** Orient stamps along the surface flow so normals or reflections respond as strokes, scaled by camera distance and by focal importance (finer or fewer strokes as the style demands). The strokes belong to the surface's lighting; a brush texture laid over the finished frame does not respond to light at all.
- **Ethereal volumetric characters.** For ghosts, smoke figures and other soft volumes, soften the surface-normal structure away from the expressive regions (face, hands) so the body reads as volume, and add selected silhouette lines, dependent on the camera, where a hand or a feature would otherwise dissolve. Check that face, hands and pose read at playback speed from the shot's actual camera positions.

## Time light changes as cues

A change of light moves attention: a key rising as a character turns, a practical switched on, a sweep across the set. `scripts/colour_light_builder.py light-cues --input cues.json --fps 24 --strip light.png --output track.json` expands timed cues (time, intensity or stops, colour as hex or kelvin, rise, hold, fall and easing) into a keyframe track; overlapping cues combine by `--combine max` or by `sum` above the base level instead of fighting over keys, and eased segments are keyed densely so a consumer that interpolates linearly keeps the shape. `--fps` also samples every frame (intensity, linear RGB, display hex) and `--strip` draws the track as a colour strip to look at beside the animatic.

Stage the light change against the action as deliberately as any other change: before it (anticipation), with it, or after it (consequence). A fast, large change of light over a big area is also a luminance step: screen it with `scripts/luminance_flicker.py` as `references/contrast-luminance-and-flicker.md` describes.

## Failure modes to catch

- Lighting used to hide a weak pose, silhouette or value structure that fails again when the light moves.
- A read that collapses when the rim or a finishing light is removed, without anyone having chosen to depend on it.
- One rig used both to diagnose and to present, so nothing is exposed.
- A shader ball approved while the asset fails in its real views.
- Every edge equally sharp, or far layers crisper and more saturated than near ones without a reason.
- Contact cues late, missing, or still present after release.
- A uniform rim halo, or rim marks and highlights that swim over a turning subject.
- Painted light, hatching or brush shadows that ignore the light direction or crawl across the surface.

## Completion checks

- [ ] Separation was built in values first, then lit by priority, and measured at the boundary through the shot.
- [ ] The variants sheet shows which lights the read depends on, and each dependence is deliberate.
- [ ] Form and material were judged under the diagnostic suite at fixed exposure, on the production geometry as well as a test shape.
- [ ] Edges carry their roles, recede with depth except for chosen exceptions, and focus transitions keep what must read.
- [ ] Contact and release frames carry the right cues on the right frames.
- [ ] Rims, highlights and authored light are shaped, attached to the subject, and checked against the unaccented frame and at speed.

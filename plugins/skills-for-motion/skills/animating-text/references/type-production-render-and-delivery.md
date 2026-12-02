# Type Production, Render and Delivery

> **Load when:** exact font resources, renderer/shaping behaviour, live text versus outlines, font permissions, raster/vector delivery, browser/player support, sampling or final encode can change the typographic result.

## Resolve the actual font resource

Map every requested family, style and weight to the file or variable-font location that will actually render. Do not treat a design-app menu label, CSS family name or numeric weight as proof of the resolved face.

When the font file is available, use `../scripts/font_probe.py` to inspect its names, metrics, encoded glyphs, variation axes, OpenType features and exact hash where identity matters. Then verify the target renderer really used that resource rather than a fallback or synthesised style.

Check the actual licence or delivery agreement for the required operation: rendered output, editable project, template distribution, web/app embedding or server rendering. OS/2 `fsType` metadata can inform the investigation but is not the licence itself.

If the intended resource cannot support the required use, choose a compatible font or change the delivery form rather than silently redistributing it.

## Record the shaping and rendering path when reproduction matters

Exact type can depend on font version, shaping engine, language, script, direction, features, variation location, kerning, line-break behaviour and fallback order. Preserve the conditions that materially affect the result.

Shape complex scripts before splitting animation units. Inspect mixed-direction text and missing-glyph fallbacks in the actual host. A file containing all codepoints is not proof that joins, substitutions, marks or breaks are correct.

## Choose live text, outlines or raster from the job

Keep **live text** when selection, accessibility, localisation, dynamic copy, responsive reflow or host text behaviour matters.

Use **outlines** when exact geometry, path morphing or renderer-independent vector form is required and permitted. Preserve the semantic text separately. Inspect counters, winding, curve quality and point economy rather than blindly trusting editor expansion. When repairing curves, keep the endpoints and the points where the curve changes direction, remove controls that add nothing, set tangent handles where a smooth join is needed, and change only the controls that resolve the visible defect; compare the shape and how easily it can be edited, not the point count. For stroked type, choose caps, joins and the miter limit on purpose (a sharp join spikes at an acute angle unless the limit trims it), inspect acute corners, compare the live stroke with its expanded outline in the actual renderer, and keep the editable stroked master, expanding only the delivery copy.

Use **raster type** when the target format or effect requires pixels, or when the exact typographic treatment cannot be reproduced reliably by the host. Size it for its greatest required display footprint and preserve an accessible/textual equivalent where needed.

For SVG, choose linked/embedded resources from the actual host and portability requirement. When separating an existing SVG into moving text or symbol layers, preserve inherited styles, transforms, viewBox relationships and assembled alignment, then compare the reconstructed result with the original. For SVG that must animate without scripts, set the base state to the readable resting text so a host that does not animate still shows the copy, give each animated attribute or transform an explicit duration and value list, choose repeat and end-state behaviour on purpose, set the interpolation explicitly (`calcMode`, `keyTimes`, `keySplines`), because its default is linear and not a CSS easing, and test whether the host runs the animation at all; `kinetic_type_builder.py svg` writes CSS keyframes, not declarative timing. For Lottie or similar players, test supported text/shape/effect properties and packaged asset resolution in the real player. A successful export from the authoring tool is not enough. For Lottie, map the type to what the player supports (live text only if the player renders it and the font is packaged, otherwise shape layers from outlines), set the frame rate, anchors, in and out points and keyframe times to the intended sequence, and confirm that asset references resolve in the packaged file.

### Live browser type

When kinetic type runs in a browser, diagnose the actual trigger, computed property values, animatable interpolation, element lifetime and competing style/animation writers. Decide whether a visibility-triggered reveal runs on first entry, re-entry or cancellation, and keep the text available when the trigger cannot run. For controlled browser capture, wait for fonts, assets and layout to resolve, use a fixed viewport and renderer-supported logical time, then capture the completed requested frame rather than assuming a delay equals readiness. For scroll-linked or sticky type, review the hierarchy at several scroll positions, not only the first viewport: at each stop the current content must still be identifiable and its relation to the neighbouring block visible; check slow, fast and stopped scrolling and reversal.

## Protect scale-specific optical behaviour

Proof the actual delivered size. Inspect stem coverage, diagonals, counters, punctuation, reverse polarity and fine joins. Variable optical size, static optical masters, hinting/grid fitting, antialiasing or size-specific simplification can each be appropriate, but they solve different problems.

Do not judge a tiny badge, subtitle or projected title from a zoomed design canvas. Also view the delivered frame at reduced contrast, blurred to stand for lower acuity, and through a colour-vision simulation; where meaning rests on hue alone (a highlighted word, a state colour), add a difference in shape, value, spacing or timing, and repeat the reading task after the correction. If the final medium is a physical print or projection, inspect the intended dimensions, viewing position, ambient conditions and output profile/sampling that actually affect the type.

## Inspect moving pixels, not only settled glyphs

Thin and high-contrast features can shimmer, disappear or thicken as they cross pixel phases, rotate, scale or blur. Review the actual move at native frame rate and final display scale. For scan-line, pixel-grid or phosphor-flicker looks, set the line pitch or pixel size against the output's real sampling and the type's thinnest strokes, keep a readable letter core in every frame, and judge flicker and trails on decoded frames at the real frame rate.

Distinguish spatial coverage shimmer from temporal-history ghosting. If motion vectors, temporal reconstruction or defocus are involved, inspect disocclusions and moving edges rather than diagnosing every defect as antialiasing.

For raster/masked type:

- preserve intentional counters and holes while cleaning masks;
- keep RGB edge colour separate from alpha coverage;
- extend plausible foreground RGB beyond alpha only when later filtering needs it;
- use correct associated/unassociated alpha handling through compositing (associated, or premultiplied, alpha has the colour already multiplied by coverage, so convert before filtering, blending or exporting whenever the next step expects the other, and keep one output convention; where coverage is zero the colour is undefined, so keep it from bleeding into edges, and keep values above white where the pipeline carries them);
- supersample and downfilter when it improves moving edge stability, then inspect the delivered size;
- apply sharpening only after final resampling and compare the unsharpened result for halos and damaged small glyphs.

Compression can close counters, thicken lines or create ringing around text. Diagnose those artefacts before a later effect magnifies them. When two operations might not give the same result in either order (sharpening and resampling, blur and an alpha operation), run both orders and compare the outcomes; treat any step that discards information (palette reduction, compression, clipping) as a point after which earlier steps cannot be redone.

## Generated or reconstructed text assets

When generating a text-bearing asset, state the exact lettering, important counts, object-bound attributes and spatial relationships rather than relying on a style-only prompt, then compare the actual result with those constraints. For generated motion, define authored start, end and key states, spatial anchors, and which typographic attributes must remain invariant versus may change; inspect the sequence for drift or discontinuity and add or split conditioning when one span cannot preserve the relation.

When recovering, upscaling or reconstructing raster text, use a text-specific path and validate the intended glyph structure or known wording through manual reading or appropriate recognition checks. General photographic sharpness is not proof that lettering was reconstructed correctly; reject invented, merged or substituted glyphs even when the image looks cleaner. To prepare captured text for reading or recognition, work in this order: straighten (deskew), correct perspective so lines are straight, remove noise, then raise contrast and threshold, checking after each step that thin strokes, dots, accents and punctuation survive; remove isolated specks with a small median filter only where the defect is that kind, and check that fine marks and corners are not erased or rounded.

## Inspect the final encoded result

Render or encode with the intended delivery settings, then inspect the actual output at target size and playback. Compare against the retained master for lost/thickened lines, closed gaps, block/ringing structure, changed colour, alpha fringes, blur, timing and resource failure. When a render is revised, overlay it on the previous one at the same size and frame and look at the difference to confirm that only the intended change moved, then judge the new frame on its own.

If palette quantisation is required, include rare but important typographic states in the representative sequence and compare temporal stability after decode. If output optimisation removes paths, precision or keyframes, compare rendered geometry and timing against the retained original before accepting the smaller file.

## Diagnose production failures

| Symptom | Inspect first | Repair |
| --- | --- | --- |
| correct CSS/project setting, wrong appearance | actual resolved font and metrics | supply/map the resource or redesign fallback |
| complex script breaks after animation split | shaping order and cluster boundaries | shape first and animate larger valid units |
| outline version loses counters | contour direction/topology and expansion | repair geometry or retain live/vector source |
| tiny type shimmers | native-size moving pixel phases | adjust scale, weight, sampling, blur or path and retest |
| clean master degrades after encode | resize/compression/palette stage; change one stage at a time against the master to see which alters pixels (resampling, quantisation) and which only changes file size (entropy coding) | change source treatment or delivery settings and re-encode |
| embedded font cannot be distributed | actual licence/delivery agreement | use a permitted resource or rendered/static delivery form |

## Completion

Production is resolved when the actual font resource and permitted delivery mode are known; shaping/render conditions are explicit where material; live text, outlines and raster are chosen from real requirements; smallest/native-size and moving-pixel states have been inspected; linked/embedded dependencies resolve in the target host; and the final encoded artefact, not just the authoring view, preserves the intended type.

For axis and responsive behaviour, use `variable-responsive-type-motion.md`. For language shaping and access, use `localisation-script-and-accessibility.md`. For glyph deformation and spatial type construction, use `glyph-word-line-choreography.md`.

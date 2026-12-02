# Shape, vector and SVG construction

> **Load when:** building or preparing vector artwork that will animate, morph or be handed on: path topology and winding, transforms and parenting, cloning, splitting SVG into motion layers, instancing, and reducing file weight.

## Contents
- Construct for motion
- Inventory before animating
- Transforms and parenting
- Cloning and instancing
- Splitting artwork into motion layers
- Thin forms and centrelines
- Reducing weight
- Animate safely and validate
- Failure signatures
- Completion checks

## Construct for motion

Prefer stable topology, deliberate winding, predictable transforms and named semantic groups. Keep geometry, stroke, fill, masks and filters separately understandable so each animation targets the right layer. Normalise the coordinate system and viewBox before animating: hidden transforms and nested scaling make correspondence, export and review harder. For shapes that will morph, plan the contours (count, direction, start point, landmarks) when drawing, not when the morph fails; the correspondence rules are in the transitions reference.

## Inventory before animating

`python scripts/svg_path_inventory.py --svg logo.svg` parses the XML and every path's data (all commands, arcs converted to cubics) and reports, per path: subpaths, closure, winding on screen, start point, segment mix, length, bounds in the element's own space and in the root's space after every ancestor transform, the effective transform (translation, scale, rotation, flip) and its depth, and self-intersections. It also builds the reference graph (`use`, gradients, clip paths, masks, filters, markers, CSS `url()`), and fails on unresolved or cyclic references and duplicate ids while warning on unused definitions, external references, linked images, nested transforms three deep, skew or non-uniform scale under a path, an unclosed subpath that is filled, a missing viewBox or accessible name, and animation elements whose `keyTimes` or `keySplines` do not match their values. The `path_signatures` list (subpath count, closure, winding per path) is the quick compatibility screen before a morph; the real check is `svg_path_morph.py compat`.

Resolve what it flags before animating: flatten nested transforms into the geometry or into a single group transform whose anchor you chose, fix or remove dangling references, give every animated part a stable id.

## Transforms and parenting

Parent related elements so a meaningful transform propagates through the intended coordinate relationship while each child's own motion stays independently controllable: a label that follows its container, an articulated chain, a row that scales as a unit. Do not assume children should inherit every change.

- Decide the pivot first. Rotation and scale act about an anchor; set it at the structural pivot, not the box centre by default.
- In the scene model (`assets/motion-scene.schema.json`) a child's `parent` names another element; the child's own transform is applied first and then the parent's, both in frame coordinates relative to the rest pose, so reparenting never moves anything at rest. `scene_render.py`, `frame_safe_area.py` and `layout_audit.py` all evaluate the chain.
- Inspect nested transforms and reparenting explicitly: scale on a parent changes child offsets and stroke widths; a parent's opacity multiplies into its children; reparenting mid-animation changes the coordinate space and shows as a jump unless you compensate.
- Use a group or null with no artwork to carry shared motion when no visible element should own it.

## Cloning and instancing

To show multiplication, distribution or a relationship between regions, clone an element and keep source and destination identity. `python scripts/motion_graphics_builder.py clone --source 50,50 --destinations 150,50;250,50;350,50 --size 40,40 --output clone.svg` writes the source and one `use` per destination, each with `data-source` and `data-destination`, a start on the source, a stagger (`--stagger`), an easing and a base transform equal to the destination, so a host that does not animate shows the resolved end state. It warns when a destination sits on the source or two destinations overlap; move such a destination clear of the source and its neighbours, or drop it, since overlapping copies read as one. Make the copies resolve into meaningful end states; duplicated decoration with no readable relation is a different creative choice.

For many repeats, share a prototype's geometry and store only each instance's transform, stable identity and the attributes that differ (`use` in SVG, instances in a scene graph). Make an instance unique only when a required local edit cannot remain an instance operation.

## Splitting artwork into motion layers

When existing SVG text or symbols must become reusable motion layers, keep the actual artwork, inherited styling, transforms, viewBox and relative alignment. Preserve the whole dependency graph, not just the shapes: definitions, gradients, masks, clips, filters, `use` references, CSS and fonts. Choose live text, outlined geometry or raster output by the editability required and what the target supports (an image-embedded SVG will not load a font it does not carry). Verify the split against the assembled original: render both and compare with `python scripts/review_sheets.py diff original.png split.png --out-dir diff`; any changed pixels outside the intended edit mean a lost style or transform.

## Thin forms and centrelines

A filled glyph or mark is not a drawable stroke. To draw it on, derive a thin representation (a centreline) and use it as a mask or as the drawn path, controlling connectivity and spurious branches and picking the skeleton definition that suits the task (medial axis for even stroke widths, hand-drawn centreline where the construction matters). Check the result by rendering the stroked centreline at the glyph's width over the glyph and diffing them; a stub or a missed junction shows as changed pixels. Use `python scripts/motion_graphics_builder.py reveal --fragment centreline.svg --mode draw --output draw.svg` for the animation itself (the fragment file holds the paths to draw; `--stagger` delays each path).

## Reducing weight

Reduce storage and rendering cost by removing unused resources, reusing assets, limiting coordinate precision, simplifying paths and dropping redundant keyframes, then compare rendered geometry and timing against a retained original. `svg_path_inventory.py` lists unused definitions; `python scripts/svg_curve_audit.py nodes --d "..."` returns `simplified_d` with the segments it could merge within a tolerance; round coordinates only as far as the largest displayed size allows. Never simplify the only copy: keep the editable master and diff the optimised render against it (`review_sheets.py diff`).

## Animate safely and validate

- Use transform animation for rigid parts, path deformation for real shape change, and stroke-dash techniques only where a drawn line is the metaphor.
- Test external `<img>` embedding separately from inline SVG: scripting, CSS and media queries differ.
- Check closure, winding, self-intersections, degenerate segments, bounds and viewBox, then the actual raster at target size and at fractional transforms; mathematically identical endpoints can rasterise differently.
- Keep a stationary paired asset where the host cannot reliably stop an embedded animation.
- `python scripts/shape_system_lab.py --mode stats|hull|repeater|resample --input shape.json` gives area, perimeter, centroid, circularity, hull area and solidity, the area a hull would add, repeater copies and arc-length resampling when you need a number about a polygon.

## Failure signatures

| Symptom | Likely cause | Correction |
|---|---|---|
| Morph twists the interior | contour count, direction or start point mismatch | run `svg_path_morph.py compat`; fix topology or stage |
| Child jumps when reparented | coordinate space changed | compensate the transform at the reparent |
| Stroke width changes under animation | scale on a parent | animate size, not scale, or counter-scale the stroke |
| Split layers differ from the original | lost style, transform or definition | diff the renders and restore the dependency |
| File heavy for its size | unused defs, long coordinates, extra nodes | inventory, simplify, diff against the master |

## Completion checks

- [ ] The inventory shows no unresolved or cyclic references, no duplicate ids, and nested transforms are resolved.
- [ ] Pivots and parent relationships are chosen, and children keep independent motion where needed.
- [ ] Clones and instances keep source identity and resolve into settled end states.
- [ ] Any split or simplified asset was diffed against its master, and the target embedding mode was tested.

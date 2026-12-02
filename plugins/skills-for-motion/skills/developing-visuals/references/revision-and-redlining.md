# Revision and Redlining

> **Load when:** a note, a critique or a failed test has to become a change to existing work; the smallest edit must be chosen and checked; a revised image must be compared with the previous one; a failure has to be traced to the layer that caused it; or quality needs diagnosing along more than one dimension.

## Contents
- Turn the note into the smallest edit
- Choose the representation
- Check the result
- Diagnose in causal order
- Write the note so it can be acted on
- Correction scope
- Diagnose quality in more than one dimension
- Tools
- Failure signatures
- Completion checks

## Turn the note into the smallest edit

A requested visual change is a statement about scale, texture, tension, rhythm or meaning, not always about the literal adjective used ("make it warmer" may mean separate the figure, slow the cut or reduce clutter). Restate it in observable terms and then translate it into **the smallest suitable edit** to a region, layer, path, pose, timing parameter or world rule, preserving the surrounding decisions that already work. A whole-scene regeneration or redraw is not the same as changing one expression, one prop or one title relationship: it throws away the accumulated design along with the problem.

Sequence:

1. Restate the request as one observable change and the relationship it must keep.
2. Find the smallest unit that owns it: a region, a layer, a path, a pose key, a timing value or a rule.
3. Choose the editing representation and the mask (below).
4. Make the edit, keep the previous version, and compare the actual result.
5. Propagate the change only where a visual or temporal dependency requires it: neighbouring frames, the same element in other shots, the composite, downstream state.
6. Write one sentence that says what changed and why.

A decisive comment can change the central direction. When two desired qualities compete, they can sometimes be separated in time or divided between parts instead of traded off.

## Choose the representation

| Change asked for | Smallest owner | Representation and mask | Check afterwards |
|---|---|---|---|
| Different expression | face region or expression shape | local redraw or a blend shape, mask limited to the face | neighbouring frames, eyelines, the silhouette |
| Different prop | one layer or object | replace the layer, keep its transform and shadow | contact, occlusion, edge against the new neighbours |
| Pose reads late | one key and its in-betweens | pose key and timing | silhouette through the move |
| Feels sluggish | timing parameter | timing curve or hold length | playback at real speed |
| Edge or detail dialect is off everywhere | the world rule | change the rule and re-apply from examples | a representative set of shots |
| A recolour or style change on vector artwork | attributes and definitions | edit through the references (gradients, clip paths, masks) that the elements use | the rendered result, not the markup |
| An image or video generator is asked to change one thing | a masked region or conditioning | local edit with an appropriate mask or conditioning route | the whole frame and the temporal edges |

Attribute and style changes, transforms, recolouring and masking are genuine asset modifications: the definitions they depend on must stay intact, and a library or script that performed the change does not establish that the picture was preserved. An instruction to "preserve" something does not establish that a generator preserved it; compare the output with the previous version.

## Check the result

Compare the **actual** result with the previous one, in the representation the change used and as the viewer sees it. Register and overlay the two images, inspect the difference for unintended changes, and only then judge the revised image on its own merits for perceptual improvement. A difference map shows what changed; it does not show whether the change is better.

`scripts/design_drift_overlay.py overlay OLD.png NEW.png --mode difference --expected n:.55,.2,.3,.6 --output diff.png` writes the view (`onion`, `anaglyph`, `difference` or `flicker`, the last as a GIF with an exact `--hold-ms`), reports the mean and share of changed pixels, lists the most changed grid cells, and, given the regions that were meant to change (`--expected`, repeatable), reports how much of the change falls **outside** them and warns above 25 percent: collateral edits from a local redraw, a regeneration or a filter. For a change through time, inspect temporal edges and downstream state as well as the edited frame (`scripts/edge_figure_ground.py temporal`), because a locally correct frame can pop against its neighbours. For form changes, `design_drift_overlay.py measure` compares relationships rather than pixels (`form-refinement.md`).

## Diagnose in causal order

When a shot "does not feel right", inspect in this order and correct the **earliest responsible layer**, then retest what depends on it:

1. narrative objective and point of view;
2. staging, camera and timing;
3. major value and colour masses, and depth;
4. silhouette, shape and proportion;
5. light, material and edge relationships;
6. effects and graphic interventions;
7. detail and finish.

Polishing a late layer to hide an early failure is the usual waste. A frame that is smooth but not meaningful returns to the thesis; unreadable simultaneous change is simplified or staged; a hero frame that works while the sequence fails needs temporal tests; production limits that break the idea call for redesigning the implementation while keeping the perceptual function.

## Write the note so it can be acted on

A useful note does three things: it **describes what the moving image currently communicates**, it names the relationships that already work and must be kept, and it isolates the **most consequential discrepancy** with a bounded correction and a perceptual retest ("the viewer reads the prop before the face; reduce the prop's contrast by one value step and check the first read"). Vague notes ("more dynamic") and overprescriptive ones (exact numbers with no reason) both fail. Keep factual defects, contract violations, perceptual observations and taste preferences separate, so a taste disagreement cannot pass as a defect. When reviewers disagree, isolate one disputed variable and build a smaller comparison (`exploration-matrices-and-style-wedges.md`).

## Correction scope

A correction to a posed model or animation cache should be **non-destructive**, with a defined spatial and temporal falloff and a camera scope. Test the entry and exit of the correction, the adjacent poses and the downstream deformation. If the same failure recurs across shots, it is not a shot fix: move it into the asset, the rig or the rule, so one change repairs every shot.

## Diagnose quality in more than one dimension

Do not collapse a reaction into "attractive or not". Look separately at **simplicity** (how little the image asks of the viewer), **variety** (how much it gives them), **colour treatment** and **execution quality**; a frame can be simple and well executed yet monotonous, or varied and poorly resolved. In the same way compare **order and clarity** against **originality and expressive treatment** as two aesthetic dimensions, and judge their balance against the viewing task and the audience: a dense reference screen needs order, a title sequence may need surprise. Name the dimension that is weak before choosing the correction.

## Tools

`scripts/design_drift_overlay.py` (overlay, measure, views), `scripts/edge_figure_ground.py temporal`, `scripts/value_structure.py ladder` to recheck the read after an edit, `scripts/contact_sheet.py sheet` for a before-and-after sheet.

## Failure signatures

| Signature | Likely cause | Correction |
|---|---|---|
| The fix changed other things | edit larger than the problem, or collateral change | redo with a mask; check `--expected` change |
| A change fixes one frame and breaks the next | temporal dependency ignored | inspect neighbouring frames and temporal edges |
| The same failure reappears every shot | fixed locally | move the correction into the asset, rig or rule |
| Notes cannot be acted on | vague or overprescribed | describe, preserve, isolate one discrepancy, retest |
| Polishing does not help | earlier layer at fault | diagnose in causal order |
| A generator "kept" an element that changed | instruction trusted | compare with the previous version |

## Completion checks

- [ ] The request is stated as an observable change with the relationship to keep.
- [ ] The edit was the smallest owner's, with a mask or representation chosen for it.
- [ ] The actual result was compared with the previous version and change outside the intended region was explained.
- [ ] Neighbouring frames, shots and downstream state were checked, and recurring failures were moved upstream.
- [ ] Quality problems were named along the dimension that is weak.

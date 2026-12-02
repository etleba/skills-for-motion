# Physical Construction and Capture Media

> **Load when:** deciding how handmade imagery will actually be produced and built: testing a design in its real material at capture scale, choosing between practical capture, simulation and a hybrid, shooting replacement source plates, building puppets, props and replacement parts with seams and access, animating marks on a persistent surface (sand, chalk, charcoal, paint on glass), or translating a look from one medium into another

## Test the design in the real process first

A design that works as a drawing or a render can fail as an object. Before committing, pick the two or three riskiest moves (a thin limb, a long cloth, a large head, a translucent part, a fine pattern) and make each as a test piece in the real material, light it with the real lamps, shoot a few frames through the real camera, and judge at playback size. Capture scale changes the answer, and judging at viewing distance alone cannot establish how a material behaves. When the real material cannot be tested in time, shoot the closest stand-in the same way and mark the result provisional, or move that part to the hybrid route below.

| Test | How | Typical failure |
|---|---|---|
| Scale of the material | shoot a weave, a paper edge or a brush mark at the final frame size | fabric weave reads huge; paper reads as a slab; brush marks read as ridges |
| Gravity and support | pose it in its hardest pose and leave it for the length of a shoot | sag, droop, fall, a joint that cannot hold |
| Surface under light | the real lamps from the real angles | a hot spot, glare, a translucent part that glows, fingerprints |
| Handling and durability | animate the part for twenty frames | soft clay deforms, paint chips, a seam opens |
| Replacement behaviour | swap each replacement and shoot a held pose | a seam or colour step flickers between replacements |

Fix the design or the material, not the footage, and only then build the final.

## Choose practical, simulated or hybrid

Compare the three on what defines the look: its texture, the control you need per frame, the variability you want, setup cost, cleanup cost, render time and how the shot is revised later. Practical capture carries natural variation and real light but is slow to revise (a reshoot); simulation is repeatable and revisable but needs its texture built; a hybrid combines physical marks or materials with digital timing and compositing. Make a short representative test shot each way, minimum fidelity, and compare them in the real output at real speed. Choose by what the viewer would miss if it were removed, not by habit. Keep the useful imperfections of whichever route wins. If the winning route fails in the test (a practical texture that cannot be revised within the schedule, a simulated texture that reads as a filter), move that element to the hybrid route instead of forcing it, and test again in the real output.

Translate a look across media by its relationship, not its surface. Ask what made the original work (a contrast of heavy and fine line, tension between a plane and an edge) and rebuild that with the new medium's affordances: clay cannot do a hairline, ink cannot do volume. Surface copying fails in a new process.

When an art-direction demand is tied to one expensive technique, write the intended perception in words and list the constraints that must survive, then make the cheapest candidate that might pass and judge it against the expensive one in the real composite or sequence at the delivered size. Choose the cheapest that passes.

## Replacement source plates

When the visual vocabulary lacks usable material (a moving paper texture, ink bleed, torn edges, an archive-like surface), make it.

1. Shoot on a controlled surface under steady neutral light with a grey card and a scale reference in frame. Shoot more area than you need (overscan) and several takes.
2. Shoot isolated elements on a plain, evenly lit background so they can be keyed, and the background alone for a clean plate.
3. Follow the capture plan in the stop-motion reference: locked camera, audited captures, registration marks.
4. Process: deflicker and register (`flicker_flash.py`, `frame_registration.py`), remove the lighting cast, clean ink on paper into a line layer (`scan_cleanup.py lines`), and composite into the vocabulary with the rules in the mixed-media reference.

## Puppets, props and replaceable parts

- **Find the supports first.** For a figure, locate the skeleton, the joint axes and where soft tissue changes; for a built object, the load paths, hinges, fasteners and access. Use them to resolve structure, clearances and a credible assembly before modelling surface detail.
- **Build a small test rig** that exercises the one uncertain joint, grip, fold, face, seam or mechanism. Use what it shows to revise the full design, then retest the integrated puppet.
- **Test the system through its hardest actions**: contact, holding, striking and balance. Trace each failure to its cause (leverage, joint position, contact spread, collision, reach), then change the geometry or use a construction that works from the camera's view (a hand built only for the side the lens sees), keeping the identity of the figure.
- **When the body cannot move much,** concentrate expression in the channels that remain (eyes, brows, head tilt, timing, camera, light), simplify the surroundings that compete, and test dedicated holding or contact appendages.
- **Replaceable parts.** Split the form where it changes naturally (under the chin, along a hairline, at a shadow line) so the seam can hide. Design the replacement set to match the capture plan's inventory, numbered and with spares; give the animator access to every fixing from outside the frame; test assembly, manipulation and visibility under the real camera and light. If swapping parts breaks continuity (a colour step, a seam that flickers between sets), move the split, change the concealment (an occluder, a lighting edge, a paint-out in the stable region), or shoot the part as a plate.

## Animating marks on a persistent surface

Adding, moving and erasing marks on one surface between captures (sand, chalk, charcoal, paint on glass, wet ink on a board) is a making method of its own; what is left behind is part of the image.

1. Lock the framing and capture conditions: copy-stand camera, fixed lamps, nothing between lens and surface except the marks. Shoot a registration frame first and measure drift later (`frame_registration.py measure` on the frame's edge or the table).
2. Plan what can be undone. Sand can be reshaped; paint on glass can be wiped; charcoal leaves a ghost; wet ink does not come back. Decide whether each retained trace is wanted as memory or must be cleared.
3. Keep hands and tools out of frame, and lamps where a hand does not cast a shadow in the shot. Use the capture software's overlay of the previous frame so each change starts from where the last one ended.
4. Expect dust, smudges and tonal drift to accumulate; clean on a schedule, and note it in the shooting log.
5. Test the exposure and texture at playback speed: a trace that is calm on twos can be busy on ones. `onion_sheet.py onion` shows what each frame keeps from the last.
6. Audit with `capture_check.py audit`, correct flicker with `flicker_flash.py correct`, and compare the physical and digital versions: digital marks revise freely but register trivially; physical marks carry grain and error that digital grain filters do not.

## Failure signatures

| Seen | Likely cause | First move |
|---|---|---|
| Looks right in the sketch, wrong on the table | the design was never tested at capture scale | make the test piece and shoot it |
| A replacement part flickers against the body | the seam sits in a flat area, or the colours step | move the split to a natural edge; match or cover the join |
| A puppet cannot hold the pose | support or leverage | find the load path; add an armature or a hidden support |
| The texture looks like a filter | it was added rather than made | shoot a real plate, or build the texture from its cause |
| Traces pile up and the image gets busy | marks retained without a plan | choose what to erase; animate on twos |

## Completion checks

- The riskiest design moves were built and shot at capture scale before the final was made.
- The medium choice was made from short tests compared at real speed, with the reason stated.
- Replacement parts are inventoried, numbered, accessible and tested under the real light.
- Plates were shot with a grey card, a scale reference and overscan; the originals are kept.
- Persistent-surface work has a plan for undoing, retaining and cleaning marks, and was watched at speed.

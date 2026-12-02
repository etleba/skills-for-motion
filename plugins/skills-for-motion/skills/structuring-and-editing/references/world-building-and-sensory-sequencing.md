# World-Building and Sensory Sequencing

> **Load when:** the sequence must feel situated in a place with its own rules: reconstructing a setting or remembered event from concrete detail, deciding what is ordinary before the extraordinary, showing rules through events, mapping a quantity to an environment, choosing what sound belongs to the world, keeping geography, light and object states consistent across shots, or shooting physical animation that must stay registered.

## Reconstruct a specific setting from concrete detail

A vague brief ("a lonely kitchen at night") produces generic images. Recover the particular: the angle of the shadow, the colour of the light, the texture of the surface nearest the hand, what is audible beneath the main event, what the eye has stopped noticing. Ask open questions suited to the medium (what was visible at the edge of the frame; what did the sound do; what was the person doing with their hands), and ask for episodes, not summaries. When there is no one to ask, or the setting is invented, gather the particulars by observation instead: visit or photograph a comparable place at the same hour, record its sound, collect reference for its materials, and keep these apart from the brief's facts in the same way.

1. Gather concrete spatial and sensory details for the setting or event.
2. Mark each detail as recalled or supplied fact, or as imagined addition. An invented detail may be right for the story, but must not be presented as a record.
3. Choose the details that can become something visible or audible: an action, a material, a light, a sound. Details that cannot be shown stay in the notes.
4. Check that the chosen details agree with one another and with what the viewer will see first.

This is creative elicitation, not testimony: vivid recall is not accurate recall, and no one should be pressed for disclosure.

## Define the world's rules

Establish the spatial, physical, material, social, technological, visual and sonic rules the sequence can rely on, and what is ordinary here before any extraordinary event. Keep contradictions deliberate. A world defined as mood is not defined; define behaviours (how things move, break, light up, answer).

- **Behaviour matches form.** An object that looks heavy but moves lightly, or that appears to watch but does not respond, sends a mixed signal. Compare the behaviour a form implies with how it actually moves and responds, test alternative levels of stylisation with the appearance cues held steady, and repair mismatches that undermine the intended performance. More realism is not always the cure.
- **Show rules through events.** Let an interaction or a consequence teach a rule rather than an explanation. Use repeated motifs to establish place and identity.
- **A structure that breaks** should have fragment geometry, connectivity and explicit release conditions, preserve its motion before the break, and avoid overlaps or stored energy that make debris fly. Where material failure is the event, show outer surface, internal structure and what is expelled, and keep the damage afterwards.
- **A smoke or fire event** is built from emission, transport, buoyancy, temperature or fuel, dissipation and appearance; solve the broad shape and timing before turbulence detail or shading.

The specialists for simulation and effects own the construction; here the decision is that the event follows the world's rules.

## Map a quantity to an environment

To make a changing quantity or relationship part of the world (density, terrain, light, weather, growth, physical passage), define the mapping and its limits: which property carries which value, over what range, in which direction. Preserve an exact reading, a label or a companion display, where the scene alone cannot give the quantity. The metaphor must not reverse or exaggerate an essential fact. Keep this apart from a data chart (the data specialists own that); the world carries the feeling, and a number carries the amount.

## Sensory density and sound

Coordinate sound, camera, light, texture, motion and text around the focal events, with ambient continuity between the main beats. Protect orientation and reading from sensory competition: ambient layers must not fight the story.

Decide for each sound whether it belongs to the depicted world, to an external musical or narrative layer, or is deliberately absent, and control its entry, continuation and exit against what is visible. Use the real source, timbre, space and timing to support or counter the picture. A continuing environmental sound can steady a world while the picture changes; a score that arrives after speech alters the aftermath.

## Keep continuity

Track geography, light and time of day, object states, character positions and the rules the world has established across cuts. A change in the world needs a cause and a consequence, or an explicit editorial break. When continuity is too complex to hold in memory, record it.

`scripts/continuity_matrix.py FILE` takes beats with `entities` (each a dict of properties), then reports a property that changes with no cause: list the changes the story causes in `allowed_changes` as `"entity.property": ["from->to"]`, and record deliberate breaks in `intentional_breaks` with a reason. It also flags an entity that appears or disappears without introduction, a carrier (a sound, a colour, a prop, a direction) missing from a stretch it was meant to hold together, a screen-direction flip with no crossed axis, and persistent residue that heals. It reads a sheet; it does not see the picture, so a pass means the sheet is consistent.

For physical frame-by-frame work, plan the capture so continuity errors and flicker can be diagnosed afterwards: fix the playback cadence, camera, lens, focus and exposure, stage geometry and lighting; shoot calibration, hold and extreme-position tests; keep physical reference for reshoots; measure declared stable registration points separately from intended movement; and tell intentional boil from accidental drift of the artwork or camera.

## Failure signatures

| Symptom | Likely cause | First check |
|---|---|---|
| The place feels generic | details not concrete or not chosen for showing | which details became an action, a material, a light or a sound |
| Rules explained, not felt | exposition replaced events | which rule is shown by an event |
| The world's rules change between shots | no continuity record | `unexplained-change` |
| Ambient sound competes with the story | layers not subordinated | what the focal event is at that moment |
| Environment metaphor misleads | mapping reversed or exaggerated | the mapping and its range |
| Object looks wrong in motion | behaviour does not match the form | form against response |
| Physical animation flickers | unmeasured drift in camera or artwork | registration points against intended movement |

## Completion checks

- [ ] The setting's details are concrete, marked recalled or imagined, and each chosen one can be shown.
- [ ] The world's behavioural rules are stated, and key rules are revealed by events.
- [ ] Any mapping of a quantity to the scene has its range and an exact reading where needed.
- [ ] Each sound has a role (world, external layer, absence) and a planned entry and exit.
- [ ] Continuity of geography, light, objects and rules was recorded and checked across the sequence.

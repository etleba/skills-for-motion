# Spatial Model and Staging

> **Load when:** laying out the space a camera will move through before moving it: coordinates, scale and units, landmarks, circulation, camera zones, what must be visible from where, how dense or detailed things are along the path, who can see what, and what may be faked for the shot camera and what may not.

## Contents

- Fix the model before the camera
- Geography: landmarks, circulation and zones
- Test from every camera zone
- Cheats that depend on the camera
- Density, detail and repetition
- Sightlines and who knows what
- Contact, separation and acting for the shot camera
- Quantities mapped to space
- Fields and forces
- Test early, fix in order
- Failure signatures
- Completion checks

## Fix the model before the camera

Write down, once, the conventions every later tool and application will rely on: units (metres), the up axis, handedness, the camera's axes and the lens model. This Skill's scripts use metres, +Y up, right-handed, a camera that looks down its local -Z, and quaternions [w, x, y, z]; when a receiving application differs, convert once (`calibration-production-and-delivery.md`), never per object.

Scale must be consistent with the lens, the depth of field and the camera's speed. A scene built too big or too small makes a given focal length, f-number and move read wrong: a camera dollying 1 m past a tabletop and a camera dollying 1 m past a mountain are different shots even though the numbers match. Check a few real dimensions (a door, a person, the lens height) against the projected size they will have (`scripts/lens_projection.py projected --subject-size W H --distances ...`) before building further.

## Geography: landmarks, circulation and zones

Attractive scenery is not staging. A navigable place needs:

- **Landmarks:** a few distinctive, stable shapes that keep the viewer oriented from different positions. Place them so at least one is visible from each camera zone.
- **Circulation:** where things and the camera can move, and where they cannot; paths with a readable hierarchy (main, secondary, blocked).
- **Camera zones:** the regions the camera may occupy, and what each zone must show (the subject, a landmark, an exit, a threat).
- **Scale and density:** which parts are detailed and which are rough, set by what the camera will see (see below).
- **Light and continuity:** where the light comes from, and what must persist from view to view so the place stays the same place.

Skyline and voids first: reduce the location to its silhouette against the sky and its empty spaces, then test the landmarks and the paths from the story cameras, not only from a plan view. A drawing that works from above can fail through the lens.

## Test from every camera zone

Run the staging from every zone the camera will occupy, not from the hero position alone.

- Describe the key points as subjects in a blocking file (`assets/camera-blocking.schema.json`): landmarks as `role: landmark`, contact points, hinges and joints that carry the action as points, large occluders as `role: occluder`. Give one camera pose per zone as `camera_samples` at consecutive frame times, so a single run checks every zone.
- Run `scripts/framing_bounds.py project blocking.json`. `not-visible` or `crosses-camera` means a key point is behind the camera; `cut-by-frame` that the frame loses it; `tangency` that two things merge from this zone, and `overlap` the frames to look at, since an overlap can read as depth or as a merge.
- Hold the camera's range to what the staging supports. If a landmark disappears from one zone, move the landmark, change the zone, or add a second landmark.
- Keep joints, hinges, contact points and supports visible from the zones where they carry the action (where a limb bears weight, where a handle is gripped, where a hinge opens). If they hide, change the structure or restrict the zone.

## Cheats that depend on the camera

A shot-specific cheat (a stretched model, a nudged prop, a hidden gap, a culled object) is legitimate when it is bounded to what the camera sees and recorded.

- **Bound it to the path:** run the full path, not one frame; the cheat is valid only inside the camera's actual coverage. Record the valid range (frames, positions, lens).
- **Correct with falloff:** apply a shot-specific correction with a defined falloff in space and time, and test the path's entry and exit and the adjacent frames, so it does not pop in or out.
- **Culling:** removing or projecting overlapping volumes for the shot camera is valid only inside the camera range; check what remains visible and the camera's limits.
- **Repeats go to the asset:** if the same fix is needed in several shots, fix the asset or rig, not each shot. A cheat that is not recorded becomes the next shot's mystery.
- **When the structure is wrong, change it:** non-hero views, rotation and deformation reveal single-view concepts; choose structural changes over a cheat that only works from one place. When view-specific construction is the right answer (a prop built to read from the shot camera), keep the identity and record its range.

## Density, detail and repetition

Spend detail where the camera looks.

- **Density from the frustum:** generate or place denser detail in the camera zones and fewer or cheaper pieces outside the frustum; use the frustum's visibility as a mask. Leave an exclusion corridor around the path so nothing blocks the camera. `scripts/lens_projection.py frustum --distances 5 10 20 --svg plan.svg --subject X Z WIDTH` draws the view's width at each depth in plan, with subjects marked.
- **Modules:** repeating pieces (street segments, columns, wall panels) must repeat at a period longer than the visible width of the view along the path, or the repetition shows; add corner and transition pieces at the turns the camera sees; vary sequence and context, and keep unique structures for emphasis.
- **Background classes and flankers:** use a few background silhouette and movement classes, with varied spacing, and keep the focal subject from being surrounded by look-alikes along the path (crowding; see `framing-crops-and-eyelines.md`).
- **Focus form:** give the staging a dominant family of forms, supporting forms, and one scarce contrasting form, and put the scarce one where the camera's attention lands.
- **Masses and gaps:** strip the design to its few dominant masses and the gaps that carry identity, and check them from each camera zone and in an action pose, because costume and texture hide weak structure.
- **Lens compression:** a long lens from far away compresses a population, so proportions, spacing and silhouettes read differently from a short lens close up; check with the lens the shot will use.
- **Detail scale:** camera distance decides which scale of detail reads. Compare primary-mass, construction and fine-accent versions at the delivered distance; if removing fine texture leaves an unexplained mass, add meaningful intermediate divisions (joints, openings, assembly) before restoring finish.

## Sightlines and who knows what

Geography and sightlines decide who sees what. Place landmarks, barriers and openings so that, from each camera zone and each character's position, what is visible and what is hidden are deliberate; where knowledge is unequal (a character who cannot see the door the audience can), stage it with an entrance, an exit, a prop or a sightline. When adapting action to a spatial medium (a game level, an installation, a long take), reconsider how far the action extends in each camera zone rather than keeping the original shot list. Before committing a camera path, prototype the reading order and the payoff as a rough animatic; it is far cheaper to find a mistimed reveal there.

## Contact, separation and acting for the shot camera

- **Camera position decides separation:** value or rim separation that holds from one angle may not from another. Compare the lit shot with the rim light removed, from the actual camera angle.
- **Record the acting reference from the shot camera:** when a movement is acted out and filmed as reference, film it from the shot camera's position, lens and height, and keep load, support and sequence of effort visible.
- **Contact and leverage:** check that required contact, holding and balance read from the shot camera; if they do not, adjust geometry or use an explicit view-specific construction while keeping identity.
- **Bodies that cannot move much** (a puppet, a miniature, a rigid prop): let camera distance and simplified surroundings concentrate the expression, and keep any contact appendages visible.

## Quantities mapped to space

When a real variable drives camera travel, height, density, weather or light (a score that raises the camera, a quantity that thickens fog), define the mapping: units, bounds, and the exact on-screen reading. Where the scene alone cannot carry the exact value, put the number or a scale in view. A mapping with no stated bounds invites the reader to see a trend that is not there.

## Fields and forces

Fields and forces that affect the scene (wind, gravity, attractors) belong to the world frame, so they do not change with the camera; attach one to the camera only when that is the intent (an effect that follows the lens), and say so. A field attached to the camera by accident swims whenever the camera moves.

## Test early, fix in order

Build a thin end-to-end shot early, with the real camera move and the real lens, at the hardest interaction (the crowd, the closest approach, the longest reveal), before building out the rest. Then fix problems in causal order: intent, staging and silhouette first, then timing, lens and camera, then light, material, effects and finish. Polishing the lens or the camera cannot rescue staging that fails; correct the earliest responsible layer and retest downstream.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Viewer loses orientation | no landmark visible from a zone | `project` per zone; add or move a landmark |
| Works from the hero angle only | camera-dependent cheat unbounded | run the whole path; record the valid range |
| Pop at the start or end of a correction | no falloff | add falloff; test entry and exit |
| Repetition shows along the walk | module period shorter than the view | lengthen the period; add variants |
| Everything is dense or nothing is | detail not tied to the frustum | density mask from visibility; corridor |
| Population looks uniform or clumped | one class, even spacing | classes with varied spacing |
| Camera move makes the scale feel wrong | scene scale inconsistent with lens or speed | check real dimensions against the lens |
| An effect swims with the camera | field attached to the camera | attach to the world |
| Late discovery that the staging fails | no early end-to-end test | thin shot at the hardest interaction |

## Completion checks

- [ ] Units, axes, handedness and the lens model are written down; scene scale agrees with lens, focus and speed.
- [ ] Landmarks, circulation, camera zones, scale, density, light and continuity are defined, and a landmark is visible from every zone.
- [ ] Key points, contacts and gaps were checked from every camera zone with the real projection.
- [ ] Camera-dependent cheats are bounded, recorded, and tested at their entry and exit.
- [ ] Detail, density and repetition follow the frustum; modules do not repeat inside the view.
- [ ] Sightlines were staged for who knows what; the reading order was prototyped.
- [ ] A thin end-to-end shot was tested early; fixes were made in causal order.

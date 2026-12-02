# Cloth Soft Bodies and Hair

> **Load when:** simulating cloth, membranes, soft bodies, ropes, hair, grains-like constraints or flexible materials

## Choose representation

- Mass-spring, PBD/XPBD, FEM/projective, rods/strands or specialised cloth/hair solvers match different stiffness/material/control needs. Choose by what the shot has to read, using the calibration fixture below as the test: mass-spring for simple sheets and ropes where a plain stretch and bend response is enough; PBD/XPBD when robust, fast, controllable cloth matters more than exact material response, because compliance is more interpretable across steps than raw stiffness; FEM or projective dynamics when the fabric must follow measured stretch, shear and bend moduli or the same swatch must hold as resolution changes; rods or strands for hair and cables, where bend and twist along the length carry the look; a specialised cloth or hair solver when it already has the collision and self-contact the shot needs. Take the cheapest representation that reproduces the swatch's stretch, bend and drape.
- Set mesh/strand resolution from deformation wavelengths, collision and render detail, not arbitrary density.
- Use rest shape/material directions where anisotropy matters.

## Model constraints/material

- Stretch, shear, bend, volume, attachment, damping, friction and aerodynamic forces create material character.
- XPBD compliance can make constraint stiffness more timestep/iteration interpretable than raw PBD projection.
- Soft-body volume/Poisson-like behaviour should match intended material.

## Handle collision/contact

- Body/self collision, thickness, friction, continuous contact and hair/cloth interpenetration are often the hardest stability issues.
- Use collision proxies where hero detail makes robust solve impractical.
- Test fast limbs, pinches, folds and resting drape.

## Art-direct safely

- Guide targets/wind/rest-shape/constraints rather than overwriting solved positions abruptly.
- Cache after body animation/contact is stable.
- Retiming caches changes apparent material dynamics; resim when physics must change.

## Failure modes to catch

- Constraint stiffness tuned without considering dt/iterations.
- High-res render mesh used directly for unstable/expensive simulation.
- Hair/cloth attachments pop under animation.
- Retimed cache expected to remain physically equivalent.

## Completion checks

- [ ] Solver/representation fits material behaviour.
- [ ] Stretch/bend/contact parameters scale coherently.
- [ ] Fast/resting/self-collision stress cases reviewed.

## Calibrate flexible material on isolated fixtures

Do not tune stretch, bend, shear, damping and contact simultaneously in the hero shot. Use a small fixture whose deformation makes one parameter family legible.

A useful sequence is:

1. **stretch:** hang or pull a strip with collision disabled and measure extension under known load;
2. **bend:** support a strip/strand and inspect curvature or sag without changing stretch parameters;
3. **shear/volume:** use a patch or bulk sample whose boundary conditions expose the intended lateral/bulk response;
4. **damping:** release a displaced sample and compare oscillation decay while leaving material stiffness fixed;
5. **attachment:** move the driver through the production acceleration range and inspect slip/pop/constraint error;
6. **contact:** only then add body/self collision, thickness and friction using fast, pinched and resting cases.

Repeat the fixture when timestep, substeps, simulation resolution or scale changes. In PBD/XPBD systems, stiffness/compliance and solver effort interact; in FEM/projective systems the same visible deformation may arise from different constitutive/discretisation choices. Judge each fixture against the real or authored swatch, not against the previous run. If the strip stretches too far or too little under the known load, fit only the stretch stiffness (or compliance) with `scripts/inverse_parameter_search.py`, its command objective running that fixture and returning the difference from the swatch's extension as `loss`, and rerun the fixture with the result; if the damping fixture rings too long or stops at once, fit only the damping rate per second the same way against the swatch's decay. Lock each result before the next step, and if a later step moves an earlier measurement, return to that fixture rather than retuning in the hero shot.

`scripts/distance_constraint_solver.py` is useful for inspecting simple pairwise PBD/XPBD distance behaviour and residuals. It is not a cloth, hair or volume solver and cannot stand in for bend, self-collision or bulk-material validation. Use its `velocity_damping_per_s` rate when testing damping, so the damping fixture stays valid when substeps change.

## Transfer simulation state to the render representation deliberately

Keep simulation geometry as coarse as the required deformation/contact wavelengths allow, then transfer its motion to the render mesh/groom with an explicit embedding, skin, cage, barycentric map or strand relation. Validate the transfer in stress poses and contacts, not only in a neutral drape.

For hair or strands, preserve root attachment and meaningful strand/group identity through resampling. For soft bodies, make sure a render-surface transfer does not conceal volume collapse or self-intersection in the underlying simulated state. If the render surface shows contact or a silhouette that the simulation does not hold (poking through the body, a fold that vanishes), check the embedding or skin weights first, then whether the simulation mesh is fine enough at that fold, and rerun the stress pose after each change.

When the transfer uses skinning weights or embedding weights, check the weights the same way a rig is checked: every influence must reference a valid driver, the weights per render vertex must be non-negative and sum to one, and the receiver's influence limit must be respected. Prune small influences only with a deliberate error trade-off, then renormalise the survivors and test the stress poses again. Unnormalised or wrongly pruned weights make the render surface swim or shrink against a correct simulation.

## Preserve attached secondary motion through performance

Cloth, hair and soft attachments are follow-through on a driven body. Separate the driver's motion from the attached response, then judge the response at starts, reversals, contacts and stops, where follow-through reads most:

- when the body stops, the attachment should continue and settle with the material's own damping, not stop dead with the driver;
- on reversals, look for detachment, penetration or excessive oscillation, and correct each at its cause: for detachment, tighten the attachment (in XPBD, lower its compliance and read `alpha_tilde` for each step from `scripts/xpbd_compliance_calculator.py`); for penetration, thicken the collision proxy against the travel per substep; for oscillation, raise the damping per second;
- check that several attachments do not swing in unintended synchrony; vary length, mass or damping so the response stays natural;
- for squash, stretch or jiggle on soft volumes, decide whether volume, projected area or an intentionally changing apparent mass is kept, and recover the rest shape on a believable time. Stretch along the force or travel direction about the contact anchor and recompute the other axes through the whole trajectory so the chosen quantity holds (a stretch of `k` along one axis keeps volume when each other axis scales by `1/sqrt(k)`, and keeps a flat view's projected area when the cross axis scales by `1/k`); limit the deformation to the region that needs it, export the result as a sequence and apply that same sequence in every pass. In a solved soft body, check the volume change at the extreme frames against the choice and adjust its volume constraint or Poisson ratio, not the render mesh. Declare any intended change of volume or apparent mass as an authored rule;
- view the most extreme simulated frames as flat silhouettes: the main masses, the gaps between limbs and the shapes that identify the design must still read there, and the path back to rest should look designed rather than left to the solver;
- check gait-driven cloth against the actual foot contacts and pelvis motion: a skirt or coat should respond to the planted foot and hip swing, not to a sliding root. This applies when the body follows a locomotion cycle (walk, run, creature gait). Before simulating, check the animation, which the character performance Skill owns: feet stay planted for their contact phase, root travel matches the stride so nothing slides, and the pelvis and shoulders counter-rotate; send a failing gait back rather than compensating with cloth or hair parameters. Start the simulation with a pre-roll through the cycle so the attachment is in its steady response at the first frame, and on a looped gait check that the response repeats at the cycle length. Hair and hoods follow head stabilisation: a head held steady over a bobbing body leaves them only their own follow-through.

When a performance is retargeted to a body with different proportions, rebuild collision proxies and attachments for the new body before resimulating. A cache from the old body cannot be reused on the new one. Check the retargeted animation first: its planted feet and hands should hold the same contact phases as the original. Copying joint rotations onto longer or shorter limbs makes planted contacts slide, and cloth driven by a sliding foot or hip swings from the wrong cause. If a planted hand or foot slides, send the retarget back to the character performance Skill with the planted points and the frames each is held, so the root and limbs are solved around those contacts and the poses and rhythm restored, rather than compensating with cloth or hair parameters, and resimulate only once the contacts hold.

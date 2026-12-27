# Phase 3: storyboard

Make visible roughs, compare them and lock the plan. It ends at the `storyboard` stop.

Make at least three visible treatments of the selected direction (thumbnails, boards, an animatic from real frames, or a rough motion sketch of the project's own subject). They should differ in mechanism (staging, point of view, literalness, construction), not finish. Build the contact sheet and show the person. Improve a weak composition here, in flat shapes, because finish and movement won't rescue it later. In `comparison.md`, record their reaction, the chosen treatment and the strange part worth saving from the rejected ones.

In the route table, **When** is `always` or the trigger that makes the route a live decision. **Raise** is the decision to put to the skill, with the reference to read for it. **Run** lists the scripts that decision drives, on real project inputs. An `always` reference is read in full; every other reference is read, or skipped with a reason in the receipt. Record every conditional route below in `project.md` as loaded or skipped, with a reason.

| When | Skill | Raise | Run |
|---|---|---|---|
| always | `experimenting-with-motion` | several visibly different roughs, the cheapest test → `divergent-visible-roughs`; animatics from real frames, the time base → `motion-sketches-and-animatics` | `animatic_strip.py build` on the real boards or frames; once the roughs move, `variant_sheet.py compare` (flags cosmetic variants) and `variant_sheet.py sheet`; `experimental_motion_builder.py` only for `glitch` on real frames, or when the direction itself is an abstract oscillator, interference or poke study |
| always, before anything is drawn | `developing-visuals` | the visual thesis, translated from the causal thesis → `visual-thesis-and-world-rules`; structural against cosmetic options, wedges → `exploration-matrices-and-style-wedges` | `exploration_matrix.py plan`, `exploration_matrix.py sheet`, `variant_board_manifest.py` |
| always, at the plan lock | `directing-motion` | the medium's feasibility on the surface → `production-feasibility-and-context` | — |
| a real trade-off between treatments remains after the hard gates | `directing-motion` | the close call → `critique-selection-and-convergence` | `direction_matrix.py analyse` |
| the piece has shots, beats or cuts | `structuring-and-editing` | animatics, rhythm of arrivals and rests → `animatic-editorial-rhythm-and-transitions` | `editorial_motion_builder.py storyboard`, `animatic_timing.py`, `staging_pattern_check.py` |
| camera or space carries the idea | `directing-cameras` | geography, camera zones, early shot tests → `spatial-model-and-staging` | `camera_path.py` |
| shots join, or the camera carries the viewer from one place to the next | `directing-cameras` | geography and direction kept across cuts and moves → `spatial-transitions-and-continuity` | `screen_continuity.py` |
| depth is built from stills or flat layers | `directing-cameras` | separating and staging the layers → `multiplane-stills-and-cutouts`; how much depth the move reveals → `parallax-depth-and-reveal` | `parallax_layers.py` |
| the space is 3D (layout, previs, blocking) | `animating-in-3d` | blocking, scale, occlusion → `spatial-blocking-and-staging`; the scene coordinate contract → `transforms-pivots-hierarchies-and-coordinates` | `camera_projection_math.py`; `coordinate_basis_convert.py` when a second package is involved |
| a character, machine or physical gag performs | `experimenting-with-motion` | preparation, exaggeration, supporting action → `characters-machines-and-physical-gags` | — |

**Lock the plan.** Write into `project.md`: the medium and renderer (on merit, from the chosen treatment, within the feasible media); the specialist selection with reasons ([choosing specialists](choosing-specialists.md)); the ledger; the Builds table, which names who builds each piece, over which phases and with which specialists ([builders](builders.md)); and which of `lookdev` and `experiment` runs first. In `comparison.md`, name the one cause, the elements that answer it and the showpiece moment ([showcase](showcase.md)), so the person approves them with the plan.

Write `08-delivery/delivery-spec.json` from the route's formats, starting from `<CM>/assets/delivery-spec.example.json`; every delivered file is checked against it. Stills go first by default for graphic, typographic, logo and illustrative linear work. Motion goes first by default for interactive, procedural, physics, performance, generative and 3D look-in-motion work. Override either default by naming the riskier unknown. Later phases may change the plan only with a recorded reason; `experiment` may reopen the medium when a physics or generative test shows it cannot hold.

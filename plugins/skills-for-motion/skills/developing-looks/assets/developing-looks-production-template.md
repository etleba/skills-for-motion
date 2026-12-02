# Developing Looks Worksheet

Fill this in for one look: a show, a sequence, a product film or a game environment. Leave a line blank rather than guessing; a blank is a test still to run. Paste numbers from the script reports, not from memory.

## 1. Thesis and conditions

- What the viewer should perceive (substance, scale, hierarchy, behaviour in motion):
- What must stay recognisable through motion, and what may vary:
- Anti-targets (three to five outcomes that must not happen):
- Falsifier (the observation that would reject this direction):
- References, decomposed by cause (geometry, value, light, roughness, pattern bands, edges, atmosphere, image treatment):
- Delivery sizes, frame rates, codecs and displays; viewing conditions (room, device, brightness):

## 2. Material families

| Family | Dominant response | Cues that carry it (from removal tests) | Roughness range | Wear logic | Hero and background variants |
|---|---|---|---|---|---|
|  |  |  |  |  |  |

- Shader ball and target geometry rendered side by side under: 
- Neighbouring pairs that must read apart, and the channels that separate them (`material_cue_lab.py regions`):
- Animated material parameters and the cause that drives each:

## 3. Light, exposure and transforms

- Diagnostic rigs (neutral broad, hard grazing, reflection-rich, low key, high key, backlit) and the narrative rig:
- Measured light ratios of the approved look (`lookdev_lab.py light-ratio`): key to fill, rim over key, stops from grey:
- Exposure; tone curve chosen and why (`lookdev_lab.py tone`, with `--match-grey`):
- Look transform (LUT or CDL file, input encoding) and display transform with its version:

## 4. Wedges

| Question | Held | Axis and values | Limit | Passing range | Failure edge | Chosen value and why | Plan file |
|---|---|---|---|---|---|---|---|
|  |  |  |  |  |  |  |  |

## 5. Texture, edges and attachment

- Band sigmas, and the share of each band surviving the delivered size (`material_cue_lab.py bands --deliver`):
- Wear causes and the masks that carry them:
- Texture space for each mark system; measured patch shift against the surface's motion (`lookdev_lab.py shimmer --align --region`):
- Grain: strength, size, temporal behaviour (static, fresh, boil), survival after the encode:
- Edge hierarchy; edge-budget concentration on the focus and the competitors quieted (`quality_diagnosis.py edge-budget`):

## 6. Motion proof and sampling

- Integrated short test (shot, the risky interactions it exercises):
- Stress conditions covered: camera translation, rotation and focal change; deformation; reveals; depth of field and motion blur; holds; the delivered encode:
- Shimmer on the proof and on the hero (`lookdev_lab.py shimmer`): fine-change p99, reversal rate, flicker:
- Supersampling factor, scaled quantities and reduction filter (`supersample_proof.py plan`, `downsample`, `phase`):
- Sample budget where the delivered image stopped changing (`supersample_proof.py converge`):
- Cost at the worst frame (time, memory, textures, passes) and the cheaper tiers with the cues each keeps:

## 7. Lock

| Locked relationship | Value or range | Why (the read it protects) | Counterexample |
|---|---|---|---|
|  |  |  |  |

- Shot controls (effect, range, reset, debug view) and override precedence:
- Declared exceptions (shot, parameter, reason, where the look returns):
- Lock spec file and `look_lock.py params` result:
- Reference frames and `look_lock.py signature` tolerances changed from the defaults:
- Pipeline changes since approval and their `look_lock.py regress` outcome (accepted or reverted):

## 8. Delivery and display proof

| Chain | 95th-percentile CIEDE2000 | Micro survival | Added ringing | Protected regions | Decision |
|---|---|---|---|---|---|
|  |  |  |  |  |  |

- Gamut: share outside the delivery gamut and the mapping chosen:
- Indexed palette (if any): frames sampled, rare states included, dither, decoded comparison:

| Viewing condition | Device and setting | Evidence file | Result (PASS / WARN / FAIL / NOT RUN) |
|---|---|---|---|
|  |  |  |  |

## 9. Commands run

Record each command exactly so the look can be rebuilt and rechecked.

- 
- 

## 10. Handoff

- Rules with ranges, reasons and counterexamples; lock spec; reference frames and signature report:
- LUTs or CDLs with input encoding; display transform and version; texture colour interpretations:
- Renderer, version, denoiser and appearance-changing settings; shader-ball and target suite renders:
- Proof sheets and `output_proof.py coverage` report:
- Untested conditions, marked NOT RUN:

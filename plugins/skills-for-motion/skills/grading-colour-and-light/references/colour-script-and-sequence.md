# Colour Script and Sequence

> **Load when:** planning how value, palette, light and focal colour change beat by beat across a strip, sequence, reel or series; reserving an accent and placing rests; placing a departure beside its baseline, a slow drift, or a motif that returns changed; reviewing shots together as thumbnails and at sequence speed; measuring finished frames against the plan; or checking that a colour's meaning holds for the intended audience.

## Plan colour by beat, not by shot

A colour script is a strip of the whole piece in which each beat carries a key value, a palette, a temperature, a light condition and, where earned, the focal colour. Each beat gets its colour from what that beat has to do, so every change has a reason and the peaks fall on the beats that need them. Shots that are each attractive in isolation, strung together, make an arbitrary sequence.

1. **Write the beats first.** Name each beat, give it a duration in frames and an `intent` that says what its colour has to do for the story or for attention. A beat with no intent has no basis for its colour.
2. **Set key, chroma and temperature per beat.** Key as Oklab lightness (0 to 1, or `low`, `mid`, `high`), chroma (about 0 to 0.37; 0.06 is restrained) and temperature (`warm`, `cool`, `neutral`, or a hue in degrees). Plan the light with it: a beat's key is mostly its light.
3. **Mark the structure.** `rest` for quieter intervals, `neutral` for passages whose chroma stays near zero, `accent` for beats that may use the reserved focal colour, `departure` for a motivated break from the baseline, `lasting` when that break becomes the new state, and a `drift` across a range of beats.
4. **Check it as a sequence.** `scripts/colour_script.py plan --plan plan.json --out strip.png --report plan-check.json` draws the strip (beat width by duration; `--px-per-frame` sets the scale) and checks it: `constant-novelty` when `--max-run` (default 4) strong changes come in a row with no rest, a strong change being an Oklab distance above `--change` (default 0.12); `accent-overused` when the accent appears in more than `--accent-share` (default 0.3) of beats; `neutral-not-neutral`; `departure-too-small` and `departure-did-not-return`; `drift-reverses` and `drift-jumps`.

The plan format is `assets/colour-script-plan.schema.json`; its example shows every field in use. Build each beat's palette and roles with `references/gamut-palettes-and-roles.md`, time the change from one beat to the next with `references/temporal-colour-interpolation.md`, and time light changes as cues with `references/light-shaping-and-separation.md`.

## Reserve the accent and give the audience rests

- **Keep one focal colour for what it marks.** Name it once as the plan's `accent` and let only the beats that need it opt in. Used everywhere, it stops marking anything; the check warns above the share you set.
- **Insert lower-density intervals.** Strong colour events lose contrast when they follow one another without pause. Place `rest` and `neutral` beats before the moments that must land, and reduce graphic accents (flares, colour pops, saturated type) while a performance is carrying the scene, so the emotion is not competing with novelty.
- **Keep at least one quiet passage.** A sequence in which every beat is strongly coloured has nothing for later events to stand out against; measured frames warn `no-neutral-passage`.

## Place a departure beside its baseline

A departure (a dream, a memory, a change of world, a moment of shock) reads only against an established baseline, so establish the baseline first and put the departure next to it.

- **Make it large enough to read.** The plan check measures the departure against the mean of the three beats before it and warns `departure-too-small` when it sits within the strong-change distance.
- **Decide whether it returns.** A temporary accent comes back to the baseline; a lasting change of state does not. Mark the second `lasting`, or the check warns `departure-did-not-return`. An exception left unmarked tends to become the new default by accident.
- **Test orientation through the transition.** Watch the cut or the transition into and out of the departure at speed: the audience should know where they are and that the change is meant. Change viewpoint, timing or visual language together with colour when the departure has to carry that much.

## Drift a tone slowly while another channel holds

A tonal drift changes a small set of cues gradually (warmth draining, key falling, chroma thinning) while another channel keeps its original register: the dialogue stays cheerful, the interface stays official, the music stays bright. The growing gap between them is the effect.

- **Choose one channel and one direction.** Give the plan a `drift` with `from` and `to` beat indices, a `channel` (`key`, `chroma` or `temperature`) and a `direction` (`lighter`, `darker`, `more`, `less`, `warmer`, `cooler`). The check warns `drift-reverses` if a step goes the wrong way and `drift-jumps` if one step is more than 2.5 times the mean step, since that step reads as an event.
- **Control strength, accumulation and ambiguity.** Each step should be below what a viewer notices between adjacent beats while the total is unmistakable by the intended beat. Use `scripts/deltae_sequence.py` on sampled beat colours to see each step and the total path length, and decide where the audience should first notice.
- **Keep the held channel truly unchanged.** If it drifts too, the contrast disappears.
- **This is an authored treatment of fiction.** It works on a story the audience has chosen to watch; it is not a way to steer real users of a product without their knowledge.

## Return a motif in a changed context

A colour, a light or a lit object that returns can recall an earlier moment and change its meaning: the lamp from the opening, now cold; the red of the call, now on the arrival.

- **Keep enough of its form to be recognised**: the hue, the shape of the light, the framing or the object. Change its relationship, consequence or emotional reading, not its identity.
- **Track it.** Name it in the plan's `motifs` (read by `compare`), or pass `--motif name=#hex` to `extract` or `compare`; each beat reports `motif_share`, the fraction of the beat's pixels within an Oklab distance of 0.06 of that colour, so you can see where the motif enters, develops and retires.
- **Check that the callback is noticed without explanation.** Show the sequence to someone who has not read the plan; if the return needs a line of dialogue or a caption to be understood, strengthen the shared form.

## Review at every scale

A decision that improves one frame can weaken the shot, the sequence or the world it recurs in. Judge it at each scale in turn, and follow what each cue does over the piece: where it enters, how it develops and where it retires.

1. **Frames together.** `scripts/colour_script.py thumbs --frames renders --beats beats.json --values 4 --out sheet.png --report thumbs.json` lays one thumbnail per beat beside its value groups (lightness posterised into `--values` groups shared by every beat, so they compare) and a squinted version (`--squint`; blur sigma is width divided by it). Side by side, repeated staging, a focal point stuck in one corner and beats of the same value stand out. `one-value-dominates` warns when one group fills more than 80 per cent of a beat, where the hierarchy may rest on texture rather than masses. `--beats` is a JSON list of `{name, start, end}` frame ranges (end exclusive); `--every N` cuts a beat every N frames instead.
2. **At sequence speed.** Play the strip and the cut together. Relationships that a contact sheet hides (a focal point that jumps across the frame at every cut, a key that pulses, an accent that flickers in and out) appear only in time.
3. **Shot and sequence.** Read the extracted strip against the planned strip (below); a shot that is right alone but breaks the run of keys or temperatures goes back to the grade.
4. **The recurring world.** For a series, a brand world or a returning location, keep a strip per episode or spot and compare them: the world's baseline should hold while each instalment's departures stay its own.

## Measure the finished frames against the plan

- **Extract.** `scripts/colour_script.py extract --frames renders --beats beats.json --palette 5 --motif lamp=#f2b134 --out measured.png --report measured.json` reports per beat an area-weighted Oklab palette, the key (median lightness) and its 10 to 90 per cent spread, mean chroma, the cast (warm or cool, with its hue and strength), whether the beat is neutral, and each motif's share; it draws the measured strip.
- **Compare.** `scripts/colour_script.py compare --frames renders --plan plan.json --out compare.png --report compare.json` cuts the frames into beats by the plan's durations (they must add up to the frame count), then warns `key-off-plan` beyond `--key-tolerance` (default 0.08 L), `temperature-off-plan` when the cast is more than 60 degrees of hue from the plan, `accent-missing` where a planned accent covers under 0.3 per cent of the beat, and `accent-unplanned` where the accent covers more than 1 per cent of a beat that should not have it. `--accent #hex` checks an accent the plan does not name.
- Frames are read as encoded sRGB, or linear for `.hdr` and `.npy`; measure the delivered picture through its view transform, not raw renders, or the comparison judges a picture nobody will see.

## Test what a colour means to this audience

Perceptual structure (value contrast, chroma contrast, warm against cool, a colour that recurs) works for nearly everyone; learned meaning does not. Red reads as danger, luck, celebration or a political side; white as purity or mourning; green as safety, money or a faith, depending on the audience.

- When a palette borrows a symbol or a cultural association, say which meaning is intended and for whom, and check it with people from that audience.
- Keep the structure carrying the story if the borrowed meaning fails: a beat that depends on knowing that a colour means mourning should still work as a darker, quieter beat.
- Do not take a sacred, national or community colour system out of its context without understanding what it signals there.

## Failure modes to catch

- Beats coloured for their own beauty, with no `intent`, so the sequence changes without reason.
- Strong change after strong change with no rest, so the beat that matters arrives with no contrast left.
- The accent in every other shot, so it no longer marks anything.
- A departure too close to the baseline to read, or one that never returns and was never meant to last.
- A drift that wobbles or takes one large step, so the audience notices it at the wrong moment, or a held channel that drifts too.
- A motif that returns so changed nobody recognises it, or one that needs a caption to land.
- Shots approved one by one at full screen and never seen as a strip or at speed.
- Raw renders measured instead of the picture through its view transform.
- A borrowed colour meaning assumed to be universal.

## Completion checks

- [ ] Every beat has a duration, a key, a temperature and an intent, in the form `assets/colour-script-plan.schema.json` describes.
- [ ] `colour_script.py plan` was run, and every warning was fixed or kept with a reason.
- [ ] The accent is reserved, rests and at least one neutral passage sit before the beats that must land, and departures are marked `lasting` or return.
- [ ] Any drift moves one way in even steps while the held channel stays unchanged.
- [ ] Thumbnails and value groups were reviewed side by side, and the cut was watched at speed.
- [ ] `extract` or `compare` was run on frames through the delivery view transform, and off-plan beats were either corrected or the plan was updated with the reason.
- [ ] Motif returns and borrowed meanings were checked with viewers who had not read the plan.
- [ ] Every command above was checked against the script's `--help`.

# Broadcast Package and Ident Systems

> **Load when:** you are designing or delivering a family of branded motion: opens, channel idents, stings, bumpers, lower thirds, endboards, promo transitions; protecting space for footage and copy; localising; making templates; running idents live; or conforming a package to a changed cut.

A package is a grammar that survives different durations, shapes, copy and footage. One beautiful ident that cannot scale into a family has not solved the problem.

## 1. Define the grammar, then the family

- **Shared grammar.** Name what every asset shares (timing character, camera, type, modular geometry, material, rhythm, restraint) and where each format deliberately differs (an open is leisurely, a bumper is brisk, a lower third is quiet).
- **Variation axes.** Make the family from a few controlled axes instead of copies. One generator: tag spatial groups and time phrases, assign transformations to each group and phrase combination, vary parameters across the generated sequences, and check collisions and unwanted emergent synchrony (two elements landing together by accident). Build the variants, then run `scripts/signature_timing.py compare` against the reference variant to see which relations moved.
- **Pattern fields.** A repeated decorative field can carry secondary clues that reveal a contradiction across opening, progression and ending, but only when the clue is controlled; otherwise it is wallpaper. Control a clue by giving it one beat in each part (planted in the opening, changed in the progression, paid off at the ending) and keeping it below the primary read until the payoff; check with someone who has not seen it that they notice the contradiction by the ending and did not lose the main read before it.
- **Series.** In an ident series, change one consequential feature on each return so viewers compare attempts and anticipate the next, and decide when to escalate, reverse or stop before repetition wears out. A callback motif returns in a changed context with enough of its original form to be recognised and a changed relationship or consequence.
- **Endings.** End on an open movement or question when the asset leads into content; end resolved when it is a lock-up. Keep enough orientation for what follows to make sense.

## 2. Temporal structure with handles

Build assets from reusable beats: establish, reveal, content window, brand lock, transition, exit. Define edit and trim points and the duration range each asset accepts, and leave handles at each end. Keep title-safe and action-safe regions in mind throughout. The shortest versions follow the short-forms reference: start at the signature.

## 3. Footage and content come first

- **Roles of mark and type with footage.** Choose overlay, embedding, interlock or transformation and keep the matching conditions: separation for overlay, perspective and occlusion for embedding, shared edges for interlock, continuity of shape for transformation.
- **Protect regions.** Reserve empty space for footage, copy and reading rests. Space that feels accidental, or is filled before it can serve a beat, signals a layout that was not designed.
- **Scale roles.** Give each lockup element a distinct scale role and animate promotion or demotion only when hierarchy, perspective or state changes justify it. Constant zooming confuses relative importance.
- **Robust treatments.** A device that works only on dark footage is a defect. Test over light, dark, busy and flat sources. Provide a fallback when keying, tracking or depth information is unavailable.

## 4. Stress the system

Test the conditions most likely to break it: the longest and shortest names, dense information, several languages, sponsor and legal lines, last-minute replacement footage, muted playback, frame-rate standards, and web derivatives.

For languages, recompose translated phrases and retime reading and speech emphasis independently, using script-appropriate line breaks, containers and direction. Test expansion, contraction, numerals, names and punctuation in context, and give each localised lockup its own hold so it can be read.

## 5. Sound

Choose the relation between sting and picture (synchrony, anticipation, counterpoint, silence) and compare phrase-level alternatives. Ship the audio sting with the masters, and make sure the muted version still identifies the brand.

## 6. Live playout

An ident played live is a recoverable system, not a clip:

1. Define cue states, transitions, guards and priorities.
2. Choose the authoritative clock or timecode and the synchronisation tolerance.
3. Decide what happens when a cue arrives early, late or twice, and make retriggering idempotent so a double trigger does not double the animation.
4. Give the operator visible feedback, a manual override, a safe reset and a reconnect policy.
5. Rehearse both normal and failure paths on the real playback and display hardware, measuring latency and jitter.

## 7. When the cut changes

A package placed in an episode must follow the edit. Establish the exact cut or version identity; the rational frame rate including drop and non-drop timecode; whether ranges include their last frame; the referenced media and handles; and stable shot or clip ownership. Read the old and new cuts, diff them into trims, moves, replacements, retimes, inserts and removals, migrate each owned animation or cue to its correct range, then turn over and check boundary frames, handles, burn-ins, and colour and audio assumptions against the exact conformed cut. `scripts/delivery_variants.py inspect FILE` reports the real frame count, duration and frame rate of each delivered file, which is where a conform error shows first.

## 8. Operational delivery

Provide controls for the production team that expose copy, duration and layout while protecting the relationships the system needs. Package masters, mattes, alpha, handles, audio stings and version identifiers together. Describe every file in a delivery manifest and run `scripts/delivery_variants.py check MANIFEST.json`; the manifest format and the duration by aspect matrix are in the delivery reference.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| A beautiful ident that will not scale | one fixed timeline | rebuild from beats with handles |
| Copy or footage geometry hard-coded | one example baked in | stress with the longest and shortest content |
| Works only on dark footage | treatment depends on the source | test over light and busy sources |
| No trim-safe points | no editorial structure | add handles and hold points |
| Two elements always land together | accidental synchrony in generated variants | check the group and phrase offsets |
| Double animation on a live trigger | cue not idempotent | guard retriggers and add a reset |

## Completion checks

- [ ] Shared grammar and per-format differences are written, and variation comes from named axes.
- [ ] Beats, handles, safe areas and duration ranges are defined.
- [ ] Longest, shortest, localised, dense, light and dark cases were tested.
- [ ] Live cues, if any, are guarded and rehearsed on the real hardware.
- [ ] Masters, mattes, alpha, handles, audio and versions are packaged and checked.

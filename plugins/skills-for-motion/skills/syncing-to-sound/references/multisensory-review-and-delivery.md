# Multisensory Review, Accessibility and Delivery

Use this reference when the channels have been authored and need to be reviewed as a combined experience, made robust to unavailable modalities, conformed to an edit, or delivered through a player/device that can alter timing.

## Review channels independently before the composite

Run the useful isolation tests for the job:
- picture/motion with added sound muted;
- audio/speech without relying on the picture;
- haptics disabled;
- captions/transcript or audio description as the primary information route;
- reduced/static motion where required;
- noisy or silent environment when speech/audio usability depends on it.

The purpose is not to make every channel individually complete. It is to find accidental dependencies: a visual state that only makes sense because of a sound, a spoken instruction that refers to an invisible cue, or a haptic confirmation with no fallback.

## Review the combined hierarchy

Then play the complete sequence and ask:
1. Which event wins attention at each dense moment?
2. Are supposed single events sufficiently coherent across image, sound and haptic feedback?
3. Are independent/counterpoint channels still intelligible rather than merely misaligned?
4. Do speech, captions and moving type create competing reading tasks?
5. Do silence and lower-density intervals restore contrast?
6. Does repeated playback change annoyance, comprehension or recognition?

Do not use one aggregate "quality" score to erase a critical information/access failure.

When the work claims an experience or usability improvement, define an observable signal and a task/usage outcome that can actually change the design. Pair direct experience assessment with task behaviour where both matter, and reject a proxy that improves when the underlying task or access path becomes worse.

## Accessible sensory alternatives

Preserve the useful meaning or state through an appropriate alternate route:
- captions/transcript for spoken content and meaningful non-speech audio;
- audio description or textual equivalent for important visual action/state;
- stable visual/text confirmation for haptic-only feedback;
- alternative input for speech interaction;
- reduced/static presentation for motion that should not be required to understand or operate the result.

An alternate presentation may communicate the same result differently. It does not need to imitate every decorative temporal detail.

## Loops, entrances and persistent states

Separate a one-time entrance from a repeatable idle segment when the host supports that playback model. Define the handoff state and what happens on restart/interruption.

For loops, inspect period/phase, seam, repeated focal events and all continuing channels. Audio can loop, continue independently or remain one-shot. A static fallback should represent the settled meaning, not an arbitrary first frame.

Bound repeating decorative or process motion by the state that actually owns continuation: elapsed time, iteration count, visibility, input/process state or another explicit condition. Define restart/resume behaviour and settle to an informative stable state when the continuing animation no longer represents continuing work.

For time-sensitive displays, distinguish animation-relative time from authoritative wall/transport time and restore the latter on resume.
## Editorial reconform

When `structuring-and-editing` supplies a changed cut, establish exact cut/version identity and rational frame/timebase semantics before migrating audio-owned work. Read each frame rate as a rational (29.97 is 30000/1001, not 30), say whether timecode is SMPTE drop-frame or non-drop, and say whether each out point is the last frame included or the first frame excluded; a mistake in any of these moves every cue after it by a frame or more. Take the clip, track, marker and retime list from the exchange file `structuring-and-editing` supplies and attach each cue to its clip. After migration, check the first and last frames of each affected range, the handles, any burn-in timecode on the review copy, and the audio start offset and sample rate against the exact conformed cut; colour assumptions belong to the colour Skill.

For each changed shot/range inspect:
- trim or extension;
- move/reorder;
- replacement;
- retime;
- insertion/removal;
- transition/handle change.

Migrate cues by shot/event ownership, not by a global timeline shift. Recheck speech breaths, impacts, motif callbacks, loop seams and audio assumptions at every affected boundary.

## Exposure/timebase quantisation

When motion arrives as an exposure schedule, require explicit presentation intervals, monotonic boundaries and the intended total duration before aligning audio-owned cues. Preserve held states and important transition boundaries; merge unchanged exposures only when doing so does not alter the delivered timing relation.

When continuous or high-resolution cue timing must be represented on a coarser frame/delay timebase, preserve important boundaries and distribute unavoidable quantisation error rather than repeatedly rounding each duration independently.

Compare requested and decoded timing. The target player may impose minimum delays, frame-rate conversion or scheduling behaviour that invalidates the source timeline.

## Reel and media assembly

When completed scenes/stills are assembled into a reel, preserve their meaningful holds and source timing. Include a closing transition only when repeat is intended.

If source audio is present, decide whether it travels with each scene, bridges scenes, is replaced by one continuous score, or is intentionally omitted. A visual-only reel operation must not silently discard meaningful audio and still be called equivalent delivery.

## Final playback validation

Test the final encoded/muxed output in the target player/host when timing matters. Inspect:
- actual duration and seek behaviour;
- first-play and mid-loop entry;
- audio/video sync after encode;
- caption/subtitle timing where used;
- looping and end state;
- pause/resume or background suspension;
- device/route changes for audio/haptics where relevant;
- colour/alpha/theme only when they materially affect the audiovisual cue.

A valid file is not proof of the intended experience. Conversely, a visually convincing authoring preview does not prove the delivered player uses the same clock or delay semantics.

## Production handoff

Use `assets/multisensory-cue-map.schema.json` for machine-consumed shared cue timing and `assets/syncing-to-sound-production-template.md` for a human production handoff.

Preserve concrete source/cue IDs, timebase, target offsets, descriptor settings, sound roles, speech anchors, haptic assumptions, accessibility alternatives and known delivery risks. Omit anything that does not change how the work is made or played back.

Stop when the final delivered representation has been checked at the conditions that can materially change sensory meaning, and any unavailable device/host validation is explicitly outstanding.
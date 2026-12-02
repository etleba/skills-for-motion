# Rhythm, Beat, Density and Cue Mapping

Use this reference when musical structure, editorial rhythm, repeated events or several concurrent sensory cues determine motion phrasing.

## Build hierarchy before a beat grid

List the events that matter to understanding, action or emphasis. Rank them before assigning sound. A secondary decorative accent should not receive the strongest sonic cue merely because it lands on an easy beat.

For each event record:
- identity and channel owner;
- event time or interval on the common clock;
- narrative/informational importance;
- candidate musical relation such as beat, subdivision, phrase boundary, syncopation or silence;
- whether the event may move, and by how much;
- what other events compete at the same moment.

Use `scripts/beat_grid.py` only when a constant tempo and meter are genuinely the useful reference. Declare the beat unit as well as BPM and beats per bar, because the same numeral is ambiguous across quarter-note, eighth-note and other counting conventions. A tempo map, performed rubato or edited score requires authored markers or a more capable music timeline rather than forcing one BPM.

## Phrase before micro-sync

Start at the largest rhythmic unit that changes the read: section, phrase, sentence, action, reveal or edit. Then decide which local beats deserve coincidence.

Useful relationships include:
- pulse reinforcement for repeated or process-like motion;
- syncopation when an off-beat event should feel active or surprising;
- accelerando/ritardando in the visible phrasing when the score actually changes density or pace;
- held visual or sonic beats that create expectation;
- connected versus separated phrases through overlap, silence or release.

Do not make every property respond to every beat. A coherent group can share one phrase while its components retain different start times, stiffness and settle behaviour.

## Control density and contrast

Map information arrivals, visual accents, sound accents, cuts, transitions and holds on one timeline. Find stretches where strong events accumulate without recovery.

Reduce competing accents or insert lower-density intervals when every channel is continuously active. Stillness and silence are active compositional choices when they restore hierarchy. Before cutting, separate the density the content needs (cues that carry a fact, a state change or a warning) from the density the presentation added (accents placed because a beat, a grid or an effect produced them), and thin the second set first. Check by showing the reduced version to someone who has not seen it and asking what happened and in what order: if they report the same content as from the full version, the removed density was presentation; if something is lost, restore the cue that carried it.

For concurrent panels, speakers or objects, choose a lead relationship. Sound may follow one focal panel, spatially separate streams, bridge a handoff or remain absent from secondary activity. Equal sonic treatment creates the same uncontrolled scan problem as equal visual weight.
## Inspect overlap as a temporal relationship

Use `scripts/cue_map.py` to sweep declared intervals and instantaneous events. Inspect peak concurrency and the actual active cue identities during overlap spans.

Concurrency is not automatically a defect. A kick, impact flash and haptic pulse may deliberately form one event. The defect is competing independent cues that obscure the intended hierarchy or become exhausting through repetition.

Touching intervals and zero-duration event markers need explicit semantics. Treat an event marker as an instant, not as a malformed interval. For repeating tracks, inspect a declared observation window rather than pretending an infinite repetition has one finite end.

## Event fields and irregular source rhythm

When source activity itself supplies cadence, compare more than one time window. Distinguish bursts, quiet periods, recurrence and missing observation before turning them into musical or motion rhythm.

An event field can show real marks along time. Aggregate only when marks cannot be resolved at the delivered size. No event and no observation are different states.

## Sound-driven procedural and cache handoffs

When sound drives particle, fluid or other procedural motion, Audio owns the descriptor, cue timing and response bandwidth. The procedural/type owner still owns simulation behaviour, clustering, legibility and the stable readable or terminal state. Pass a bounded audio control or selected event stream rather than treating the waveform itself as geometry. For lettering that emerges from a sound-driven pattern, keep two controls apart: an authored progress curve that decides when the pattern resolves into the title, and the followed audio value (`scripts/multisensory_motion_builder.py reactive`, with `--gain` and `--gamma` bounding its range) that only drives the pattern's energy until then, tapering to nothing as progress reaches the settle. The scripts here measure energy and onsets, not pitch or spectrum, so a pattern that should follow pitch needs authored values. If the title is unreadable on a quiet passage or scatters on a loud one, the audio is still deciding legibility, so move the resolve onto the progress curve. Check by rendering the same shot with the audio muted: the title must resolve on the same frame.

If a cached simulation is retimed, consume its remapped contact, release, arrival or other event times as new anchors. Re-evaluate the sound relationship against those remapped events; do not stretch or shift audio blindly when the cache owner has changed topology, contacts, interpolation or source-time availability.

## Repetition, loops and return

For periodic motion, declare period and phase. Check all channels that participate in the loop, not just the visible endpoint. The audio may:
- share the period;
- loop at a compatible longer period;
- continue independently as ambience;
- play once over a repeating visual idle;
- deliberately restart with a narrative reset.

A few co-prime durations still realign at a finite common period. Do not describe them as never synchronising.

Watch several cycles in the actual context. If repeated focal events become tiring or delay use, shorten, quiet, rephase, stop or replace the nonessential cue while preserving the stable informational state. When a story needs a repeated event broken (a routine with a visible promise that a want or an obstacle cannot fit), keep the repeated sound intact through each attempt and change one element each time, such as an entry that arrives late, a layer withheld or a figure that fails to resolve, so each repeat makes the contradiction audible without a new sound. Choose the last beat on purpose: restore the original sound, transform it, or expose the form by withholding the part that always completed it. Check that the first two repeats are alike enough for the third change to be heard as a change.

## Bounded cue alignment

`scripts/cue_sequence_optimizer.py` can move authored events toward supplied cue times within per-event limits. Use it only after deciding which events are legitimately movable. Inspect its reported order crossings and reject a result that changes the causal or reading sequence.

`scripts/event_alignment.py` can compare two event sequences with an explicit gap cost and optional label penalty. It is a sequence alignment aid, not a perceptual sync threshold or proof that matched labels describe the same event.

Stop when the phrase hierarchy, movable events, overlap intent, repetition behaviour and any beat relationship are explicit enough that further grid refinement would not change the motion decision.
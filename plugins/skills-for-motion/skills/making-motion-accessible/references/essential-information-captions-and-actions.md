# Essential Information, Captions and Actions

> **Load when:** information, state or a control reaches people only through motion, sound, colour or a transient effect; when captions, a transcript, audio description, alt text for an animated image, a text equivalent of a chart or an alternative way to act has to be written, timed or checked.

## Find what must reach everyone

List the information people need to understand state, result, instruction, warning, navigation and the availability of actions, and separate it from expressive decoration. Do not encode an essential fact only through direction, speed, a colour shift, a sound or a transient effect. Give essential controls and statuses a persistent or recoverable form. For each essential item decide the carriers (visible text, a shape or position, a programmatic name or state, audio, haptic) so that losing any one channel loses nothing. `scripts/equivalence_manifest.py channels.json` takes the requirements (fact, action, outcome) and the channels that carry them and reports each requirement missing from a required channel and each essential requirement carried by only one class of channel. It checks a declared table: switch the channel off and do the task to know it works.

## Captions and transcripts

Give faithful captions or a transcript for dialogue and for sound that carries meaning, whenever expressive typography cannot carry them reliably. Treat picture, caption and title as separate reading tasks that compete for the same eyes.

- Keep caption timing aligned with the speech or event and leave enough stable time to read; place captions on a protected area (backplate, outline, composition) instead of moving them to dodge the picture; do not apply kinetic treatment that harms reading when the caption exists for access.
- `scripts/caption_text_timing.py captions track.srt` (SRT, WebVTT or JSON cues) reports characters and words a minute per cue, duration, line count and length, overlaps and tight gaps. The limits are production guidelines, not WCAG numbers: `--max-cps 20 --min-duration 1.0 --max-lines 2 --max-line-chars 42 --min-gap-ms 80`. Set them for the audience; children, second-language readers and dense content need lower speeds.
- `--audio talk.mp4` (a WAV, or anything ffmpeg can decode) finds speech onsets with an energy detector and reports the median offset of caption starts and the cues that drift. It is approximate: use it to find a constant lag or a drifting track, and confirm by watching.
- Identify speakers and sound sources when they are not obvious. When a voice is doubled, layered or offset for effect, check that the words stay intelligible in mono and stay in step with the visible speakers; identical delayed copies can comb-filter, and offset alone does not make a voice sound different.
- **Pivots.** When a word turns the meaning of a line (a pun, a reversal, a callback), time the caption so it neither shows the pivot before it is spoken nor hides it afterwards. The pivot may sit in a different place in each language.
- **Words and picture.** Compare proposed dialogue, captions and narration with what the picture already shows. Remove explanation that repeats the image, or choose a complementary or contrasting role on purpose; test with each channel muted. This does not make a silent story: essential speech and descriptions legitimately carry what the image cannot.

## Audio description and text equivalents of action

Make important visual action and state available through audio description or a text equivalent that says what changes and why it matters, not an inventory of effects. Fit spoken description around dialogue and meaningful sound. `scripts/caption_text_timing.py description plan.json --wpm 160` takes the programme length, dialogue and sound intervals and the descriptions with their start times, finds the gaps, and reports for each description whether it fits, how many words would fit, and the nearest gaps that could hold it. When the gaps cannot carry the meaning, use extended description (pause the picture while it is read) or a text alternative in place; do not cover essential sound. Where an instructional or narrative film leans on visual information, a transcript with key frames serves offline review.

## Text alternatives for images and animated images

A text alternative says what the motion's subject, action and result are, or, when the image is a link or control, where it goes or what it does. It does not list texture, particles or every decorative beat.

- A status or result image must agree with its text and its real destination. A seal-like image or authoritative wording cannot turn a narrow observation into a broader fact.
- Decorative images take empty alt text. Long or complex information goes in adjacent text, with a short alt text pointing to it.
- Avoid file names, "image of" openings and anything the surrounding text already says.
- The alt text belongs on the image element. Verify the boundary: an external SVG's internal title or description may not become the host image's accessible name.
- `scripts/inclusive_motion_builder.py snippet --animated a.gif --static still.png --alt "Open the build report: 2 passing, 1 failing" --link URL` writes the `<picture>` markup with a reduced-motion source, escapes the attributes and warns on a missing or file-like alt, an alt that names no action for a link, a very long alt, and a static file that is itself animated or a different shape.

## Machine-readable codes

A QR or similar code is a discovery or transfer operation. Keep a decodable still version, give the destination or action as text beside it, never animate the code, and decode the delivered file to confirm the payload. An animated code-like texture does not perform the operation.

## Alternatives for data forms

A chart's text alternative carries the answer to the question the chart was made for: values, units, denominators, scale and the interval, in an order that matches the reading, and what is missing or unknown. Small forms need the same care at small size.

| Form | What the alternative must say |
|---|---|
| any chart | the question answered, the main values with units, the scale, the interval |
| data states | which values are empty, unavailable, stale, partial, extreme or redacted, kept apart from zero |
| sparkline or time series | trend, extremes, interval, gaps; whether lines between points are drawn or measured |
| calendar field | value per date, which dates are missing, scale and interval; unavailable is not zero |
| status matrix | each cell as supported, unsupported, failed or unknown, in words or pattern, with its row and column |
| staged process | each stage's state (active, complete, failed, skipped, unavailable) and what moves it on; equal segments do not mean equal work |
| change against a baseline | baseline, interval, sign, units, and whether absolute or relative |
| part to whole | the whole, order, rounding, small parts and missing categories |
| threshold or band | the boundary, its meaning, which side the value is on, out-of-range and unknown cases |
| event marks | counts and gaps; no event is different from no observation |
| distribution | shape conclusion (modes, tails, outliers), sample size and range |
| estimate with uncertainty | the interval's definition and bounds, stated in words, not by colour alone |
| state over time | durations and unknown spans, brief interruptions that matter |
| rolling ratio | numerator, denominator, window and its limits |
| total and subgroups | the relevant qualification and each group's identity and size, so an overall trend does not hide a group |
| multi-system stages | which stages the viewer cannot see, delayed or not recoverable, and what tells them |

## Keep the same actions in every mode

Reduced and static modes expose the same primary actions, cancel and retry paths and completion states. Keyboard and focus behaviour must not depend on an animation event that disappears when motion is removed. Use programmatic names and states wherever visual state alone is not enough. A hidden or staged control keeps its existence discoverable and recoverable if a reveal is missed.

- **Feedback channels.** Decide whether feedback is peripheral or focused by urgency and the action needed, provide a clear escalation or inspection path when a quiet status becomes important, and keep a useful path if a sensory channel is unavailable. Haptics are an optional second channel with a visual cue, calibrated on the real device and under the user's control; sound is likewise never the only sign of an error.
- **Errors.** Explain the problem next to the affected content, keep the input, say what can happen next, and match intensity to severity. A shake or a flash alone does not tell anyone what to do.
- **Field feedback.** Show validation when a completion or submission event makes it interpretable, in readable text, without erasing input or interrupting entry.
- **Permissions.** Ask for a device capability in the context of the action it serves, explain the resulting state, and keep a denial, cancel and retry path in text. Do not imply that permission was granted before it was.
- **Voice interaction.** Offer a voice path where people may not be able to touch or see the screen or have their hands occupied. Show its state at every stage (listening, what was heard, the response) visibly or through another perceivable channel, let people correct a misheard request before it acts, and give every voice action an alternative input path, because speech fails for some voices, languages and noisy rooms. Test with accented, quiet and interrupted speech and with background noise.
- **Choices and consequences.** In interactive stories make the consequence of a choice perceivable through the channels available, and do not promise a consequence that the system never delivers.

## Test the fall-back and the failure

Test with audio muted, media missing, the animation failed, scripting off where relevant, zoom, long translated text and reduced motion. A failed effect must not take the underlying message or control with it. Keep assistive-technology claims apart from visual inspection: say a screen reader was tested only if one was.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| a warning exists only as a shake or flash | motion carries the message | add text and a persistent cue |
| captions animate so readers cannot finish | expressive treatment on an access track | calm the track, keep expression elsewhere |
| captions lag the speech by a constant | track offset | shift the whole track; check with `--audio` |
| description covers dialogue | gap too short | cut words, move, or extend |
| alt text is a file name or says only "chart" | alt written from the filename | state subject, action and result |
| button available only after an animation event | action bound to animation | bind to state |
| table lists the same labels in every column | coverage mistaken for equivalence | do the task with a channel off |

## Completion checks

- [ ] Every essential fact has a stable, non-motion carrier in at least two kinds of channel.
- [ ] Primary actions, cancel, retry and completion stay available in every motion mode.
- [ ] Captions, descriptions and alt text were timed and read against the real content.
- [ ] Charts and compact forms have alternatives that carry values, units, denominators and unknowns.
- [ ] Screen-reader and other assistive-technology claims name what was actually tested.

# Phase 1: brief

Gather the language, structure, assets, activity and story material, and check your reading of them with the person. It ends at the `brief` stop.

Fill the card from the user's prompt and mark each field stated, inferred or missing. Inventory everything supplied: words (script, copy, product docs, a repository's README), structure (duration, states, screens, beats), assets (marks, fonts, footage, audio, data, earlier motion), activity (what actually happens: data changes, user actions, events) and story material. Keep what was observed, what is interpretation and what is invented in separate columns of `ingredients.md`.

In the route table, **When** is `always` or the trigger that makes the route a live decision. **Raise** is the decision to put to the skill, with the reference to read for it. **Run** lists the scripts that decision drives, on real project inputs. An `always` reference is read in full; every other reference is read, or skipped with a reason in the receipt. Record every conditional route below in `project.md` as loaded or skipped, with a reason.

| When | Skill | Raise | Run |
|---|---|---|---|
| always | `directing-motion` | audience outcome, causal proposition, story destination → `brief-and-causal-concepting`; subject language and observed-versus-invented grounding → `subject-research-and-language` | `subject_language.py extract` on the supplied text; `reference_ledger.py` when supplied assets carry use limits |
| a mark, symbol or brand identity is involved | `animating-logos` | authoritative assets, rights, type licences → `brand-intake-and-subject-language` | `repository_signal_extract.py` on a repository or document folder; `svg_mark_inspect.py` on supplied marks |
| real data drives any part of the piece | `animating-data` | keys, joins and how each entity changes → `data-identity-and-correspondence` | `data_join.py`; `data_summaries.py` for any summary the piece will show |
| a voice-over or other speech is supplied | `syncing-to-sound` | speech, phrase and caption timing → `speech-voice-and-type-timing` | `audio_motion_lab.py` on the WAV (convert MP3 or AAC to PCM WAV first, and record the conversion) |
| music or a sound cue is supplied | `syncing-to-sound` | descriptors, onsets and follower behaviour → `waveform-envelope-and-dynamic-cue-analysis` | `audio_motion_lab.py` on the WAV |
| supplied fonts or copy will be set in motion | `animating-text` | actual face selection, metrics, numerics → `message-hierarchy-and-motion-ready-type` | `font_probe.py` on each supplied font |
| still frames, plates or rendered sequences are supplied | `compositing-and-encoding` | what each file really is → `render-diagnostics-rollback-and-qc` | `sequence_qc.py inspect` on image files, `sequence_qc.py frames` on sequences |
| any media is supplied (footage, renders, sequences, GIFs, SVG, audio) | `coordinate-motion` | what each file really is, and the duplicates, mixed or variable rates, gaps and missing tags across them (Working practice) | `footage_probe.py` on all of them in one run, with `--md` `--output 01-brief/footage.md`; a supplied edit's exact rate and timecode are often the time authority |
| a supplied edit or reel will be cut into, matched, reconformed or replaced | `coordinate-motion` | its cut list, shot lengths, holds and dissolves, and both sides of every cut | `cut_detect.py`, then `review_sheet.py` with `--cuts` |
| supplied sound, or a supplied edit with sound | `coordinate-motion` | level, true peak, silence, channel faults and length against the picture | `loudness.py` |
| physical captures are supplied (stop motion, pixilation, drawing under camera) | `animating-frame-by-frame` | numbering, camera settings, exposure, focus, misfires and repeats → `stop-motion-capture-and-registration` | `capture_check.py audit` |
| supplied footage needs a visual survey | `developing-visuals` | contact sheets of existing assets → `contact-sheets-and-asset-selection` | `contact_sheet.py sheet --video`, `contact_sheet.py select` |
| many references or existing visual assets are supplied | `developing-visuals` | contact sheets of existing assets → `contact-sheets-and-asset-selection`; analysing references → `reference-analysis-and-defixation` | `contact_sheet.py sheet` |
| the piece must tell a story or explain something | `structuring-and-editing` | story question, causal scenes, stories from data → `premise-causality-and-story-question` | — |

Note in `ingredients.md`, for anything physical or technical in the piece, how it really goes: the order of the work, what holds what, what comes off first, what it sounds and looks like. Name the source. The showcase test on trade detail is answered from these lines, and people in the trade spot a wrong one at once.

Draft the specialist selection into `project.md` with [choosing specialists](choosing-specialists.md), marked provisional. Then send the person `interpretation-check.md`, in one batch of one-line questions, and correct any misreading before `arc`.

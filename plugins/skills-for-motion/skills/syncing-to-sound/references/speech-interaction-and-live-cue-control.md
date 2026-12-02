# Speech Interaction and Live Cue Control

Use this reference when speech is an input to an interactive system, or when audio/visual/haptic cues are driven by live transport, show control, presenter action or other recoverable realtime state.

## Speech interaction is a state path

Use speech input only when it suits the language, environment, privacy/permission conditions and task. Voice-first is not audio-only and is not universally easier than touch, text or another input.

Represent the useful path explicitly. Typical states include:
- unavailable or permission-needed;
- ready/idle;
- listening;
- interpreting/recognising;
- confirmed interpretation;
- ambiguous/needs correction;
- responding/acting;
- recoverable error;
- cancelled.

The exact names can differ, but the audience must be able to distinguish listening from interpretation and a confirmed action from an uncertain hypothesis.

## Permission and readiness

Request microphone or speech capability in the context where it is needed. Explain what will happen and expose denial/cancel/retry behaviour. Do not show an active listening animation before permission and actual capture readiness exist.

Provide another usable input route. The alternative should perform the same essential job rather than merely tell the person to enable speech.

`scripts/speech_interaction_lint.py` checks a declared graph for reachable listening, interpretation, response, correction/recovery and alternative-input paths. It validates declared structure, not recogniser accuracy or microphone availability.

Use `assets/speech-interaction-state.schema.json` when the state contract must be machine-consumed.

## Turn-taking and correction

Make state change perceivable through appropriate visual, audio or haptic feedback without flooding every state with all channels.

For ambiguous recognition:
1. preserve what was heard/interpreted where appropriate;
2. expose the uncertain part;
3. allow correction, retry, selection or alternate input;
4. avoid irreversible action until the task's confirmation condition is met;
5. return to a stable state after cancellation or failure.

The timing of acknowledgement, interpretation and response is part of the interaction. An immediate animation can acknowledge input without pretending the requested operation has completed.
## Live cue and show-control authority

When a running show, installation, presentation or live graphic drives several modalities, define:
- cue states and legal transitions;
- guards/priorities when events compete;
- authoritative clock or timecode;
- acceptable synchronisation tolerance for the actual cue family;
- behaviour for early, late, duplicate and retriggered events;
- whether each cue is idempotent, restartable or one-shot;
- visible operator state and manual override;
- safe reset and reconnect behaviour.

Rehearse normal and failure paths on the actual playback/display/audio/haptic hardware where the result depends on it. A graph linter cannot establish latency, jitter, device routing or operator usability.

## Relative animation time versus absolute time

Do not drive a wall-clock or age display solely from accumulated animation frames. Suspension, playback-rate changes and cached loading can make relative animation time diverge from the intended current time.

Choose the authoritative source, derive the visible/audible state from it on resume/reconnect and expose stale/unknown state when live time cannot be obtained. When audio playback must resynchronise after suspension, re-establish transport position before dependent visual/haptic cues.

## Presenter-controlled explanation

For a presentation built around spoken explanation, order diagrams, labels and motion around the presenter-controlled advance rather than a fixed unattended clock. Rehearse the real advance path so a cue neither races speech nor traps the presenter in an irreversible sequence.

Provide a stable static/readable state at each meaningful segment so interruption or a missed cue does not erase the content.

## Recovery examples

- Microphone denied: remain non-listening, explain the state, expose typed/touch alternative and a retry path.
- Recogniser uncertain: hold the requested action, show the interpretable hypothesis, allow correction.
- Duplicate show trigger: ignore or deliberately restart according to declared idempotency/retrigger semantics.
- Clock reconnect: restore authoritative position/state before emitting downstream cues.
- Late cue: decide whether it remains meaningful now, should be skipped, or needs an adjusted dependent state. Do not blindly fire stale audiovisual consequences.

## Boundary with neighbouring Skills

`making-motion-interactive` owns the wider state/input/control mechanics. Audio owns speech-listening/recognition feedback, audio timecode coupling and sound/haptic cue behaviour. Narrative owns editorial cut semantics; Character owns facial/performance response to speech; neither needs to duplicate the speech-state contract here.

Stop when the reachable speech/live states, authority, correction/fallback, retrigger/reconnect semantics and actual-hardware checks are explicit for the current production.
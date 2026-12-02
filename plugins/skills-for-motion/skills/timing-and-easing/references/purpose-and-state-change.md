# Purpose and State Change

> **Load when:** define what the motion communicates and which state relationship must remain legible.

## Start from the state relation

Name the before-state, after-state, and the fact the viewer must understand. Motion is successful when the relation between those states reads without explanatory guesswork.

Separate state change from decoration. A property may move because the underlying state changed, because attention must be redirected, because continuity must be preserved, or because the motion carries expressive character. Do not collapse those motives into one generic transition.

Choose a continuity carrier deliberately: persistent object identity, shared geometry, shared position, material continuity, semantic label, spatial anchoring, or a cut. When continuity is intentionally broken, make the break legible rather than accidentally ambiguous.

## Choose the motion function

Use motion to orient, explain causality, preserve object constancy, reveal hierarchy, communicate system status, indicate action/result, or create an expressive beat. More than one function may coexist, but one should govern the design.

Map the governing function to observable events: what begins first, what confirms the change, what must remain stable, and what constitutes completion. Prefer staged changes when several properties compete for interpretation. Simultaneous movement is justified only when the viewer can still infer which relation matters.

## Design the state path

Block the semantic states before polishing curves. Define entry conditions, intermediate states if they convey information, exit conditions, cancellation, and reversal. Keep irreversible actions, destructive states, and system uncertainty visually distinct from routine reversible transitions; motion should not imply certainty the system does not have.

For a reusable or multi-state system, encode the same decisions explicitly in `../assets/motion-state-map.schema.json`: declared states with their meaning and stability, transitions with their meaning and reversibility, continuity carriers by kind, an interruption policy (what is preserved, the cancellation state, the re-entry policy) and a reduced-motion contract. Writing the state map is itself a design step, not paperwork after the fact: an unencodable state relationship usually means the relationship is not yet actually decided. Check the encoded graph's reachability and reverse-path coverage with `../scripts/state_machine_lint.py`; a clean lint result confirms only structural reachability, not that any transition's meaning, guard or timing is correct.

For repeated interactions, consider whether the first-play explanatory motion should become faster, quieter, or absent after the relationship has been learned.

## Review the meaning

Test whether a still frame from the middle could be misread as a stable state. If so, strengthen temporal cues, persistent anchors, or state labels. Check the same transition forward, backward, interrupted, and under reduced motion; the meaning should survive even when the movement itself is simplified.

When input changes mid-transition, retarget from the state the receiving controller actually needs (position, velocity, direction, phase or semantic state) rather than restarting from a stale progress number. `../scripts/interruption_simulator.py` demonstrates the velocity-continuous case and reports the discontinuity explicitly when a discontinuous retarget is chosen instead. Treat perceptual elegance and semantic correctness separately: a beautiful transition that misstates the system is a failure.

## Failure modes to catch

- Animating every changed property equally, so the viewer cannot tell which change is causal and which is secondary.
- Using opacity crossfades where continuity of identity or location is the important message.
- Letting a transient interpolation visually resemble a legitimate stable state.
- Encoding essential status only in motion direction, speed, or displacement.
- Declaring a state map whose `continuity_carriers` or `interruption_policy` do not match what the actual transition preserves.

## Completion

Purpose and state change are resolved when the before/after states and governing motion function are explicit; the chosen continuity carrier survives the difficult direction or interruption case; a reusable state relationship is encoded in the state-map contract and checked for reachability; and reduced/static treatment preserves the same essential state information.

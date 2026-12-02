# Errors, Undo and Input Recovery

> **Load when:** designing what happens when something goes wrong or when the person changes their mind: failure states, field validation, undo, backing up in a multi-step flow, authentication, and requests for a device permission; or when ordering operations that cannot be reordered.

Recovery motion helps someone get back to what they were doing. It fails when it punishes, hides, erases or promises what the system cannot deliver.

## 1. Build the error state around the real failure

- Put the explanation next to the affected content, not in a distant banner, and keep the person's input and their place.
- Say what can happen next: retry, edit, choose another way, contact support. Reveal technical detail only on request.
- Match the intensity of colour and motion to the severity and what the person needs now. A shake for a typo is too much; a muted grey for data loss is too little; an urgent condition must never be styled quiet.
- Tone, transition and next action must agree. A celebratory animation on a failure, or a calm fade on a blocking error, tells two stories.
- Failed work stays visible and addressable (the failed stage, the failed row), not a global message that hides which part failed.

Model the failure paths in the state machine (`assets/interaction-state-contract.schema.json`) and run `python scripts/state_machine_lint.py state.json`. A failed state needs a way out (retry, edit, cancel) that leaves no busy flag or focus trap behind, and every transient state needs an outcome for events that arrive while the error is showing.

## 2. Time field feedback to an event the person can interpret

Distinguish four situations: input still being typed, a problem the client can check locally, the server processing, and a confirmed server-side failure. Show feedback at a moment the person can act on it, for example when they leave the field or submit, or live where a format has an obvious rule (a character count). Leaving the field is one useful trigger, not a rule for every field; premature feedback, or feedback that stays after the problem is fixed, can be worse than waiting. Show the correction beside the field, without clearing the input and without interrupting typing again and again. Clear the message as soon as the input is valid. Announce changes to assistive technology through a polite live region, and never rely on colour alone. Check it by typing a wrong value, a half-typed value and a corrected one: the message must not appear while typing, must appear at the trigger, and must clear on the keystroke that makes the input valid; listen for the announcement with a screen reader.

## 3. Provide a real undo for reversible actions

Keep the previous state, and give an operation that restores it: content, position and orientation, and the appropriate motion state. When undo is invoked, show the restoration (the item animates back in place) so it is clear what changed.

- Keep the undo available long enough to be found and used, accessible by keyboard, and not stolen by the next notification.
- Model a pending state (soft delete) and commit after the window; the undo is a transition back from it.
- For an operation that cannot be reliably reversed, prevent it, or ask for confirmation before it, rather than animating a reversal that cannot really happen. A cosmetic reverse that leaves the data gone is deception. Test the undo at once, near the end of its window and after another notification arrives, and check that the data, position and focus come back; for a confirmation, check that cancelling leaves everything unchanged.
- Keep this distinct from interruption handling: retargeting an animation moves the picture, while undo restores the underlying operation and its state (see `interruption-reversal-and-retargeting.md`).

## 4. Decide the order of operations that do not commute

Applying two operations in one order may not give the same result as the other order, and an operation may lose information that the next needs. Before fixing a sequence, identify the dependent state, the information each step discards and the boundaries that cannot be crossed back. Examples: scale then rotate against rotate then scale; applying an optimistic update before or after the server's reply; an undo stack that replays in the wrong order. Compare the actual outcomes of the orders you are choosing between rather than assuming an operation can always be moved later.

## 5. Keep what the person already supplied

When an interaction changes state (back, an error transition, a step in a multi-step form), do not erase information already given, and offer selection or reuse where repeating it would otherwise be required. The person should not have to rebuild their progress from memory. Persist drafts across a failed submit and a navigation. Name the genuine exceptions explicitly, such as a security reset or data that has become stale, and say why.

## 6. Keep authentication usable

Limit this to interaction timing, visible feedback and supported input; do not design the authentication system. Do not demand memory, transcription or a puzzle where an alternative exists. Allow password managers and paste, mark fields so autofill works, and offer a usable alternative to a cognitive challenge. A prompt that expires needs a way to extend it, and feedback that obscures what was entered, or an animated challenge that moves while it is read, becomes a barrier. Check these on the real flow with assistive technology.

## 7. Ask for a device capability in context

Request camera, microphone, location or similar access at the point where the action that needs it is chosen, explain what will happen, and design every state: not yet asked, prompt open, granted, denied, blocked, and unavailable. Never imply that permission was granted before it was; coordinate the native prompt with what the interface shows before and after. Preserve a useful path when the person says no or cancels: an alternative (upload instead of capture), a way to retry, and, when the system will not ask again, how to change it. A transition that plays as if the capability worked, then fails, is the worst version. Walk each state on the real device: deny, cancel, block it in the system settings, revoke it after granting, and run on a device without the capability; each must leave a working path and an honest message.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| The form clears on error | Reset on failure | Keep input; mark the field |
| Error appears far from its cause | Global banner | Place it beside the content |
| A shake for a small mistake | Intensity not scaled | Match severity |
| Undo does not restore position or state | Cosmetic reversal | Restore the operation and its state |
| Validation interrupts typing | Live feedback on incomplete input | Wait for a meaningful moment |
| Camera animation plays and then fails | Permission assumed | Design denied, blocked and retry |
| Back button loses earlier answers | State not kept | Persist and prefill |
| Two orders give different results | Operations do not commute | Compare orders; fix the sequence |

## Completion checks

- [ ] Each failure shows near its cause, with input and place kept and a next action.
- [ ] Field feedback is timed to interpretable events and clears when fixed.
- [ ] Reversible actions have a real, accessible, visible undo; irreversible ones are prevented or confirmed.
- [ ] Order-dependent operations were compared in both orders.
- [ ] Information already supplied survives back, error and navigation.
- [ ] Authentication and permission flows have a usable path for every outcome.

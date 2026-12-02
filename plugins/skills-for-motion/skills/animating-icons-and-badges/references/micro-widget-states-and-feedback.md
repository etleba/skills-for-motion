# Micro-Widget States and Feedback

> **Load when:** designing an interactive or live compact element (a status chip, toast, inline confirmation, progress indicator, copy button, counter, notification dot) that changes state, responds to input, enters and leaves the layout, or uses sound or haptics

Unlike an image badge, a micro-widget runs in a page or app that executes code and receives input. Its motion is feedback, and feedback must match what the system actually knows.

## Map the states before animating them

List every state with what the user sees and can do: idle, hover, focus, pressed, working, success, partial, failure, offline, disabled, empty. For each transition, name the trigger, what the motion communicates and what happens if it is interrupted. Motion between states is designed after the states themselves read correctly as stills.

## Match feedback to what the system knows

- **Progress**: show determinate progress only when it is bound to measured completed work; show an indeterminate activity indicator when the duration is unknown; use an inline confirmation when the action finishes quickly. Handle completion, failure and unexpectedly long waits explicitly, and never invent precision (a bar that creeps to 90% and waits is a lie).
- **Texture in progress**: a moving stripe or shimmer inside a progress bar can make waiting feel shorter, but it must move independently of the progress amount and must never suggest work that has not happened. Test its direction and speed; a stripe running backwards reads as regress.
- **Skeletons**: use a placeholder shaped like the content that will arrive, then replace it in place so the layout does not jump. For a short wait or an unknown layout, a simple activity indicator is better than a second state the user has to parse.
- **Field and inline feedback**: tie validation to a moment the user can interpret (on leaving a field, on submit), and distinguish unfinished input, a problem the client can check, server processing and a confirmed failure. Show corrections next to the field without clearing the input or interrupting typing repeatedly.

## Choose peripheral or focused attention

Decide whether an update should be noticed in passing (a count incrementing, a dot appearing) or demand attention (a failure needing action). Peripheral updates are small, slow and brief; urgent ones get position, contrast and a clear route to act. Provide escalation: a quiet status that becomes important must become noticeable, and the same message must still arrive when a channel (sound, haptics, motion) is off.

Test whether a state change is noticed and correctly related to the previous state. Compare a cut, an animated transition that keeps the same object, and a non-motion cue (a highlight that persists). Keep the object's identity when it is the same thing changing; signal replacement clearly when it is a new thing.

## Recover from failure in place

Build the error state around the actual failure: put the explanation beside the affected element, keep the user's input and position, say what can happen next (retry, edit, contact), and reveal technical detail only on request. Match the intensity of colour and motion to the severity; a shake for a typo is too much, a silent grey for data loss is too little.

For reversible actions, keep the previous state and offer a real undo that visibly restores the content, position and state. For irreversible ones, prevent or confirm before the action instead of animating a reversal that cannot really happen.

## Enter and leave with the layout

An element's visible entrance and exit must follow its real presence: reserve or release layout space deliberately, keep the element present until its exit finishes, then collapse the space and remove it. Define what happens if the exit is cancelled mid-way, and a no-motion path that changes state instantly. A toast that disappears before its exit animation ends, or leaves a gap that snaps shut, looks broken.

## Reveal secondary actions without losing them

Hidden-until-needed actions keep the widget calm, but people must still know they exist and be able to reach them. Compare the always-visible and revealed forms; if a reveal is missed, the action must remain reachable another way. A contextual action that stays visible while scrolling must leave room for content and focus and disappear when its context is gone.

## Keep focus, hover and targets usable

- Focus indicators stay visible and unobstructed as the widget animates, moves or is overlapped by sticky content.
- Content shown on hover or focus can be dismissed without moving the pointer, can be hovered itself, and stays while needed; touch devices need an explicit tap trigger.
- Measure the selectable area separately from the drawn shape. Give small controls a larger hit area or space them apart; WCAG 2.2 uses 24 x 24 CSS px as the minimum target size, with a spacing exception checked by drawing 24 px circles on undersized targets and confirming they do not overlap neighbours or their circles.

## Avoid persuasive tricks

Inspect the widget for misleading urgency (a countdown that resets), hidden information, unequal prominence of choices or transitions that steer people to an unintended option. Correct the hierarchy, timing, labels and recovery so the available choices and their consequences are clear. A badge-sized "only 2 left!" pulse is exactly this.

## Bind motion and appearance to roles (tokens)

When a design system supplies motion and colour tokens (durations, easings, distances, colours):

- bind each token to its intended role and component use (`duration.feedback.short` for a button press), keep the raw values and units inspectable, and resolve the context explicitly (theme, density, reduced motion);
- diagnose missing, circular, mismatched or unintended bindings; add a level of indirection only when it enables a real variation;
- when translating a composite description (a transition token with duration, easing and properties) into the target platform, keep units and layer order, carry every supported field, and handle unsupported properties explicitly; render the result to confirm it means the same thing;
- when remapping existing parameter uses to new tokens, keep the original reversible, find the cases that need a real behaviour change rather than a value swap, and compare rendered states before accepting.

## Add sound and haptics only with a job

- **Haptics**: map a haptic to its communicative job (confirmation, warning), calibrate timing, intensity, duration and repetition on the real device, compare the experience with and without it, let users turn it off, and keep a visual cue for devices without haptics.
- **Sound**: decide whether a sound belongs to the interface's own world (a click tied to the press) or is a separate signal, and time its start and end to the visible change. Most compact widgets should be silent by default; never make the only sign of an error audible.

## Failure modes to catch

- Determinate progress with invented percentages.
- A skeleton that does not match the content and makes the layout jump.
- An error that wipes the user's input or appears far from its cause.
- An exit that removes the element before the animation ends.
- Focus hidden by an animated or sticky element.
- Urgency or prominence that steers choices.

## Completion checks

- [ ] Every state reads as a still; transitions have triggers and interruption rules.
- [ ] Feedback matches what the system knows; failures recover in place; undo is real.
- [ ] Entrances and exits follow layout presence; focus, hover and targets meet their requirements.
- [ ] Tokens resolve explicitly per context; sound and haptics are optional and redundant.

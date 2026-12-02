# Loading, Progress and Generative States

> **Load when:** showing that work is pending: a skeleton or placeholder, a spinner, a progress bar, a staged process, a streamed or generated result, an assistant or agent that is working; or deciding how much certainty a waiting state may express.

A waiting state is a statement about what the system knows. Say only that, and keep saying it when motion is reduced.

## 1. Start from what the system knows

| The system knows | Show |
|---|---|
| Completed and total work, measurably | Determinate progress, bound to that count |
| Distinct phases, but not the total | Labelled stages with real transition conditions |
| Nothing about how long | Indeterminate activity, with no number |
| The result will be quick | An inline confirmation, no waiting state |
| Part of the result already exists | A preview or skeleton that is legitimately partial |

Never invent a percentage from elapsed time for work with unknown completion. A bar that creeps to 90 percent and waits is a false statement. Separate local gesture progress (hold to confirm) from backend work progress; they are different quantities and may sit in the same control.

`python scripts/progress_truth_audit.py spec.json` audits a run. In determinate mode it compares each displayed value with completed over total, and fails regressions that the work did not cause, progress that moves while no work completes, a bar parked near the end while work is well short, event times that go backwards and a missing final value; it warns on a total that grows, a jump to complete and an ETA that was far from the remaining time. In indeterminate mode it fails any number shown, a missing waiting signal, and (after a stated time) the absence of added status, retry or cancel.

## 2. Skeletons and placeholders

Use a placeholder whose structure predicts the geometry of the content that will arrive (rows where rows will be, an image box at the image's aspect ratio), then replace it in place, so the layout does not move and the eye keeps its place. Compare it with a plain activity indicator: for an unknown layout, or a wait too short to justify a second state, the indicator is better, because the skeleton asks the person to read something that is about to disappear. A skeleton must not suggest determinate progress, imply content that will not arrive, or shimmer indefinitely if the wait turns long; give a long wait a status and a way out.

Delay any waiting indicator by a threshold chosen from the measured latency distribution of the operation, so quick responses never flash it, and keep an indicator that has appeared on screen long enough to be read. Use measured values for the operation, not a number copied from elsewhere. If perceived wait is the question, test it as described in the evaluation reference; the actual latency, the perceived duration and the tolerance are three different things.

## 3. Progress with texture

A moving stripe or shimmer inside a bar can make waiting feel shorter, but it must move independently of the progress amount and must never suggest work that has not happened. Test its direction and speed: a stripe running backwards reads as regress, and one that accelerates at the end reads as a promise. The meaningful amount stays exact; the texture is decoration of the wait.

## 4. Staged processes

When phases are known, show a labelled set of stages and state each one's condition: active, complete, failed, skipped or unavailable. Do not draw stages of equal length unless they take equal work; equal segments for unequal work mislead about how far along the process is. Make failure local: the stage that failed shows it, earlier stages stay complete, and the next action (retry this stage, change something, contact) sits beside it. The stage list is also the content of the reduced-motion version.

## 5. Generated and variable-latency work

Show the states the real runtime has: queued, running, partial, retrying, failed, cancelled, complete. Then:

- Label intermediate output as intermediate. Do not present a preview or draft as final.
- Support cancellation and retry wherever the operation can be stopped, and keep them reachable for the whole wait.
- Support supersession: a new request must not let an older result replace it silently. Check this with a request list in `progress_truth_audit.py` (`requests` with start and commit times).
- After a long wait, add status (what it is doing, a range of time only if the rate is steady, a way to be notified) instead of making the spinner more elaborate.
- Streamed output keeps the content readable while it grows: reserve space or anchor so earlier text does not jump, and make the end of the stream visible.
- The aesthetics of an AI product's waiting state are a visual-direction question, not a loading question; the loading question is truthful state, feedback and cancellation while the operation runs.

Build bars and spinners as images with `python scripts/realtime_motion_builder.py progress-svg --mode determinate --value 0.65 --output bar.svg` (or `--mode indeterminate`). The determinate bar's base attributes are its settled width and its accessible value, so a host that does not animate shows the truth; the indeterminate one carries `aria-busy` and no value.

## 6. Reduced motion keeps the waiting status

Replace continuous motion with a static indicator and text that says what is happening (and, for determinate work, the number). Do not remove all pending feedback in the reduced version. Compare the two versions state by state with `scripts/reduced_motion_state_map.py`.

## 7. Agents, assistants and characters that appear to work

When a face, mascot or avatar shows the work, its form promises a behaviour. A rounded, simple character that moves with precision, or a detailed realistic one that moves like a puppet, is read as a mismatch and distrusted. Compare the behaviour the form implies with the real motion and response, hold the appearance cues steady while testing alternative levels of motion and stylisation, and repair mismatches; more realism is not always better.

Speed, direction changes and reaction to events suggest self-directed agency. Use that deliberately and no further than the product's role: an assistant that looks as though it is deliberating should be doing something it can show, and a passive object should not behave as though it has intentions. Compare the intended reading against a version that moves like a passive object.

## 8. A learned component inside a live interface

A model that suggests, estimates, completes, upsamples or controls part of an interface needs a defined role: surrogate for a costlier computation, residual or detail on top of a base, estimator of a hidden quantity, or controller. Then:

- compare its behaviour over several steps against a baseline or target under the real operating conditions, not on one frame;
- bound what state it is allowed to change, so an error cannot corrupt the rest of the interface;
- test it under perturbation (noisy input, missing data, a different scale);
- fall back to a non-learned or higher-fidelity path outside the supported range, and show the output as estimated where that changes how it is read.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Bar reaches 90 percent and waits | Progress tied to time | Bind to completed work, or go indeterminate |
| Indicator flashes on fast responses | No delay threshold | Delay from the measured latency distribution |
| Layout jumps when content arrives | Placeholder geometry differs | Match the eventual geometry |
| A stale result appears after a new request | No supersession | Cancel or ignore the older request |
| Reduced-motion version shows nothing while waiting | Pending feedback removed with the motion | Static status plus text |
| Character reads as uncanny | Form and behaviour mismatch | Align them, or change the form |

## Completion checks

- [ ] The waiting state matches what the system knows; no number without measured work.
- [ ] Skeletons match the arriving geometry and are replaced in place; short waits skip them.
- [ ] Stages have real conditions, local failure and unequal segments when work is unequal.
- [ ] Partial results are labelled, and cancel, retry and supersession work.
- [ ] Reduced motion keeps a clear pending status.
- [ ] The audit script was run on the real event sequence, or marked NOT RUN.

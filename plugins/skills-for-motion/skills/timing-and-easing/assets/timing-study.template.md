# Timing study workbench

Use this to compare timing models while holding the motion job and visual property constant.

## Event

- Property/object being driven:
- Start/end state or values:
- Travel / affected scale:
- Viewing size and repeat frequency:
- Required response latency:
- Recognition/reading/hold requirement:

## Duration candidates

| Candidate | Derivation | Duration | Entry/exit/in-place | Observation at speed |
| --- | --- | ---: | --- | --- |
| A | authored reference / calibration |  |  |  |
| B | `dynamic_duration.py` |  |  |  |
| C | deliberate alternative |  |  |  |

Do not mix first-response latency with animation duration or total phrase time.

## Progress model

- Linear / cubic Bézier / keyed / spring / immediate:
- Why this model fits the event:
- Easing or spring parameters:
- Initial velocity, when stateful:
- Overshoot allowed for this property?:
- Boundary derivative/settle condition:

Use `bezier_profile.py`, `piecewise_track.py` or `spring_response.py` for the relevant mechanics.
## Exposure and presentation

| Visible state | Duration | Meaning of hold | Boundary must remain? |
| --- | ---: | --- | --- |
|  |  |  |  |

- Delivery quantum/timebase:
- Requested total:
- Delivered/quantised total:
- Important boundary error:
- Presentation long gaps/repeated states:
- Input-to-feedback latency, if measured:

Use `exposure_schedule.py` for schedule, quantisation and presentation-interval arithmetic.

## Stagger / phrase

- Group origin/order:
- Per-item offset rule:
- Peak concurrency:
- Time until final useful item:
- Preparation / accent / release:
- Impact hold scope, if any:

## Perceptual checks

- Intended playback result:
- Shorter version:
- Longer version:
- First-play versus repeated-play result:
- Detectable difference versus preferred/useful difference:
- Blur/smear/shutter consequence at target scale:

### Decision

Keep the candidate whose temporal relationship best serves the event. Record a mechanical measurement only as the quantity it actually measured; do not turn it into a universal timing rule.

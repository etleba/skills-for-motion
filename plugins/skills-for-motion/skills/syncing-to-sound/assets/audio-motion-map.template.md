# Audio-Reactive Motion Map

Use this compact worksheet when one audio signal or authored audio-cue stream drives motion. Use the full production workbench when speech, haptics, live control or editorial handoffs are also material.

## Source and timing

**Audio/source ID:**

**Sample rate / channels:**

**Channel interpretation:** mono / averaged / selected channel / other

**Timeline origin and authoritative clock:**

**Design question the analysis must answer:**

## Descriptor contract

**Descriptor:** RMS / signed delta / positive onset / authored marker / other

**Window:**

**Hop:**

**Timestamp convention:** window start / centre / end / authored

**Normalisation or preprocessing:**

**Why this descriptor corresponds to the intended motion control:**

## Candidate events

**Transient threshold:**

**Minimum separation:**

| Event ID | Time | Descriptor value | Local peak? | Selected? | Motion/semantic purpose |
|---|---:|---:|---|---|---|
|  |  |  |  |  |  |

## Dynamic response

**Attack time constant:**

**Release time constant:**

**Hysteresis on / off thresholds, if needed:**

**Observed false retriggers or oversmoothing:**

| Representative event | Source time | Follower response time | Visible lag | Keep / change |
|---|---:|---:|---:|---|
|  |  |  |  |  |

## Motion mapping

| Property | Descriptor/follower source | Input range | Output range / mapping | Meaning/readability constraint |
|---|---|---|---|---|
|  |  |  |  |  |

**Secondary response or damping layered after the primary relation:**

**Properties deliberately not audio-driven:**

## Boundary and delivery checks

- [ ] Raw descriptor inspected before smoothing.
- [ ] Selected transients checked against the actual source, not accepted from magnitude alone.
- [ ] Attack/release expressed in time so hop changes do not silently redefine the response.
- [ ] Hysteresis used only if threshold chatter exists.
- [ ] Motion property stays within its semantic/readability constraints.
- [ ] Quiet passages, repeated accents and noisy passages checked.
- [ ] Muted/silent presentation still preserves essential state or information.
- [ ] Final player/device timing checked when analysis or playback latency matters.

**Remaining uncertainty / target playback risk:**

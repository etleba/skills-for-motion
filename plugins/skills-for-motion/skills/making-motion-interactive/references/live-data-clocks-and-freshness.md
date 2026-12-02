# Live Data, Clocks and Freshness

> **Load when:** an interface shows a time, an age, a live value or a data-driven image; when emphasis depends on how recent an event is; when values animate as data changes; when a data feed or a generated image must stay current; or when an image or embed acts as a link or carries a machine-readable code.

A live display makes claims about when and how fresh. Animation does not establish either: a replaying animation is not a measurement, and a frame counter is not a clock.

## 1. Know which clock you are showing

Four times are easily confused: when a value was measured, when it was generated, when it was fetched, and the time now. Label the one you mean. A clock or an age driven only by elapsed animation frames drifts after the tab is suspended, when the frame rate changes, or when the page loads from a cache. Choose the authoritative source (the system clock, a server timestamp), derive the display from it whenever the page resumes or updates, and compute any phase from that source rather than by accumulating frames. Test it by suspending the tab or sleeping the device for a few minutes, changing the time zone, and loading the page from cache: on return the displayed time and age must match the source.

When a host cannot run a live clock (an image, an email, a cached page), show the timestamp it was made at, or the stale state, and say so; an animation inside an image cannot establish wall-clock freshness. If audio or other timed media must stay aligned through a suspension, choose the clock they follow and resynchronise on resume.

## 2. Make emphasis follow the event's age

Emphasis for a recent event should depend on the event's age and relevance, not on how long the page has been open. Keep two clocks apart: the viewer's playback position, and the event's age. Decay the cue after a window set from how long it stays relevant, replace it with the stable informational state, and define what happens on revisit or resume: after the window, show the settled state at once; inside it, continue the decay from the true age. Put the age logic where the event time is known.

## 3. Collect and bound a data feed

A motion graphic fed by a feed needs values it can trust. Fetch a bounded amount, normalise the records, make aggregation and deduplication choices explicit, and give the graphic usable values together with their availability and time window. Check pagination, missing dates and partial fetches before computing totals, rankings or streaks, because a partial fetch produces a confident wrong number.

## 4. Design the non-ideal data states

Give distinct, honest treatments to empty, unavailable, partial, stale, extreme and redacted data. Keep the values that are known. When a refresh fails, show the last successful output as such; mark freshness or uncertainty only where it changes how the value is read. Never fabricate a current value to cover an acquisition or cache failure.

## 5. Animate a changing value correctly

- Interpolate in the domain of the value: a count linearly, a quantity on a log scale in log space, a categorical or time value by steps. Show the representation the reader sees (rounded, formatted, in the right unit), and land exactly on the final data value.
- Handle discontinuities and unknown data: do not interpolate across a gap as if it were data; show the unknown.
- Keep object identity through a data change. Distinguish addition, removal, reorder, rescale and a value update, rather than replaying every value from zero. Keep scales compatible and coordinate marks, labels and axes, keep the prior context visible, and finish in a complete state that allows a full comparison.
- To place a value against a threshold or an acceptable band, use a common scale with the boundary labelled and distinct from a target, an estimate and an observed value; show the state on each side; and handle out-of-range and unknown input.

## 6. Check the total against its parts before animating a conclusion

A favourable overall number can hide a group that got worse, or a change in the mix of the population. Before animating an aggregate trend, recover the segment definitions, sample sizes and comparable periods; look at the within-group results and the group weights; and decide whether the sequence shows one overall trajectory, parallel group trajectories or a qualified conclusion, with scales kept consistent and missing information stated. Unknown segmentation cannot support the claim that every group improved.

## 7. Show state over time honestly

For a trace of availability, failure or another discrete condition over time: keep each interval's length proportional to elapsed time, distinguish unknown observation from success, clip intervals to the stated window, and preserve brief but consequential interruptions when reducing resolution. This differs from a field of point events and from a single uptime percentage.

## 8. Keep a data-driven image current

Regenerate on the event that makes it stale (a source change, a request, a timer), and choose static generation or a dynamic route from the real freshness and rendering needs. Keep the last good image when a refresh fails, and verify the newly delivered image after each regeneration by fetching it the way a client does.

To diagnose an image that shows old content, inspect three places in order: the origin asset, the response (type, caching headers, validators, conditional responses), and the copy the proxy or client actually delivers (hashes or timestamps at each hop). Identify which layer serves the old copy, then pick the remedy for that layer: regenerate, set cache semantics with a validator, version the file name, or purge the named cache.

## 9. Make an image or embed act as a link, and carry a code

A compact image can be one link; it is not an interactive document, and its pixels that resemble separate controls are not separate controls. For an action link (install, configure, open), build and encode the destination's supported parameters, inspect the decoded payload and the target, provide a usable ordinary alternative when the client cannot handle the link, and put the action in the outer accessible name. Nothing is installed or run while you check it. If the link does not open in a client (the scheme is stripped or the action blocked), make the ordinary alternative the visible route there, shorten or re-encode the parameters, and check the decoded target again in that client.

A machine-readable code (QR and similar) is a deliberate discovery or transfer step. Record the payload, error-correction level and minimum module size first; keep a decodable version at the point of use through compression, scaling and styling (leave the quiet zone, keep contrast); never animate the code; show the destination as text beside it; and decode the delivered file at its delivered size against the intended payload.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Clock is wrong after the tab was in the background | Time accumulated from frames | Derive from the system clock on resume |
| Image says "just now" when it is hours old | Animation implies freshness | Print the generated-at time |
| A figure is confidently wrong | Partial fetch used | Check pagination and window first |
| Chart replays from zero on every update | No identity | Update in place; keep prior context |
| "All groups improved" with no segments | Aggregate read as universal | Compare subgroups |
| Old image after a fix | Cache layer unknown | Inspect origin, response and delivered copy |
| QR code will not scan | Resampled, animated or too small | Decode at delivered size |

## Completion checks

- [ ] The time shown is labelled (measured, generated, fetched, now) and derived from the authoritative source.
- [ ] Emphasis follows the event's age, with a settled state on revisit.
- [ ] Feeds are bounded, deduplicated and checked for partial fetches; non-ideal data states are designed.
- [ ] Animated values interpolate in their domain, land exactly and keep identity.
- [ ] Totals were compared with subgroups before an aggregate conclusion was animated.
- [ ] Data-driven images regenerate on the right event, keep the last good copy, and were fetched as a client would.
- [ ] Image links and codes were decoded and checked at delivered size.

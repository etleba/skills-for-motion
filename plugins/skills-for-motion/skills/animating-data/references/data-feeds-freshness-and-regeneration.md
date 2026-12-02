# Data Feeds, Freshness and Regeneration

> **Load when:** a graphic is fed by collected or live data: fetching a bounded window of records, deduplicating and counting them, computing streaks or totals, keeping event, measurement, generation and display times apart, regenerating an image when the data change, diagnosing a delivered image that stays old, or linking a graphic to its data with a machine-readable code.

## Contents
- Collect a bounded feed
- Check the feed before computing
- Keep the clocks apart
- Regenerate on the right trigger
- When the delivered image stays old
- Linking to the data with a code
- Failure signatures
- Completion checks

## Collect a bounded feed

1. **Declare the window** (start and end dates or times) and the timezone the dates are binned in, before fetching.
2. **Page through completely.** Record whether the source says more pages exist and how many records it reports; a first page is a sample, not the window.
3. **Normalise records:** parse times with one convention (all naive or all with offsets), convert units, trim and case-normalise categories, keep raw values beside cleaned ones when cleaning is lossy.
4. **Deduplicate by real identity:** the source's record id (or a declared composite key), never "same kind on the same day", which merges distinct events.
5. **Keep availability with the values:** which days or sources failed, when the data were collected, and what the window covers.

## Check the feed before computing

`scripts/data_summaries.py feed --input feed.json` does the checks a total, rank or streak depends on:

```json
{"key": ["id"], "time_field": "date", "window": ["2026-09-01", "2026-09-30"], "reference_time": "2026-09-30",
 "pages": {"fetched": 3, "has_more": false, "total_reported": 412},
 "records": [{"id": 101, "date": "2026-09-01", "kind": "release"}]}
```

- `has_more: true` is a FAIL: totals, ranks and streaks from a truncated feed are wrong, not approximate. Fetch the rest or label the graphic as a sample.
- `has_more` absent is a WARN: completeness is unknown.
- `total_reported` different from what arrived is a WARN.
- Records dated after the reference time are excluded and counted; records outside the window are counted.
- Duplicates by identity are removed and counted.
- For daily data it lists the days without records, the longest streak and the current streak computed from **actual consecutive dates** (counting successive records is wrong: two records on one day are not a two-day streak, and a gap breaks it), and daily counts. Days without records are not known zeros unless the source says it observed them.

Repository and service activity are common subjects. Their counts depend on the window and on history availability; a language's share of file bytes is not effort or skill; activity from automated accounts is not people's work. Say what the number measures.

## Keep the clocks apart

Five times can differ, and a graphic must not blur them:

| Clock | Example | Shown as |
|---|---|---|
| event time | when the release happened | positions on the time axis |
| observation (measured-at) | when the data were collected | "data as of 30 Sep 2026" |
| evaluation | when a check or model ran on them | beside the result it produced |
| generation | when the image was rendered | build metadata; not a freshness claim |
| display | when the viewer is looking | only a live, script-driven view knows it |

A newly rendered image can contain old data: rendering does not refresh an observation. An image animation cannot establish wall-clock freshness; it only replays. A live age display ("updated 5 minutes ago") must be computed from the measured-at time and the real current time on resume or update, never by counting animation frames, which drift after suspension, throttling or cached loading. Where the host cannot run a live clock, print the measured-at time instead. Give every tool that compares times an explicit reference time; a hidden "now" changes results between runs.

## Regenerate on the right trigger

Choose when the graphic is rebuilt from how the data change and who reads it:

| Trigger | Suits | Route |
|---|---|---|
| a source event (a release, a published dataset) | data that change at known moments | rebuild and publish a static file in the same job |
| an interval (hourly, daily) | data that drift continuously | scheduled static rebuild, measured-at time printed |
| each request | data that must be current and are cheap to render | a dynamic endpoint, with caching set deliberately |

Static files are robust and cacheable; dynamic routes are fresher but depend on the endpoint staying up. Whatever the route:

- rebuild from the real data with the chart tools (`chart_transition_render.py`, `data_motion_builder.py chart`), never by editing numbers into an old image;
- when a refresh fails, keep the last good output and its measured-at date; never publish a misleading success state or fabricated current values;
- verify the delivered copy: fetch it the way viewers get it and check it shows the new data (read its values back with `frame_value_readback.py image`, or compare its hash with the file you built).

## When the delivered image stays old

When the graphic is right locally but viewers see an old one, find the layer serving old content before choosing a remedy:

1. **Origin:** fetch the file directly from where it is published; is it the new one?
2. **Response:** check the status, `Cache-Control`, `ETag` or `Last-Modified`, and whether a conditional request returns 304 correctly.
3. **Proxy or CDN copy:** fetch through the proxy the host uses (image proxies, CDNs) and compare hashes or decoded content with the origin.
4. **Client:** a browser or app cache.

Then match the remedy to the layer: regenerate (origin wrong), set cache semantics with a validator (headers wrong), version the file name (proxies ignore validators), or purge the named cache (one stale copy). Headers alone do not prove what the viewer sees; fetch the delivered image.

## Linking to the data with a code

A QR or other machine-readable code beside a printed or broadcast graphic can take viewers to the dataset. Treat it as an operation:

- encode a stable URL that will still resolve, chosen with the error-correction level and the minimum module size for the delivered size and viewing distance;
- never animate the code or let moving content cross it, and keep it on screen long enough to be captured;
- decode the delivered code at its delivered size (a phone at the real distance, or a decoder on the exported frame) and confirm the destination;
- print the URL as text beside it.

## Failure signatures

| Signature | Cause | Fix |
|---|---|---|
| A streak counts two records on one day as two days | streak from successive records | `feed` streaks from dates |
| Totals change when the page size changes | truncated feed | complete pagination; `has_more` |
| Distinct events disappear | dedupe by kind and day | dedupe by identity |
| "Updated just now" on week-old data | generation time shown as freshness | print the measured-at time |
| A live age drifts after the tab sleeps | age counted in frames | compute from the clock on resume |
| Viewers see last week's chart | stale proxy or cache | diagnose by layer; version or purge |

## Completion checks

- [ ] The window, timezone, pagination and identity key are declared; `feed` ran with no FAIL.
- [ ] Event, measured-at, generation and display times are kept apart; the graphic shows measured-at.
- [ ] The regeneration trigger and route are chosen; a failed refresh keeps the last good output.
- [ ] The delivered copy was fetched and checked, or the check is reported NOT RUN.
- [ ] Any machine-readable code decodes at its delivered size and is never animated.

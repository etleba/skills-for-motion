# README widget: "+6 F"

An 800 × 260 loop (10.8 s at 25 fps) that redraws itself from the repository's own evidence. It is the launch film's review moment at README size. A strip of the mark's frames plays on the beat, and the mark lands six frames late: six identical stalled frames sit between the beat and the press. A White note names it ("The mark lands 6 frames late."). The six frames are cut out one per half beat, +6 → 0 F, and kept beside the strip. The replay then presses the mark onto paper exactly on the beat. Its late version arrives six frames afterwards as a pale impression, in silence. A rewind (the review tool's own operation) returns the cut to the start, so the loop shows the fix again rather than resetting out of sight.

The values ride along the bottom edge of the strip like film edge print:

- skill and script counts;
- self-test results per platform;
- the version;
- the date the values were observed.

Nothing in the motion implies freshness. The date does that, and a platform with no observed result is drawn as a hollow dot, never as a pass.

## How it updates

1. `.github/workflows/self-test.yml` runs the self-tests on Ubuntu, Windows and macOS with Python 3.10 and 3.13. It runs on every push to `main` and weekly (Monday 04:41 UTC). Each job uploads its `run_self_tests.py` JSON as an artifact.
2. When a run on `main` finishes, `.github/workflows/widget.yml` takes over:
   1. It checks out the commit that run tested and downloads the run's artifacts.
   2. `build_widget.py observe` counts the skills and the self-test entry points, reads the version from both manifests and takes the worst result per platform from the artifacts. It writes `values.json` and `receipt.json`.
   3. `build_widget.py render` draws the loop, the still and `VALUES.md`.
   4. The workflow commits all of them to `assets/widget/` on `main`, replacing the files in place. It skips the commit when `assets/widget/values.json` on `main` is already identical to the new one. That file records the run, the commit and the observation time, so each new self-test run adds one commit to `main`'s history. The workflow pushes with its own token, and a push made with that token starts no new workflow run.
3. The observation date is the self-test run's completion time, and the commit and the run are linked from `VALUES.md`.

Runs from forks' pull requests never reach the widget job: it only accepts runs of this repository's own `main`, because it holds a write token (`contents: write`, declared on the job). Rules protecting `main` must let this workflow push to it. A run can also be started by hand from the Actions tab (widget → Run workflow).

## Files

| File | What it is |
|---|---|
| `build_widget.py` | the observer, the scene (a pure function of frame index and values), and the encoder. Python 3.10+, Pillow 12+ only. Fonts come from `fonts/` beside it (Saira and JetBrains Mono, each under the SIL OFL 1.1 with its licence file) |
| `out/` | local output, ignored by git |

What `assets/widget/` on `main` holds:

| File | What it is |
|---|---|
| `widget.webp` | the loop, animated lossless WebP (the banner's format), about 0.4 MB |
| `widget-still.png` | the reduced-motion still: the hold, with the late impression kept in the monitor so one image carries before and after |
| `VALUES.md` | the values as text, with the date, the run and the commit |
| `values.json`, `receipt.json` | what was observed, and from where |

## Run it locally

```bash
python tools/widget/build_widget.py observe --python python3.10 --python python3.13   # run the self-tests here
python tools/widget/build_widget.py observe --ci-results path/to/artifacts            # or read downloaded CI results
python tools/widget/build_widget.py render                       # writes tools/widget/out/
```

`render --gif` also writes a GIF (about 1.2 MB). `render --frames DIR` keeps every frame as PNG.

## Embedding

The repository README embeds it under "Status and versions" with this snippet:

```html
<a href="assets/widget/VALUES.md"><picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="assets/widget/widget-still.png">
  <img src="assets/widget/widget.webp" alt="Skills for Motion review strip: the mark lands six frames after the beat; the six stalled frames are cut out one at a time and kept beside the strip, and the replay presses the mark onto paper exactly on the beat. The strip's edge prints the latest observed skill and script counts, self-test results per platform, version and date. Opens the values as text." width="800" height="260">
</picture></a>
```

The alt text names what the edge prints rather than the numbers, because README text does not update; the numbers and their date are one click away in `VALUES.md`.

## Checks

The checks below ran on the build delivered on 29 Nov 2026, with values seeded from that day's Linux self-test runs.

- **Frames:** 270 canonical frames passed the frame manifest checks: 10.8 s exactly, no blank frames.
- **WebP:** decoded back to 183 frames covering all 270 source frames with a maximum difference of 0, ending at 10 800 ms.
- **Loop seam:** 0.2 % of pixels change across it (the beat that opens the count-in).
- **Flash:** the pack's `flash_luminance_audit.py` (WCAG 2.2 thresholds, two plays, on both page colours) reported WARN and no red flash. Flashing is 4 per second over 144 CSS px, 0.7 % of the area limit, inside the small-area exception. It comes from the key frame's ink sliding across two cells in the last two cuts.
  - An earlier draft flashed 9 per second over 8 842 CSS px, from a run of bright held frames sliding left. Held frames are now shaded to within 0.1 relative luminance of the band, which also made the one bright key frame easier to read against the beat.
- **Contrast (WCAG ratio):**
  - edge values 12.2:1 and labels 8.5:1;
  - the note 19.8:1;
  - phase and counters 9.8:1 or higher;
  - the left chrome label 4.4:1;
  - the resolved note is dimmed to 1.8:1 on purpose, as history.
- **Observer:** the `--ci-results` path was tested on a real `run_self_tests.py` JSON (Python 3.13.18 on Linux, 331 passed). Longer values (three platform results, a five-digit script count, version 1.10.0) were also tested: they still fit the edge print.

On GitHub, 2 December 2026: the workflow ran after a [self-test run](https://github.com/etleba/skills-for-motion/actions/workflows/self-test.yml) and published the branch, with 331 of 331 self-tests passing on Linux, Windows and macOS under Python 3.10 and 3.13.

Not run:

- the images in `assets/widget/` as github.com renders them for a signed-out reader;
- a viewing test with people.

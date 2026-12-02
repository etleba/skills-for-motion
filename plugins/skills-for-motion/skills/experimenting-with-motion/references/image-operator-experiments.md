# Image Operator Experiments

> **Load when:** choosing or tuning an operation on the picture itself as the experimental variable: an edit in a transform domain, a scale band, diffusion, a displacement field, trails, speed lines, scan lines, or a contour that holds another image.

All of these run through `python instability_probe.py` (`apply` for one setting, `envelope` for a sweep), so each is measured against what must survive. Read the controlled-instability reference for the window, invariants and seeds; this file says which operator suits which wish and what goes wrong with it.

## Edits in a transform domain (spectral)

An edit in a coefficient domain is an experiment about scale and frequency. Choose the basis for how its edges behave, then the edit mode.

| Basis | Assumes at the image edge | Choose it when |
|---|---|---|
| `dct` | the picture mirrors itself, so edges add no false frequencies | the default for a whole frame or a block |
| `dst` | an odd extension that pulls edges toward zero | edges are already near black, such as a vignette |
| `hartley` | the picture repeats, like the Fourier transform | the content tiles or loops; unequal opposite edges leak energy into every frequency |
| `walsh` | square-wave basis in sequency order; power-of-two sizes (the frame is mirror-padded and cropped back) | blocky or binary structure; edits that should look digital |
| `slant` | ramp-like first basis function; power-of-two | smooth intensity ramps and gradients |
| `haar` | the simplest wavelet, local in space and scale | edits that must stay local to a feature and scale |

All six are orthonormal, so an unedited round trip is exact (error about 1e-14) and energy shares compare between bases; the DCT, DST, Hartley, Walsh and Haar matrices agree with `scipy.fft`, `scipy.linalg.hadamard` and PyWavelets to about 1e-14 (checked outside this Skill; its scripts do not need those libraries). Edits touch luma only; chroma is kept.

`--param basis=dct --param mode=lowpass` and `block=8` (work per 8 x 8 block). Modes: `lowpass` and `highpass` (amplitude is the share of the frequency range cut, 0..1), `quantise` (step is amplitude times the largest coefficient), `keep` (drop the weakest share), `noise` (random gain on every coefficient, renewed each `cadence` frames), `shimmer` (oscillate the gain of `band` with `period` frames).

Check amplitude 0 first: it must return the picture. Whole-frame low-pass rings (Gibbs) beside strong edges, and block edits show the block grid. Choose block size for the feature size, and look for the grid at the delivered size.

## Scale bands (pyramid)

A Laplacian pyramid splits the picture into bands from fine (band 0) to coarse. `--param levels=4 --param band=1 --param period=24` changes the gain of one band, steadily or oscillating. Boost a mid band for crunch, cut the finest for softness, oscillate one band for shimmer that leaves other scales alone. Build and rebuild share one reduce and expand filter (five-tap binomial, reflected borders), so an unedited rebuild is exact; the reduce step matches OpenCV `pyrDown` exactly, and `pyrUp` in the interior (checked outside this Skill; its scripts do not need OpenCV). A band gain above 1 on the finest band amplifies noise and compression artefacts as much as detail.

## Diffusion that stops at edges

Anisotropic diffusion (Perona and Malik) smooths flat regions and leaves strong edges. `kappa` is the contrast above which an edge is left alone (0.05 to 0.2 on a 0..1 scale); `conductance=exp` favours high-contrast edges, `rational` favours wide regions; `lam` is the step and is held to 0.25 or less for stability. Iterations are time: with `evolve` the picture dissolves toward its large forms through the clip, reaching `amplitude` iterations at the last frame. Stop before small features you need have gone: sweep the last-frame iterations with `envelope --operator diffuse` and read the edge correlation. The scheme conserves the mean exactly.

## Displacement fields (warp)

A warp moves pixels by a field, so decide the field before the amplitude: `heat` (travelling waves up the frame), `liquid` (smooth flowing noise, `wavelength` sets its scale), `signal` (rows displaced in bands), `force` (a radial pulse from `centre`). State the time behaviour (`speed`, `cadence`), the **boundary policy** (`border=reflect` repeats edge content, `clamp` smears it, `fill` shows the background where the field pulls from outside), and the **landmarks** that must stay put: `--param "landmarks=[[120,80],[300,90]]"` makes the report give the largest displacement at those points. A readable state needs the landmark displacement well under half the feature it marks. Amplitudes of one to three pixels are a reasonable starting range for shimmer at HD; sweep to find the real window.

## Trails and echoes

`echo` composites earlier states of the moving subject beneath it: the `count` of echoes, their `spacing` in frames, opacity decay and a tint. The echo of age `k x spacing` is drawn at opacity amplitude times `decay^(k-1)`. History is bounded by `count`, which also bounds cost. A trail communicates motion when echo separation, which is `spacing` times the subject's per-frame travel, stays under the subject's width (a continuous smear); beyond that the echoes read as separate copies of the subject and confuse identity. Use that arithmetic to choose spacing for the speed involved, then check the sheet at the fastest beat.

## Speed lines

`motion-lines` draws lines from the trailing edge of the real subject, opposite its measured velocity, under the subject, fading over `life` frames. `amplitude` is length in per-frame travels; `density` is lines per frame. They express speed without replacing the subject, so keep their cover small, keep them behind the contact point, and cut them when the subject stops. They follow the path the frames actually have; a line that points against the action means the velocity was measured on the wrong foreground, so check `--protect` and the base.

## Scan lines and phosphor

`scanline` puts dark lines at `pitch` px with `duty`, optional RGB `triad` structure, `persistence` (each frame keeps a share of the last, leaving trails) and `interlace` (alternate fields dim, a flicker). Coordinate it with the delivered sampling: lines finer than about two and a half pixels alias; design the effect at output size, not magnified, and re-check after any resize. The readable letter core is the invariant: sweep `amplitude` and read the silhouette overlap of the type. Strong interlace plus persistence is a flicker source, so screen it.

## Contour as a boundary

`contour` fills the inside of the subject's contour with another image (`texture=stripes` or `noise`) and hides a share of it behind drifting bars. It tests whether a figure stays recognisable when its contents are replaced and partly obscured. Read the silhouette overlap against the hidden share to find where recognition fails during the reveal, then tune priority between the inner image and the contour and re-run at the delivered size. A contour broken by too many bars stops being a boundary.

## Failure signatures

| Seen | Cause | Correction |
|---|---|---|
| Round trip is not the original | edit applied at amplitude 0, wrong basis size | check amplitude 0; power-of-two bases pad and crop |
| Grid of squares | block edit | smaller or larger block; edit the whole frame |
| Halo beside edges | low-pass ringing, or a pyramid band boosted | gentler cut; lower gain; mask the edges |
| Detail gone from a picture meant to keep it | diffusion past the point | stop earlier; lower `kappa` |
| Landmarks slide | field not constrained at them | check `landmark_displacement_px_max`; reduce amplitude |
| Echoes read as copies | spacing times speed above subject width | reduce spacing or count |
| Moire or crawl in scan lines | pitch near the output sampling | design at output size |
| Speed lines point the wrong way | velocity measured on the wrong foreground | set the base or the mask |

## Completion checks

- [ ] Amplitude 0 returns the picture (spectral and pyramid).
- [ ] The envelope was run; the chosen setting is inside its window.
- [ ] Landmarks, type or the subject were named and their survival measured.
- [ ] The effect was judged at the delivered size and speed.

# HDR, Wide Gamut and Display Transforms

> **Load when:** picture leaves standard dynamic range or the sRGB gamut: scene-linear renders that need a view transform, HDR masters in PQ or HLG, graphics and type placed in HDR, wide-gamut (Display P3, Rec. 2020) delivery, previews on displays of a different peak, SDR versions derived from HDR, or HDR metadata.

## Keep gamut, range and referral separate

Three independent properties are often blurred into "HDR":

| Property | Question it answers | Examples |
|---|---|---|
| gamut (primaries) | how saturated a colour can be | sRGB/Rec. 709, Display P3, Rec. 2020 |
| dynamic range (transfer, peak, black) | how bright and how dark, in absolute terms or relative to white | SDR (sRGB, BT.1886 gamma 2.4), PQ (absolute, to 10,000 cd/m²), HLG (relative to the display's peak) |
| referral | whether values describe light in the scene or light from a display | scene-linear renders and camera data; display-referred grades and graphics |

A P3 SDR image is wide gamut without being HDR; an HDR master can hold only Rec. 709 colours inside a Rec. 2020 container. State all three for every stage in the pipeline graph (`references/colour-management-proof-and-delivery.md`).

## Scene light needs a view transform per display

Scene-referred values have no top: a sun at 5,000 times diffuse white is a valid pixel. Between scene light and any display sits a view transform that decides how highlights roll off, how saturated light desaturates toward white, and how mid-grey sits (an OCIO display/view such as an ACES output transform, AgX or a filmic curve, or a renderer's own). Rules:

- Choose the view transform before grading and lighting, because it is part of the look: changing it later changes every decision made through it.
- Use one view transform family per delivery set, rendered once per display target (SDR sRGB, Rec. 709 video, HDR PQ 1000 cd/m²), so the targets differ only where the displays differ.
- Never clip scene values to make them fit; clipping before the view transform turns soft highlights into flat patches and hue-shifts saturated light.
- Where no managed view transform exists and a single SDR image must be made from scene light, use `scripts/capture_merge.py tonemap` (Reinhard, filmic, an ACES-style fit, or a local operator) as `references/capture-merge-and-tone-mapping.md` describes.

## Put light on an absolute scale for HDR

HDR display light is specified in cd/m². ITU-R BT.2408 sets reference white (diffuse white, a white card, graphics white) at 203 cd/m², which is 58% of the PQ signal and 75% of the HLG signal on a 1000 cd/m² display. Everything above it is highlight headroom: specular glints, lights, sun, fire, emissive graphics accents.

- **PQ** (SMPTE ST 2084) encodes absolute luminance. Masters are commonly graded on a 1000 cd/m² display with Display P3 primaries inside a Rec. 2020 container (HDR10 and similar). Displays below the mastering peak tone-map the excess themselves.
- **HLG** (BT.2100) encodes scene-relative light; the display applies a system gamma that depends on its own peak (1.2 at 1000 cd/m²), so the same signal adapts to brighter and dimmer displays and degrades gracefully on SDR ones. It suits broadcast and live work.

`scripts/hdr_delivery.py encode --frames renders/ --out-dir master/` turns linear frames (`.hdr` or `.npy`, or PNG read as linear) into 16-bit Rec. 2020 PQ PNGs (`--transfer hlg` for HLG):

| Option | Use |
|---|---|
| `--white-nits` (default 203) | what 1.0 in the input means; keep diffuse white at reference white and let highlights exceed it |
| `--encoding srgb` | the PNG input is sRGB-encoded graphics; its white lands at `--white-nits` |
| `--primaries` | the input's primaries (`srgb`, `display-p3`, `rec2020`, `acescg`); colour is converted into Rec. 2020, never stretched to it, and colour outside Rec. 2020 is desaturated toward its own luminance |
| `--mastering-peak`, `--mastering-black`, `--mastering-primaries` | the mastering display; light above its peak is rolled off with the BT.2390 EETF (`--peak-handling clip` cuts it instead) |
| `--roll-off maxrgb` (default) or `rgb` | roll off on max(R,G,B), keeping hue and saturation, or per channel, desaturating highlights toward white the way many displays do |
| `--peak-percentile` | set the roll-off's source peak below the absolute maximum so isolated hot pixels do not compress everything else |
| `--hlg-peak` | the HLG reference display (1000 cd/m²); HLG output passes through the BT.2100 inverse OOTF so reference white sits at 75% |

One source peak is taken for the whole sequence, so the roll-off does not breathe from frame to frame. PQ files carry `cICP`, `mDCV` (mastering display) and `cLLI` (MaxCLL, MaxFALL) chunks as PNG's third edition defines them; HLG files carry `cICP`. The report gives MaxCLL and MaxFALL (CTA-861.3: the brightest pixel's max(R,G,B), and the highest frame average of max(R,G,B), in cd/m²) and the HDR10 strings for encoders: `master_display`, `max_cll` and a ready `x265_params`.

## Spend highlights as a scarce resource

HDR makes brightness a stronger attention cue than in SDR; used everywhere it stops meaning anything.

- Keep most of the picture at or below reference white; reserve headroom for the few things that should glow. `hdr_delivery.py stats` reports, per frame, the area above reference white and above four times it, and warns (`large-highlight-area`) when more than a tenth of a frame sits above 4 x reference white.
- A high frame average costs more than a high peak: many displays limit full-screen brightness and dim the whole picture when MaxFALL is high (`high-frame-average` above 400 cd/m²), and a bright full field is tiring over a long sequence.
- Moving highlights carry their energy into motion blur and glow: blur them in linear light before any roll-off, and check the streaks after roll-off, where a smeared highlight can flatten into a uniform bar.
- Flash criteria (WCAG 2.3, broadcast rules) are defined on SDR relative luminance. Screen the SDR version with `scripts/luminance_flicker.py` as `references/contrast-luminance-and-flicker.md` describes, and check the HDR master's frame-average steps (`average-level-jump`, more than a stop between frames). An HDR flash is brighter in absolute terms than its SDR counterpart, so keep HDR swings no larger than the SDR version's.

## Place graphics and type in HDR

- Put graphics, titles and subtitles at reference white (203 cd/m²) or below, not at peak: white type at 1000 cd/m² glares beside picture whites and blooms on displays with local dimming. `hdr_delivery.py stats --graphics-mask mask.png` measures the graphics' median luminance and warns when it is outside 0.6 to 1.5 times reference white.
- Bring SDR brand colours in by converting their colorimetry (`--encoding srgb --primaries srgb`), not by stretching sRGB values onto Rec. 2020 primaries, which oversaturates every colour.
- Emissive accents in graphics (a glowing line, a light leak) can use headroom; decide how much per element and keep it consistent across shots.

## Preview and derive for real displays

Most viewers' displays do not reach the mastering peak, and their tone mapping varies by make and mode.

- `hdr_delivery.py view --frames master/ --out-dir v600/ --target display --peak 600 --source-peak 1000` shows the master rolled off for a 600 cd/m² display with the BT.2390 EETF, the reference behaviour that many displays approximate. Inspect highlight separation, skin and graphics in it.
- `hdr_delivery.py view --frames master/ --out-dir sdr/` (`--target sdr`) makes an sRGB preview: reference white toward SDR white, highlights rolled off into the top of the range (`--headroom` above 1 gives them more room), Rec. 2020 brought into sRGB by OkLab chroma reduction. It is a preview of how the master reads in SDR, not an SDR deliverable.
- A real SDR version is its own trim or grade made through the same view transform family, keeping the hierarchy of the HDR grade: what is brightest, what is the focus, what separates from what. Clipping the HDR master into SDR loses every highlight relationship. Where the platform uses dynamic metadata (Dolby Vision, HDR10+), the per-shot trims come from that system's own tools.

## Deliver wide-gamut SDR where it is honoured

Display P3 SDR is widely displayed correctly by operating systems and browsers that honour tags; untagged or unmanaged paths show the same numbers as sRGB, oversaturated. Deliver P3 only with tags, and keep an sRGB version for everything else: `scripts/colour_delivery.py convert --output-space display-p3` for the P3 file, `--output-space srgb` (OkLab chroma reduction by default) for the fallback. List brand and data colours as `gamut_cases` in the pipeline graph so the audit says which outputs cannot hold them, then decide each one's sRGB equivalent (`references/gamut-palettes-and-roles.md`).

## Encode and verify HDR video

Encode PQ frames with a 10-bit codec, the BT.2020 matrix, PQ (`smpte2084`) or HLG (`arib-std-b67`) transfer tags and Rec. 2020 primaries tags, passing the HDR10 metadata: `scripts/colour_delivery.py encode --frames master/ --out spot.mp4 --primaries rec2020 --matrix bt2020 --transfer-tag pq --codec-args='-c:v libx265 -preset slow -crf 16 -pix_fmt yuv420p10le -x265-params <x265_params>'`. Its report reads the stream's tags back and measures the decoded frames in BT.2124 dE ITP (about 1 is a just-noticeable difference; 10-bit PQ quantisation with 4:2:0 alone reaches 1 to 2), traces any matrix or range mismatch, and measures detail and chroma loss. Then check that the platform's own ingest accepts the tags and metadata; platforms publish their HDR specifications, and the specification outranks any default here.

## Proof on displays you have actually seen

- Judge HDR on an HDR display in its reference or most accurate mode, in a dim room (BT.2100's reference viewing environment has a 5 cd/m² surround), then on the consumer displays that matter: televisions with their dynamic tone mapping on and off, phones and laptops with HDR video support.
- Judge the SDR version on an SDR display, not as the HDR display's SDR mode.
- Any display class, player or platform not actually viewed is NOT RUN, not inferred from metadata: tags and metadata say what was intended, not what a given display does with it.

## Failure modes to catch

- Treating HDR as brighter RGB, with no stated transfer, primaries or reference white.
- Graphics and type at peak brightness, or sRGB values stretched onto Rec. 2020 primaries.
- Highlights everywhere, a high frame average, or a roll-off that changes from frame to frame.
- An SDR version made by clipping the HDR master, or HDR judged only on an SDR monitor.
- A P3 file delivered untagged, or a stream whose matrix, transfer or metadata disagree with its pixels.

## Completion checks

- [ ] Gamut, transfer, peak, reference white and referral are stated for every stage.
- [ ] One view transform family serves every display target.
- [ ] Graphics sit at or below reference white; highlight area and frame average are deliberate.
- [ ] MaxCLL, MaxFALL and mastering metadata come from the delivered frames and travel with them.
- [ ] Previews for lower-peak and SDR displays were inspected; the SDR version is a trim or grade, not a clip.
- [ ] Each display class was viewed or marked NOT RUN.

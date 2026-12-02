# Medium Capability and Compatibility

> **Load when:** choosing between static SVG, CSS- or SMIL-animated SVG, GIF, APNG, WebP, video, Lottie or a scripted micro-widget for a real target surface; planning fallbacks; working within network limits; or adding a QR or other machine-readable code

## Inventory the host before choosing a medium

List what the actual surface does with an asset, for each place it will appear (repository page, profile page, mobile web, native apps, documentation site, chat previews, email):

- how it is embedded: `<img>` or Markdown image (an isolated image document), `<picture>`, inline SVG, `<object>`, or a web component;
- what it executes: SMIL, CSS animation, scripts (an image embed runs none), media queries for colour scheme and reduced motion;
- which formats it decodes and whether animation plays (some native clients and previews show only the first frame);
- how it fetches and caches: proxies, size limits, cache headers, and whether relative paths resolve;
- what it sanitises: `<style>`, `foreignObject`, external references, inner links;
- whether the reader can pause motion, and whether the host applies the user's reduced-motion setting.

Test the real path, not a local browser preview. A browser supporting a feature does not mean every client of the host does.

## Know the GitHub README path (as observed in 2026 research)

These observations come from August 2026 research and public implementations; verify them on the current host before relying on them.

- README Markdown becomes sanitised HTML; external images are fetched through Camo, an anonymising proxy with a 5 MiB response limit, a few redirects and a 10 s timeout in its reference configuration. Repository-relative images resolve per branch.
- An SVG shown through `<img>` is an isolated image document: scripts never run, external images, fonts and stylesheets do not load (Camo's policy allows `data:` images and inline styles), links inside the SVG are not clickable, and it does not inherit the page's `currentColor` or CSS variables. `foreignObject` is unreliable.
- SMIL animation has the strongest evidence of playing in README images; CSS animation inside the SVG also appears in deployed projects but sanitisation behaviour has been reported inconsistently. GIF is accepted and plays; APNG and animated WebP are accepted image types but lacked deployment evidence. Native GitHub apps were untested.
- Light and dark variants are dependable through `<picture>` with `prefers-color-scheme` sources, or explicit theme parameters; not through `currentColor`.
- The whole badge is one image inside one outer link; per-segment links need `<object>`, which README sanitisation removes.

## Pick the simplest medium that keeps the behaviour

| Need | Medium |
|---|---|
| Sharp text and shapes, no motion | static SVG |
| A finite vector transition in an image embed | SMIL SVG with a settle-first base state, plus a static partner |
| A finite transition that must honour reduced motion by itself | CSS-animated SVG (test the host), or SMIL with a CSS-swapped still copy |
| Raster texture, photos, or drawn frames | GIF for reach (binary alpha, 256 colours); APNG for lossless colour and soft alpha where supported; animated WebP for size where supported, behind a fallback |
| Longer motion with sound or many frames | video with a poster frame, outside a badge row |
| Interactive states, hover, input | a scripted widget on a surface that runs script, never an image badge |
| After Effects or design-tool motion on web or apps | Lottie, checked in the real player |

Do not demand animation where the surface treats assets as static: the still must stand alone.

## Treat Lottie as a player contract

A Lottie file maps layers, anchors, frame rate, keyframe times, in and out points and asset references into JSON that a specific player renders. Players support different feature subsets (expressions, some effects, text, masks, mattes), so export the animation, open it in the actual player used in production, and check every frame range and every referenced image or font resolves from the packaged location. Keep a still frame or SVG fallback for surfaces without the player.

## Build a fallback chain

Each richer format falls back to one that keeps the same settled meaning:

- animated SVG -> static SVG of the settled state;
- animated raster -> a still PNG of the settled state (not the first frame, which may be blank or mid-transition);
- video -> poster image;
- scripted widget -> its settled static state as an image.

When the inner format cannot adapt itself, choose at the host level: `<picture>` with `prefers-reduced-motion` and `prefers-color-scheme` sources, or format sources with an `<img>` fallback. Fallbacks must carry the same essential information.

## Work within network and storage limits

Badges load with everything else on a page, often on slow mobile connections. Keep the animated asset small (an SVG badge is a few kilobytes; a GIF badge can be tens), give it the right dimensions so layout does not shift while it loads, and make sure a failed or slow load leaves something useful (an alt text, a sized placeholder, a cached last good image). For badges fetched from a live endpoint, the endpoint's failure must produce a visible "unavailable" image, not a broken image icon or a stale success. Test on a throttled connection.

## Use machine-readable codes as a deliberate operation

A QR code or other machine-readable code in a compact artefact moves a viewer to a destination or hands a device a payload. Treat it as a production requirement:

- Record the exact payload (URL, deep link, contact, Wi-Fi configuration), the error-correction level, and the minimum module size for the scan distance and medium before styling the artwork around it.
- Keep a decodable version at the point of use. Compression, palette reduction, motion, overlays and decorative frames must not push contrast or the quiet zone below what scanners need. Stylised codes need higher error correction and a real scan test on several phones.
- Never animate the code itself; motion blurs modules and defeats scanning mid-cycle.
- Confirm the destination is current and matches the artefact's other claims. A code pointing at a superseded version or campaign is its own kind of staleness.
- Provide the URL or action as visible text beside the code.
- Decode the final rendered code (from the delivered file, at delivered size) and compare the payload with the intended one.

## Record only operational requirements

Keep compatibility notes specific to the tested environment and date, in the form "SMIL played in the repository README in Chrome <version> and Firefox <version>, checked <date>". Do not generalise one browser's behaviour to all clients, and do not turn tool findings into permanent claims.

## Failure modes to catch

- Assuming all SVG animation methods work in image embeds, or that scripts or external fonts load.
- Animation with no still fallback, or a fallback that is the first frame.
- An interactive widget built for a surface that treats it as a static image.
- One browser sandbox result generalised to every client and app.
- A machine-readable code stylised, compressed or animated past its scan tolerance, or pointing to a stale destination.

## Completion checks

- [ ] The host's embedding, execution, formats, caching and sanitisation are known for each surface.
- [ ] The chosen medium is the simplest that keeps the behaviour; the fallback chain keeps the settled meaning.
- [ ] Network failure and slow loads leave something useful.
- [ ] Any machine-readable code decodes from the delivered file at size, with a text alternative.

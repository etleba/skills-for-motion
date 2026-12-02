# Embedding, Packaging and Delivery

> **Load when:** packaging badge files, writing the embed snippet and alt text, wiring the outer link or an action badge, deciding how and when the image is regenerated, sizing format variants, or validating a bundle before release

## Decide how fresh the image must be

Data velocity chooses the architecture:

- **Changes with commits or daily**: generate the SVG in CI (a scheduled or per-commit workflow) and commit it, or publish it as a release asset. Freshness is the schedule; there is no live service to fail.
- **Must change on every view**: a standard service (Shields and its JSON endpoint) or your own endpoint. Then the endpoint needs explicit cache headers with a validator, a visible "unavailable" or "stale" image for failures and rate limits, and monitoring. Image proxies add their own cache in between.
- **Never changes**: a static file in the repository.

Regenerate when the source event requires it (a new run, a new release), not on a timer that outpaces the data. Keep the last good image when a refresh fails, and print the measured-at time so a stale image says so. After each regeneration, fetch the delivered image (through the proxy, if there is one) and confirm it changed. Hosting a live endpoint only to animate a fact that changes daily is cost without benefit.

When the badge summarises a feed (issues, downloads, runs), collect a bounded window, page through it completely, deduplicate, and pass on both the values and their window and availability (see the data reference).

## Package the artefact family

A delivered badge is usually several files:

- the animated asset;
- its static partner: the settled state, same size, used for reduced motion and as the fallback;
- light and dark variants when the background varies;
- the embed snippet;
- a manifest when a tool consumes it (`assets/badge-manifest.schema.json`, checked by `validate_badge_bundle.py`).

Name files predictably (`build-status.svg`, `build-status-still.svg`, `build-status-dark.svg`), give every image explicit width and height so the page does not shift, and include only what the deployed badge or the integrator needs.

Resources inside an SVG image must travel with it: image embeds load no external images, fonts or stylesheets. Draw with native shapes and `<text>`, inline any raster as a `data:` URI (it inflates size and memory), and size embedded rasters for the largest size they will be displayed at, not larger. Resolve every path the same way for every surface; a relative path that works in the repository may not work on a package registry page.

## Write the embed

```html
<a href="https://ci.example.org/runs/latest">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="build-status-still.svg">
    <source media="(prefers-color-scheme: dark)" srcset="build-status-dark.svg">
    <img src="build-status.svg" width="104" height="20" alt="Build: passing on main, checked 06:54 UTC">
  </picture>
</a>
```

- `<picture>` lets the host choose the still for reduced motion and the variant for dark mode, because the image itself cannot see the page's settings. The first matching source wins, so put the most specific first: with dark variants, add `media="(prefers-reduced-motion: reduce) and (prefers-color-scheme: dark)"` pointing at the dark still before the two shown here. Test on the host: some sanitisers strip `<picture>` or `media` attributes.
- In Markdown-only contexts, use `[![alt](build-status.svg)](link)`; there is then no reduced-motion fallback, so keep the motion short and finite.

## Write alt text that carries the state

The `alt` text is the badge's accessible name and its text equivalent. Write the essential subject, state and freshness ("Build: passing on main, checked 06:54 UTC"), not the file name or "badge". When the image is a link or an action, name the destination or action ("Install in VS Code"). If the information does not fit, put a longer explanation next to the badge or on the linked page. Decorative badges in a row of meaningful ones still need text that says what they are; an empty alt is only right for pure decoration.

## Make the outer link do the action

The whole badge is one image inside one link; drawn "buttons" inside the image are not separate controls. Point the link at evidence (the exact run, report or release) or at a real action:

- For an install or configure badge, build the deep link from the target's documented parameters, URL-encode the payload, decode it again and compare with the intended configuration, and keep the payload minimal (no secrets, least privilege).
- Provide an ordinary fallback next to it (the manual command or settings), because clients without the handler cannot follow the deep link.
- Never let an image badge imply controls it does not have.

## Prepare format and crop variants

When the same mark also appears as a social preview card, an app tile or a slide, recompose for each aspect ratio: keep the identity and the reading order, move elements rather than cropping them, and leave intentional off-frame continuation only where it reads as deliberate. Check each variant at its own display size and in motion if it animates.

## Define host control

Document for integrators: which file is the still, how reduced motion and dark mode are selected, whether the badge replays on reload, and how a host can pause or hide a persistent animation. An image badge cannot be paused by the host, so do not let it persist: give it a finite play count and a settled still (see the loops reference). For inline SVG or a component, serve the static partner when `prefers-reduced-motion: reduce` is set and provide a pause or hide control; test both in the host. Keep the accessible state text outside a decorative image when the host allows it.

## Validate the bundle from a fresh copy

Copy the bundle to a new location (or extract the release archive) and run `validate_badge_bundle.py manifest.json`. It checks that every path stays inside the bundle and exists, hashes match, declared formats, sizes and play counts match the real files, animated files animate and static ones do not, every animated asset has a same-size static partner, SVGs pass the image-embed lint, budgets hold, and the snippet references only bundle files, has alt text and an absolute link. Then open the snippet in the real host.

## Failure modes to catch

- A live endpoint for slowly changing data, or no visible failure state for a live one.
- An SVG that depends on an external font or image.
- No static partner, or a still that shows a different state from the animation's end.
- Alt text that names the file instead of the state.
- Drawn controls inside an image, or a deep link that was never decoded and checked.
- A bundle that validates in the working folder but not from a fresh copy.

## Completion checks

- [ ] Regeneration matches the data's velocity; failures show as failures; freshness is printed.
- [ ] The bundle holds animated, static and theme variants with explicit sizes and no external dependencies.
- [ ] The snippet chooses still and theme variants, alt text carries state and freshness, and the link is evidence or a checked action.
- [ ] `validate_badge_bundle.py` passes on a fresh copy and the snippet was viewed on the host.

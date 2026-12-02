# Implementation Handoff and Proof

> **Load when:** reduced variants, preference handling and alternatives are about to be handed to someone who builds or hosts them; when the delivered file, not the source, must be proved; when media must load on a constrained connection; or when an image acts as a link or control.

## Hand off behaviour, not aspiration

Write the standard and the reduced or static behaviours in implementation terms: the triggers and preferences that select each, who owns each state, timing, focus and status requirements, and the fallback assets. Give the reason for each accessibility behaviour so an engineer can keep its function if the implementation changes. Keep each requirement next to the component or state it governs, and put essential behaviour in a component contract, not only in prose.

A useful handoff contains:

- the reduced spec and its comparison with the full one (`inclusive_motion_builder.py reduce` and `compare` outputs), and the states and facts audited (`reduced_motion_audit.py`);
- the markup that serves the still or the reduced source (`inclusive_motion_builder.py snippet`), with the alt text and, for a link, the destination;
- the preference rules and how a mid-task change is reconciled;
- the exact files that were screened and checked (names and sizes), and the commands that ran on them;
- what was not run.

## Prove the delivered artefact

Test the delivered thing, not the source settings: preference handling, state equivalence, focus and action parity, media integrity, and the relevant safety screens, after bundling, because paths, caching and fallbacks change. Run `scripts/host_preference_lint.py` on the built site and `scripts/rendered_state_check.py page` on the built page in the conditions that matter (`default,reduced-motion,forced-colors`, a 320 px viewport), screen delivered media with `scripts/flash_luminance_audit.py`, and measure exposure on the delivered clips. Verify embedded external media separately from inline behaviour: a host's preference or scripting boundary can differ for an image, a video and an SVG.

State honestly what was exercised: which browsers and devices, which assistive technologies, which people. Mark untested screen readers, physical devices and any comfort evaluation NOT RUN. Do not claim broad assistive-technology support from visual browser testing.

## Make the fallback resilient

A static asset should communicate the stable or result state, not an arbitrary frozen frame. Failure to load an animation must not remove essential content or actions. Prefer progressive enhancement: core information and action work first, motion enriches them.

- **Constrained networks and devices.** Provide media variants, bounded downloads, a useful cached or offline state and graceful replacement when resources arrive late or fail; do not start background animation that keeps downloading while invisible. Test on the actual constrained connection and device, and record the file sizes in the handoff.
- **Image links.** A compact image whose outer link starts an installation, configuration or destination must have an accessible name that carries the action or destination and a reachable ordinary alternative when the client cannot handle it. Construct the destination's supported parameters, decode the payload and target to check them, and do not treat the image as an interactive document because its pixels resemble separate controls. Do not perform any installation or external action while testing.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| a reduced-motion manifest with no implemented path | prose only | component contract and a rendered check |
| the still is a frozen mid-transition frame | frame zero used | design the still |
| claims of screen-reader support from a visual test | evidence stretched | name what was tested |
| essential behaviour only in handoff prose | no contract | put it on the component |
| passes in source, fails after bundling | paths or caching changed | rerun on the built output |
| image link announced as "image" | alt text names nothing | alt carries the destination |

## Completion checks

- [ ] The implementation contract names triggers, states, focus and status requirements and fallbacks.
- [ ] The delivered artefact, not only its source, was exercised and screened, and the files are named.
- [ ] Untested environments, devices, assistive technologies and people are marked NOT RUN.
- [ ] Failure to load motion leaves content and actions intact.

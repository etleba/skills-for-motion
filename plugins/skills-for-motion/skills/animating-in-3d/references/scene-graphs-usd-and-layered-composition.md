# Scene Graphs, USD, and Layered Composition

> **Load when:** structuring layered scenes, USD-like composition, references/payloads/variants, stable scene identity, load policy or non-destructive overrides.

Use this workflow when a 3D motion system must remain editable across shots, variants, departments, renderers, or downstream tools rather than being flattened into a single opaque scene.

## What this workflow owns

This workflow owns scene graph structure, namespace, composition layers, authored-vs-derived state, variants, instancing boundaries, load policy, time samples, and non-destructive overrides. It does not own artistic staging or interchange export details already covered elsewhere.

## Start from the authored unit of change

Treat the scene graph as a dependency system, not merely an object hierarchy. Separate:

- **identity:** what the asset/object is;
- **placement:** where an instance lives in the shot;
- **look:** material/light-facing opinions;
- **animation:** time-varying transforms/deformation;
- **simulation/cache:** baked or procedural state;
- **shot override:** local deviations from the reusable asset;
- **variant choice:** alternatives that preserve a stable asset interface.

If two departments need to change the same file to do unrelated work, the composition boundary is wrong.

## Composition strategy

Prefer the simplest composition mechanism that preserves the needed namespace and override semantics.

- Use **sublayers** when several layers share a namespace and should resolve primarily by opinion strength.
- Use **references** when composing an asset or prim into another namespace or when reusable encapsulation matters.
- Use **payloads** for heavy scene content that should be selectively loaded.
- Use **variants** for coherent alternatives such as proxy/render, material set, rig state, or approved design variant. Build material sets from families that share an optical response and its controls, with scale, wear and lighting variants of each family, rather than a one-off shader per asset.
- Use **inherits/specializes** only when class-like reuse actually clarifies the model; they are not substitutes for ordinary references.

Do not create deep composition graphs because USD permits them. Every additional arc should correspond to a real ownership or reuse boundary.

## Stable identifiers beat file paths

Animation, constraints, look assignments and review notes should target stable prim/object identity. File layout is a storage concern; scene identity is a semantic concern. A robust pipeline survives file relocation, layer insertion and alternate asset resolution without silently re-binding animation.

Record:

- canonical scene path/prim path;
- asset identifier/version;
- coordinate-system contract;
- timeCodesPerSecond / framesPerSecond assumptions;
- authored units and up axis;
- variant selections that materially change topology or shading;
- payload/load assumptions.

## Time is part of composition

Time-varying data may arrive from multiple layers. Before combining them, reconcile:

- start/end ranges;
- time sample density;
- frame-rate/time-code interpretation;
- retiming or layer offsets;
- default values versus explicit samples;
- whether downstream consumers interpolate or step values;
- whether topology is time-varying.

Layer offsets can retime a layer, but retiming does not make an incompatible cache or topology safe.

## Working-set design

For large shots, load policy is a design variable. Keep low-cost proxies, bounds, cameras, metadata and controls available while deferring heavy geometry/volumes through payload-like boundaries. The working set should support layout and timing decisions without requiring render-resolution assets.

Do not confuse "not loaded" with "not part of the shot." Review tools must expose load state so missing payloads do not masquerade as empty content.

## Failure patterns

### Override spaghetti

Symptoms: a value changes but nobody can explain which layer won; artists compensate by adding stronger overrides.

Repair: inspect the composition stack, identify the strongest opinion, and collapse redundant local overrides. Prefer one accountable layer per intentional change.

### Namespace churn

Symptoms: animation/constraints break after republishing an asset.

Repair: stabilise public prim/object paths and introduce structural changes behind versioned interfaces or explicit migration.

### Variant abuse

Symptoms: every small parameter becomes a variant.

Repair: reserve variants for coherent states. Ordinary animatable/custom properties are better for continuous or combinatorial parameter space.

### Payload surprise

Symptoms: a shot looks correct in one tool but incomplete in another because load policy differs.

Repair: declare required payload state in the shot/handoff contract and validate it.

## AI-native use

An agent can reason over the scene as a graph of identities, dependencies, opinions and time-varying channels. Each use needs the composed graph exported as data and its own check: conflicting authorship by listing every layer that holds an opinion on the same property, variant search by rendering each selection from the shot camera, change planning by tracing the dependants of an edit first (`scripts/scene_composition_lint.py` reports cycles and unresolved dependencies). This enables:

- automated detection of conflicting authorship;
- search over variant/load configurations;
- dependency-aware change planning;
- scene simplification before expensive render/generation;
- generation of shot-local override layers rather than destructive edits;
- comparison of composed states without duplicating base assets.

The machine representation should preserve the composition graph rather than flattening everything into a human-friendly outliner screenshot.

## Validation

Before handoff, prove:

1. no required dependency resolves ambiguously;
2. intended variants and payloads are explicit;
3. units/up-axis/time-code assumptions are consistent;
4. animated bindings target stable identities;
5. shot overrides are localised and explainable;
6. the composed result at representative frames matches the reviewed candidate.

Use `scripts/scene_composition_lint.py` for deterministic graph and dependency checks. It cannot establish whether the composition is aesthetically or organisationally wise.

## Resolve a local composition before flattening it

For renderer-agnostic planning or tests, `scripts/scene_composition_resolve.py` can resolve explicit layer strength, enabled/load state, variant selection, time scale/offset and property opinions at requested scene times. Its output includes the winning layer for every resolved property.

Use that result to expose unintended strong overrides, missing payload state or retimed opinions before destructive flattening. It is not a USD implementation: native USD composition, value resolution, list editing and asset resolution remain governed by USD itself. The local resolver is a small inspectable model for the subset of composition decisions encoded in its JSON contract.

When a shot is published to a format with weaker composition semantics, bake or flatten only after the composed result is known. Preserve stable object identity and enough source-layer information to reproduce the chosen shot state.

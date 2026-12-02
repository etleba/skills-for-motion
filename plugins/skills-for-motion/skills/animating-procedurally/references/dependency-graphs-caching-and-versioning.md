# Dependency Graphs, Caching and Versioning

> **Load when:** a procedural result is built in stages that cache their output (baked simulations, noise fields, scatters, rendered layers), when an edit must rebuild only what it reaches, when a long render must resume after interruption, when order or feedback between operations is in question, or when cached work must be retimed or regenerated from a changing source.

Contents: what a node depends on; writing the graph; planning a rebuild; order, cycles and feedback; verifying and resuming; recording keys; regenerating from a source; retiming cached results; constraint graphs; versioning; failure signatures; completion checks.

## What a node depends on

A cached stage is only as trustworthy as its list of inputs. A node's output is a function of its code, parameters, seed, the files it reads, the environment it runs in, its frame range and the outputs of the nodes upstream. Anything the graph does not declare is a hidden dependency that no key can see: a global setting, an environment variable, the time of day, a locale, a thread count, a GPU driver whose results differ. Declare each of them as a parameter or in the environment, or remove it.

Make the graph reflect what the build actually runs. A graph file that says one thing while the renderer reads another is a diagram, not a dependency record; the keys must be computed from the same declarations the build uses, and the build must use the keys to decide what to run.

## Write the graph

The graph is a JSON file (`assets/procedural-graph-cache.schema.json`, checked by `scripts/_schema_check.py`); paths in it are relative to the file.

```json
{"graph": "lantern-field", "environment": {"python": "3.12.10", "numpy": "2.5.3"},
 "nodes": [
  {"id": "noise", "code": "noise_field_render@1", "params": {"scale": 4, "octaves": 4}, "seed": 7, "random": true,
   "inputs": ["mask.png"], "frame_range": [1, 48], "cache": {"pattern": "cache/noise.{frame:04d}.png"}},
  {"id": "scatter", "code": "seeded_instancing@1", "params": {"count": 300}, "seed": 3, "random": true, "upstream": ["noise"]},
  {"id": "trail", "code": "trail@2", "stateful": true, "frame_range": [1, 48], "restart_frames": [1, 16, 32],
   "upstream": ["scatter"], "cache": {"pattern": "cache/trail.{frame:04d}.png"}},
  {"id": "final", "code": "comp@5", "frame_range": [1, 48], "upstream": ["trail", "noise"]}]}
```

- `code` is a name and version or a commit; `code_file` names a file whose SHA-256 stands for the code. Use `code_file` for scripts you edit, so an edit invalidates the node without anyone remembering to bump a version.
- `params`, `seed` and `random`: a node that draws random numbers is marked `random` and must carry a `seed`; FAIL `unseeded-random` otherwise, because its cache cannot be reproduced.
- `inputs` lists the external files the node reads; their SHA-256 enters the key. A missing file marks the node stale.
- `upstream` lists the nodes whose output it consumes; their keys enter its key, so a change anywhere upstream changes every key below it.
- `frame_range`, `stateful` and `restart_frames`: a stateful node's frame depends on the one before it, and `restart_frames` are the frames at which all hidden state (velocities, accumulated fields, generator state) is restored, so a run can begin there. Mark a checkpoint only when everything needed is stored.
- `changed_from_frame`: set it when only an animated parameter changed and you know the first frame it affects.
- `cache`: `pattern` is the per-frame path with `{frame}` (for example `cache/terrain.{frame:04d}.png`), `size_outlier_ratio` sets how far from the median size a frame may be before it is flagged; `key` and `key_inputs` are written by `record`, not by hand.
- `environment` is included in every key. Put in it the application, library and plugin versions whose upgrade would change results.

## Plan a rebuild

`scripts/procedural_graph_cache.py plan --input graph.json [--target final] [--output plan.json]` (`--target` is repeatable and restricts the sequence to the ancestors of the named nodes; `--force` replaces an existing `--output`). The report gives:

- `nodes`: for each node its `key`, the `stored_key`, `stale`, the `reasons` (never cached; own inputs changed, naming which of code, params, seed, inputs, environment, frame range; upstream changed, naming which; input files missing), `invalid_from`, `rebuild_from` and `frames`;
- `rebuild_sequence`: the stale nodes in dependency order with the frame range each must be rebuilt for, which is the order in which to run them;
- WARN `rebuild-needed`, and FAIL `unseeded-random`.

How far a change reaches:

- A frame-independent node rebuilds only from the first frame the change reaches. When only animated parameters changed and `changed_from_frame` is set, that is the first affected frame; any other own change (code, seed, an input file, the environment, the frame range) rebuilds the whole range, because the tool cannot know which frames a changed input touches.
- A stateful node rebuilds from the latest `restart_frames` entry at or before the first invalid frame. A change to its code, or to anything before its first checkpoint, restarts it from its start.
- Downstream nodes inherit the earliest invalid frame of any stale upstream node, so a late edit upstream leaves earlier downstream frames valid.
- The change is judged against the stored `key_inputs`. A node with a stored key but no `key_inputs` reports "key differs" without saying which part changed.

A key proves that the declared inputs are unchanged. It does not prove that the build honoured them, so run the build from the plan's sequence and not from memory.

## Order, cycles and feedback

- **Operation order.** Before moving an operation earlier or later in a chain, test it: apply the pair in both orders on a representative case and compare the outputs, not the assumption. Order matters wherever state is dependent, information is lost (clamping, quantisation, resampling, premultiplication, rounding) or a boundary is irreversible. Compare the two results with `frame_manifest.py compare --a one/ --b two/ --fps 24`, and keep the order that gives the intended result; a swap that changes pixels is a design change.
- **Cycles.** `plan` refuses a same-frame cycle (FAIL `dependency-cycle`, listing the nodes) and also reports `unknown-upstream` and `self-dependency`. A real feedback loop passes through a stateful node that reads the previous frame, which gives it an explicit one-frame delay; draw it that way instead of closing the loop within a frame.
- **Is it a loop?** Trace a recurring change around its chain of influences. Mark which links reinforce and which correct, and where the delays are. A downstream bottleneck or a repeated symptom with an unrelated cause is not a feedback loop. Decide which link to change from what the trace shows, and test the intervention on that link.

## Verify and resume

`scripts/procedural_graph_cache.py verify --input graph.json [--output v.json]` follows each node's `cache.pattern` to the files on disk and reports per node `frames_expected`, `present`, `missing`, `empty`, `size_outliers`, `key_current` and `resume_from`.

- FAIL `empty-frames`: zero-byte files, the mark of an interrupted write. Delete them; write renders to a temporary name and rename on completion so a half file never has a final name.
- WARN `partial-cache`: frames are missing while the key is current. `resume_from` is the first missing frame, or, for a stateful node, the latest checkpoint at or before it. Resume there, keep the partial output apart from the validated set until it is complete, and never overwrite the source media.
- WARN `stale-cache-on-disk`: frames exist but the key changed. Rebuild them; do not resume from them or mix them with new frames. Resuming on file names or frame counts alone is how a stale half-cache gets finished with new code.
- WARN `size-outliers`: decode and look at those frames; a blank or truncated frame has a very different size.

Resume a long job on stable identity: the same inputs, parameters, seed and code give the same key, and a different key means start again for those frames.

## Record keys

After a node's frames are rebuilt and `verify` passes, `scripts/procedural_graph_cache.py record --input graph.json --nodes terrain,scatter --output graph.next.json [--force]` writes a copy of the graph with `cache.key` and `cache.key_inputs` set for the named nodes, so the next `plan` treats them as current. Record only what was rebuilt and checked: recording a node that was not rebuilt tells the next plan that stale frames are good. Keep the recorded graph with the cache it describes.

## Regenerate from a source

When a node depends on something that changes outside the project (a data feed, a repository, an asset library), choose the regeneration route from how fast the source changes and what freshness the output must show: regenerate on the source's own event or interval when the key changes, or on request when changes are rare. Regenerate through the same graph so the cache reflects it. If a refresh fails, keep the last good output and its age instead of publishing a partial or blank one, and show or log the age. After regeneration, fetch the delivered copy and compare it with the cache, because a stale delivery copy is the commonest failure.

## Retime cached results

When the requested timing changes, define the source time as a function of output time (build it with `curve_sampler.py` in track mode, with explicit keys) and decide per node:

- a node that is a pure function of time is re-evaluated at the new times; it is exact and needs no cache;
- cached stateful output can be interpolated between samples only where state identity and topology are stable and the samples are dense enough for the new rate; a contact, a birth, a topology change or a fast event between samples needs re-evaluation or re-simulation from the nearest checkpoint;
- velocities and blur scale with the derivative of the time map, so a slowed move needs its motion blur and speed-dependent effects recomputed, not stretched;
- a source time outside the cache must be handled in the map (hold, clamp or fail visibly), not left to extrapolate.

Compare the retimed result with a re-evaluation at several moments before accepting the cached route.

## Constraint graphs

A rig, attachment or constraint network is also a graph, and its faults hide in structure before they show in motion. Inspect it for endpoints that do not exist, duplicate or conflicting relations between the same pair, parts with no support, nodes with unusually many links, and order dependence (does the result change with the order of solving?). Cycles can be legitimate closed structures, and several constraints between two bodies can carry different relations, so judge each against the intent. Isolate the smallest interaction that misbehaves, with the rest removed or frozen, before changing any value. `plan` checks endpoints and cycles in a build graph; the rest is read from the graph itself.

## Version what rebuilds the result

Record the versions of the code, assets, parameters and environment that rebuild each output, in the graph and not in a separate note: `code` or `code_file`, `inputs` with their hashes, `seed`, `environment`. Bump a code identity when behaviour changes, even when the text does not (a dependency update). Keep derived artefacts attached to the keys of the inputs that produced them wherever stale reuse would be harmful. Dependency records describe what can invalidate a result; they do not approve it, and a key that matches says nothing about whether the frames look right.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| New code, old pictures | cache reused on file names, not keys | `plan`, rebuild the sequence, `verify` |
| Everything rebuilds after a small edit | environment or an early node changed | read `reasons`; set `changed_from_frame` for animated parameters |
| A simulation resumes with a jump | resumed from a frame that is not a checkpoint | resume from `resume_from`; store full state at `restart_frames` |
| Same graph, different frames on two machines | undeclared dependency (driver, thread count, environment variable) | declare it in `environment` or `params`; compare with `frame_manifest.py compare` |
| Half-finished cache looks complete | partial files kept with validated frames | write to temporary names; `verify` for empty and missing frames |
| `dependency-cycle` | feedback closed within a frame | route it through a stateful node |
| A refresh publishes a blank image | no last-good fallback | keep the last good output and its age |
| A slowed cache stutters or tears | interpolated across events | re-evaluate from the nearest checkpoint |

## Completion checks

- [ ] Every input the output depends on is in the graph (code, parameters, seed, files, environment, upstream), and random nodes are seeded.
- [ ] A rebuild was run from `plan`'s sequence, and `verify` showed no empty, missing or stale frames before keys were recorded.
- [ ] Resumed work started from a matching key, and from a checkpoint for stateful nodes.
- [ ] Order-sensitive operations were tested in both orders, and feedback passes through an explicit delay.
- [ ] Regenerated or retimed output was compared with a fresh evaluation, and the last good output survives a failed refresh.

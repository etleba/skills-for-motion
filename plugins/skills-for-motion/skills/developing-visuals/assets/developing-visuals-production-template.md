# Visual Development Worksheet

Fill this in for a real job, in order, and stop at the first section whose answer you do not have. Leave a field blank and say so rather than inventing it. Commands are run from the Skill's folder against the project's own files; paste the result lines you relied on, and write NOT RUN beside anything you did not run.

## 1. Question and thesis

- **Communication problem (one sentence):**
- **Audience and viewing condition** (who, where, how long, screen, sound, access needs):
- **Thesis:** because the story is about ___, experienced through ___, the world will behave visually like ___.
- **Primary visual tension:**
- **What is excluded** (prohibited defaults):
- **Proof scenes** (easiest, hardest, a transition, an exception):

## 2. Sources and references

| Reference or source | Quality studied | What must not transfer | Experiment it suggests |
|---|---|---|---|
| | | | |

Image-to-sentence test passed (yes / no):

## 3. World rules

| Domain | Rule (a relationship) | Reason | Allowed range | Exception trigger | Test |
|---|---|---|---|---|---|
| shape and proportion | | | | | |
| silhouette | | | | | |
| edge | | | | | |
| detail | | | | | |
| value and colour | | | | | |
| motion and deformation | | | | | |

## 4. Exploration

- **Axes** (mark each structural or cosmetic) and **conditions** it must survive:
- `scripts/exploration_matrix.py plan --spec exploration.json --output plan.json`:
- Cells rendered and laid out (`exploration_matrix.py sheet`):
- Board check (`scripts/variant_board_manifest.py board.json`), near-identical proofs found:
- Wedges run (parameter, range, failure edge):
- Direction chosen, the stop or pivot rule that ended exploration:

## 5. Frames

Frame set by class (identity, opening, quiet, peak, type, transition, wide, material, risk, responsive): list each and what it tests.

| Frame | Class | First read | Second read | Third read |
|---|---|---|---|---|
| | | | | |

- Real copy tested (shortest, median, longest):
- Alternate formats recomposed, not cropped:

## 6. Measured checks

| Question | Command | Result (PASS, WARN, FAIL, NOT RUN) | What I changed |
|---|---|---|---|
| Value groups and focal separation | `value_structure.py groups` / `ladder` | | |
| Survives a squint | `value_structure.py squint` | | |
| Read order | `saliency_sequence_proxy.py --region ...` | | |
| Silhouettes through poses and frames | `silhouette_lab.py extract` / `sequence` | | |
| Protected gaps | `silhouette_lab.py gaps --protect ...` | | |
| Cast redundancy | `silhouette_lab.py compare` | | |
| Edges, lost outline, edges through frames | `edge_figure_ground.py map` / `lost-found` / `temporal` | | |
| Detail density and passes | `detail_density_grid.py map` / `passes` | | |
| Size, blur, travel, compression | `styleframe_stress.py raster` | | |
| Render against design | `design_drift_overlay.py measure` / `views` | | |

## 7. Motion test

- Flat-layer block built (`layer_block.py annotate`, `block`), parallax set by depth:
- Mergers checked (`layer_block.py mergers`), frames fixed:
- Hardest interaction, smallest size, first and repeated viewing, reduced or fallback form watched at speed:
- What the test changed upstream (rule, asset, frame):

## 8. Viewer tests (only if run)

- Family sorting, alternation, threshold or ratings (`perceptual_trials.py`), number of viewers, result:
- Unfamiliar-viewer first read:

## 9. Handoff

- Target frames with binding qualities labelled; packets for each asset kind:
- Fixed / preferred / optional / unresolved:
- Assets open and render in the downstream path; no private dependencies:
- Reproduction test (two reconstructions compared):
- Not reviewed or NOT RUN, and why:

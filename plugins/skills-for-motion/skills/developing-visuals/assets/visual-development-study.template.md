# Shape, Silhouette and Edge Study

A bench sheet for the construction studies. Write the parameters before running a command, and keep the output beside this sheet so each study can be recreated.

## Primary masses

- Masses (three to five) and what each is for:
- `scripts/visual_development_builder.py mass-blockout --primitives "..." --output blockout.svg --annotate annotated.svg --png blockout.png`
- Centre of gravity, principal axis, share of the largest mass:
- Axes (base, gesture, gaze, counterbalance) support the action pose: yes / no

## Proportion ladder

- Invariant held, proportion varied:
- `scripts/visual_development_builder.py proportion-ladder --vary ___ --range ___ --steps 5 --output ladder.svg`
- Which step is the direction, and why:

## Shape family

- Dominant, supporting and scarce counterpoint forms:
- `scripts/visual_development_builder.py shape-family --count 5 --vertices ___ --angularity ___ --taper ___ --asymmetry ___ --seed ___ --output family.svg`
- Measured (`scripts/shape_language_lab.py features`): signal, circularity, tips, spread across the family:

## Silhouette variants

- Base polygon:
- `scripts/visual_development_builder.py silhouette-variants --points "..." --count 12 --jitter ___ --scale-jitter ___ --seed ___ --output variants.svg`
- Variants that stay recognisable at the smallest size (`scripts/silhouette_lab.py gaps --scales 1,0.5,0.25`):

## Edge study

- Contour:
- `scripts/visual_development_builder.py edge-study --path-d "..." --width-px ___ --output edges.svg`
- Hard, soft, graphic or broken, chosen for which boundary, and why:

Every command refuses to overwrite an existing file unless `--force` is given.

# Motion graphics production worksheet

Fill this in for a real job, top to bottom, and keep it beside the files. Cut any section the job does not touch. Commands are written as `python scripts/<name>.py ...`; run them from the Skill folder or give the full path, and put every output in the job folder.

## 1. Brief

- What the viewer should understand or feel, in one sentence that names an effect, not a style:
- Audience, viewing size and surface (phone, screen, projection), sound on or off:
- Length, frame rate, loop or one play, delivery formats and sizes:
- Fixed content (text, logo, data, credits) and what must survive every format:
- What must not happen (the anti-target):

## 2. Content and hierarchy

| Element | Role (title, support, label, ambient) | Rank (1 = first read) | Intended weight 0 to 1 | Notes |
|---|---|---:|---:|---|
| | | | | |

Run `layout_audit.py weights` on a settled frame with `--intended` and `--focal`; paste the order it finds and the competitors it names:

## 3. Graphic rules

- Frame, safe areas (action, title), margins:
- Grid: columns, gutter, baseline unit (`layout_audit.py grid`, `motion_graphics_builder.py grid` for the overlay):
- Spacing vocabulary, smallest to largest (`layout_audit.py spacing`):
- Scale roles and the ratio between adjacent roles (`layout_audit.py scale`):
- Reserved empty regions and what each is for (`layout_audit.py space`):
- Which relations stay fixed through time and which may transform:
- Variants (aspect ratios) and the relations that must hold in each (`layout_audit.py relations`):

## 4. Style frames and states

| Frame | Time (s) | Elements present | What it must show |
|---|---:|---|---|
| | | | |

Roles with rank, easing and duration, hold between moves, stagger. Compile with `styleframe_motion_plan.py` and keep the scene it writes. Record the one sentence each frame should become or do:

## 5. Vector assets

- Source files and the shapes that animate (ids):
- `svg_path_inventory.py` result: subpaths, closure, winding, nested transforms, unresolved or external references:
- Curve and corner decisions (`svg_curve_audit.py nodes|curvature|corners`); stroke width, join, cap, miter limit (`stroke`):
- Family balance (`optical_balance.py family`, `polarity`, `spaces`) and the corrections applied at delivered size:
- Linked or embedded resources, and the size each image is shown at (`svg_resource_pack.py check`):

## 6. Transitions

| From | To | Relationship kept (identity, position, colour, label, none) | Mechanism | Midpoint checked how |
|---|---|---|---|---|
| | | | | |

Pairing proposal from `transition_correspondence.py`; morph checks from `svg_path_morph.py compat` and `check`:

## 7. Timing

| Event | Start | End | Group | Easing | Weight | Why it moves |
|---|---:|---:|---|---|---:|---|
| | | | | | | |

`track_timeline.py sweep` peak and where it falls; `groups` and `allocate` findings; holds and the quiet layer; what repeats and the one dimension that changes (`repeat`):

## 8. Delivery

- Format and settings (SVG with SMIL, Lottie, frames, video, GIF) and why:
- Settled still that carries the complete meaning, and the reduced-motion version:
- Master kept (lossless or vector) and what is derived from it:
- Frame size, rate, colour and alpha convention, loop or end behaviour:
- Fallback where the target cannot play it:

## 9. Commands run and checks

| Command (with flags) | Input file | Output file | Result (PASS, WARN, FAIL, NOT RUN) | What I did about it |
|---|---|---|---|---|
| | | | | |

Checks that were not run, and why:

## 10. Review at speed

Watch the delivered file at intended size and speed, then frame by frame, then the settled still. Keep the notes in separate lists so taste cannot pass for a fault.

- Structural (message, hierarchy, grouping, boundary, grid, transition logic, timing, reduced-motion path):
- Finish (spacing, corners, edges, easing detail, colour, texture):
- Contract (size, safe area, duration, frame rate, format):
- Taste:
- Next change, one variable:

## 11. Handoff

- Files delivered and the commands that rebuild them:
- Settled still, reduced-motion file and fallback:
- Hosts, devices and conditions not tested:

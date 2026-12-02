# Symbol Meaning and Selection

> **Load when:** you are choosing what a symbol should depict, judging whether it will be understood, choosing between an icon, an illustration, a photograph, a diagram or plain text, reusing an existing symbol, deciding whether list markers earn their place, or checking that a borrowed symbol travels to the intended audience.

A symbol is a drawing that has to stand for something. A reveal or morph succeeds only if the intended meaning arrives at the end, not just visible pixels.

## 1. Choose by semantic distance

The distance between what a symbol depicts and what it means decides how quickly it is understood. A check mark for "passed" is near; a lighthouse for "monitoring" is far. Five characteristics predict how people do: semantic distance, concreteness (resemblance to a real thing), familiarity (frequency of exposure), visual complexity, and meaningfulness. Semantic distance matters most at first encounter; familiarity takes over with experience. Prior exposure, concreteness, simple detail and context shorten the distance; novelty, abstraction and clutter lengthen it.

When the meaning is ambiguous, compare three treatments at the real size: symbol only, text only, and symbol with a label. A label and a readable interval can be essential even when the drawing is easy to see. A brand-specific symbol, a symbol for an abstract concept, and one that needs several inferential leaps all need their label.

Two cautions. The claim that a few icons are universal is overbroad: no house, printer or magnifier is guaranteed to read in every context for every viewer. And being unable to think of an icon in a few seconds is a warning about ambiguity, not a substitute for testing.

Render the candidates at the sizes they ship with `scripts/mark_size_ladder.py ladder CANDIDATE.svg --sizes 16,24,32,48 --outdir out`, and put two candidates side by side with `scripts/mark_size_ladder.py compare A.svg B.svg`.

## 2. Test interpretation twice

1. **Open-ended.** Show the symbol alone, out of context, and ask what it means in the viewer's words before revealing the answer. Record the answers, not a score.
2. **In the task.** Put it where it will be used and watch what people choose.

Keep three things apart: seeing the depicted object, understanding the intended meaning, and choosing the correct action. When they diverge, revise the metaphor or add a label. Recognition is not comprehension: a gear is seen as "settings" without telling whether it opens app, account or device settings. A formal procedure with an acceptance threshold needs its actual protocol and a basis you can defend for this context; a figure from one standard is not a universal release criterion. For symbols used with older viewers, low digital literacy, or across cultures, prefer concrete drawings with a visible label and test with that audience.

## 3. Check what the symbol means to this audience

When a form or symbol is borrowed, separate its perceptual structure from the meaning it learned in its home culture, and test the meaning with the intended audience in the intended context. Most failures of icon comprehension come from unfamiliarity with the thing depicted, not from culture, but specific metaphors do not always transfer (what is natural for one audience to draw for "home" or "help" may not be for another). Do not apply nationality presets; use the actual audience. Colour and symbol meaning must be checked inside the product as well: a brand colour may collide with an error state even where each is familiar alone.

## 4. Search and reuse by form and by use

Look for existing symbols by both what they depict and what they are used for. Before adopting a match, inspect where and how it is already used: a filename or keyword can mislead, and an available "share" or "shield" will silently dictate meaning. Distinguish a multipurpose form (a circle, an arrow, a globe, a star), which means little on its own, from a specialised semantic symbol (a shield with a check), which carries a convention. Naming by appearance aids flexible reuse; naming by meaning aids the designer's intent; keep both where you catalogue. For a large set, make a labelled contact sheet (`mark_size_ladder.py sheet`) so the original of every cell can be found.

## 5. Icon, illustration, photograph, diagram or text

Choose by the recognition, explanation, specificity and emotional role needed at the available size and time:

| Need | Form |
|---|---|
| Compact action, navigation or status, repeated, 16 to 48 px | icon, with a label unless convention is strong |
| A concept to explain, an empty or error state, a story | illustration or diagram at a larger size |
| A specific real thing (a product, a place, a person) | photograph |
| An abstract concept, maximum clarity, low literacy | text |

The form changes the motion, detail, production and timing required: a tiny icon cannot carry the explanation of a scene, and a large illustration can delay a repeated action.

## 6. List markers

A marker earns its place if it differentiates items (varying in shape and colour, it speeds scanning) or signals a repeated useful action. A marker that is the same on every row adds noise competing with the content. Test the list with the markers removed. Keep a repeated marker where it marks a shared operation (a drag handle, a status type), and vary or remove it where it carries nothing.

## Failure signatures

| Signature | Likely cause | First move |
|---|---|---|
| Only the designer reads it | long semantic distance | add a label or change the metaphor |
| A familiar drawing triggers the wrong action | meaning learned elsewhere | test in the real task |
| An icon for an abstract concept | no concrete referent | use text |
| An available icon dictates the meaning | reused by keyword | inspect its existing uses |
| Identical icons down a list | markers added for interest | remove them or make them differentiate |

## Completion checks

- [ ] Symbol, text and symbol-plus-label were compared at the shipped size.
- [ ] Interpretation was tested open-ended and in the task, and the results kept apart.
- [ ] Meaning was checked with the intended audience and context.
- [ ] Any reused symbol had its existing uses inspected.
- [ ] The form (icon, illustration, photograph, diagram or text) matches the recognition needed.

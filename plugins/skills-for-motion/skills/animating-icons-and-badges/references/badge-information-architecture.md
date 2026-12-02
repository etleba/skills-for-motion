# Badge Information Architecture

> **Load when:** deciding what a badge, status mark, micro-badge or micro-widget says, in what order, with which marks, how big it must be, how it sits in a row, and what the motion is for

## Name the form by what it can carry

Size decides capacity. Choose the form from the question it answers, then size it; do not shrink a card into a badge.

| Form | Typical height | Content it can carry | Moving targets | Motion it can hold |
|---|---:|---|---:|---|
| Badge | 18-32 px | one label and one value or state | 1 | one finite change, then rest |
| Micro-badge | 28-48 px | state plus freshness or source, or a tiny trend | 1-2 | reveal, compare, settle |
| Micro-widget | 48-120 px | a two-to-four-stage process, a compact chart | 2-3 | a staged finite sequence |
| Card | 120-260 px | a self-contained multi-field summary | 3-4 | an entrance or a chart transition |
| Hero strip | wide, 160-300 px | identity or a short story | 3-4 focal objects | an authored sequence |

These bands are working defaults; the moving-target counts follow tracking-capacity findings (people follow three or four moving objects and keep one or two identities reliably, fewer when crowded). Treat them as defaults to test, not laws. A 495 x 195 statistics image is a card even if it is called a badge, and it belongs below the badge row.

Conventional badge geometry is worth matching when the badge sits among others: Shields renders flat badges 20 px high (for-the-badge 28 px) with an 11 px sans and a 14 px logo slot, and its width follows the text. Measure a current Shields render before matching it; these defaults can change.

## Ask one question per artefact

Write the question the viewer brings: "is main passing?", "which version do I install?", "is this maintained?". One badge answers one question. "What happened across five services this month" is a micro-widget or a card, not a badge.

Use the grammar viewers already read: a neutral label, then one value or state. Put the value in the stronger colour and the label in the quieter one. If a third element is needed (a timestamp, a source, a count), the form has grown into a micro-badge; give it the height.

## Order the reading

At badge size one extra mark changes the reading order, so rank every element by what must be understood first:

1. the state or value (passing, 2.3.1, 87%);
2. what it is about (the label);
3. how fresh it is and where it came from (a short "as of" or source, or the linked page);
4. everything else, behind the outer link.

Build the badge up from masses. Check it as two flat values (label block, value block), then grouped values, then with real type, then with colour and finish. If the reading fails at the two-value stage, colour and polish will not save it.

Give each element a scale role. The value can be the largest or the heaviest thing; a qualifier never matches it. Do not animate a change of scale unless importance really changed.

## Choose text, symbol, chart or picture

Pick the representation by the recognition the viewer needs at this size and exposure:

- **text** when the meaning must be exact (a version, a licence name, a number);
- **a symbol plus a short label** when the symbol is familiar but could be misread (a shield, a check mark);
- **a symbol alone** only for conventions so established that a first-time viewer still reads them correctly, and test that claim (see the symbols reference);
- **a tiny chart** only when the shape of the data answers the question (a trend, a distribution, a share), and only after the data reference's checks;
- **an illustration or photo** almost never in a badge: it cannot carry meaning at 20 px.

A mark that asserts a fact (passed, 0 critical issues) must look different from a mark that only expresses brand (a mascot, a sparkle). The viewer has to tell which marks claim something true.

## Bind every displayed value to its source

- Every value, status, icon and colour traces to one specific field, computed status or declared metadata. Never show a number, colour or icon whose source is undefined, guessed or copied from another badge's style.
- Show missing, unknown or not-yet-computed data as its own state: a dash, "unknown", a grey hollow mark. Never substitute zero, a default colour or a success icon. That fabricates a result that never ran.
- When a value can go stale (build status, coverage, last release, activity), carry its effective date, window or version on the badge or one click away. A viewer must be able to tell a fresh 98% from a six-month-old 98%.
- Keep the meanings of time apart: measured-at (when the check ran), generated-at (when the image was built), fetched-at (when a cache got it) and now. An image cannot know "now"; label the badge with measured-at.
- Before release, reconcile each displayed value with the real upstream input: the actual CI result, registry entry or repository field, not the placeholder used while designing.

## Give motion one job

A compact artefact can use motion to announce that a state changed, reveal a value, show that a check was just performed, or carry brand character. It rarely benefits from more than one of these at once.

- Design the settled state first. It must carry the full truth with no motion at all, because many hosts never animate, screenshots catch arbitrary frames and reduced-motion viewers see only the rest state.
- Give the strongest change to the semantic event. Decorative motion stays subordinate and finite.
- Do not use pulsing, glowing or sweeping to make a thin, rarely refreshed or single-sample measurement look more authoritative or more continuously monitored than it is. A verification sweep replayed on every page load must not imply a new check just ran; the timestamp is what tells the truth.
- At tiny size prefer a state swap or a small local change over travel across the badge.

## Choose signals worth showing

Prefer assessment signals, computed by a service that checks something (build, coverage, dependency freshness, a signed release), over cheap self-declarations. A study of repository badges in the npm ecosystem (Trockman et al., ICSE 2018) found that computed quality badges relate better to real practices than static claims; the evidence is correlational, so badges go with project success rather than cause it. Badges are optional: a mature project with none is a legitimate design. Counts such as "three to seven badges" are practitioner heuristics, not findings.

Choose from the audience's question. Separate brand or social badges from quality signals so the brand mark does not crowd the evidence.

## Arrange rows and lists

A row of badges is a small layout with its own hierarchy:

- **Group by meaning** with spacing, shared height and shared style. Things that belong together share alignment and rhythm; unrelated badges get a larger gap. When one badge in a group animates, its motion should not falsely group it with a neighbour that merely moves at the same time.
- **Let one thing move at most.** Several animated badges in one row compete for peripheral attention and none reads. Make one the lead or make all static.
- **Recompose for the width, do not just crop.** When the row wraps on a narrow screen, keep each group together and keep the most important group first. Check target separation after wrapping, because touch targets that were apart can end up stacked.
- **Order by the task.** Put the badge that answers the most common question first. If the page is for installing, the install badge leads; if it is for contributors, build and coverage lead.
- **List markers must earn their place.** In a list of compact items, a bullet, icon or coloured dot should either tell items apart or signal a repeated useful action. If every item gets the same decorative marker, it only adds noise: remove it, or make it carry the distinction (status, type, change since last visit). Test the list with markers removed; if nothing is lost, keep them out.
- **Choose rows, cards or a grid by the comparison.** Aligned rows suit comparing the same field across items (versions, statuses); bounded cards suit items with different content; a grid of images suits recognition. Keep each field in the same position when items update, reorder or expand.

## Find and fix attention problems

- **Run a first-read test.** State the intended order (state, then label, then freshness), show the badge in its real context to someone unfamiliar with it for about a second, and ask what they saw first. Saliency is not comprehension: ask what it means, too.
- **Quiet the competitor before boosting the focus.** If a decorative mark, a bright brand colour or busy edge detail pulls attention from the value, reduce it first. Only then make the value stronger.
- **Look for clusters of fine detail.** At 20 px, tiny strokes, outlines and gradients read as noise. Squint, or blur the row slightly: the region with the most fine edges should be the one that matters.
- **Match hierarchy to the page's mode.** In a navigation row choices should look equal; in a status row the failing badge should dominate; in an action area the primary action stands out.

## Failure modes to catch

- A card's content squeezed into badge height.
- Every element moving independently, or several badges in a row animating.
- A badge readable only while its animation plays.
- A displayed value with no traceable source, or a missing value shown as zero or success.
- Motion or styling that makes a stale or single-sample value look freshly and continuously measured.
- Brand decoration styled like a factual status.
- Decorative list markers that distinguish nothing.

## Completion checks

- [ ] The form matches the question and its capacity band.
- [ ] Reading order is state, subject, freshness, then detail behind the link.
- [ ] Every value traces to a real source, unknown is visible as unknown, and freshness is stated where values change.
- [ ] The settled state carries the full meaning; motion has one job and is redundant.
- [ ] Rows group by meaning, have at most one moving element, and survive wrapping.
- [ ] A first-read test with an unfamiliar viewer confirms the intended order.

# PSA grade check from photos (your own cards)

Used by `scripts/grader/grade_card.py` and the card-grader skill. PSA's wording is paraphrased from its published
standards (psacard.com/resources/cardgradingstandards, read 1 Dec 2026). A photo check estimates; only PSA grades.

## What each top grade allows

| Grade | Front centering | Back centering | Corners | Surface and print | Staining |
|---|---|---|---|---|---|
| PSA 10 Gem Mint | about 55/45 (PSA's page gives 55/45 to 60/40) | about 75/25 | four perfectly sharp corners | sharp focus, full original gloss; one slight print imperfection is tolerated if it does not hurt the look | none of any kind |
| PSA 9 Mint | about 60/40 to 65/35 or better | 90/10 or better | not spelled out by PSA; treat as sharp to the eye | one minor flaw only: a very slight print imperfection, or slightly off-white borders | one very slight wax stain on the back |
| PSA 8 NM-MT | about 65/35 to 70/30 or better | 90/10 or better | slightest fraying at one or two corners | a minor print imperfection; slightly off-white borders | a very slight wax stain on the back |
| PSA 7 NM | about 70/30 to 75/25 or better | 90/10 or better | slight fraying on some corners | slight surface wear visible on close inspection; most gloss retained; picture slightly out of register | slight wax stain on the back only |

Centering is the worse of left/right and top/bottom. The first number of each range meets the grade outright; the second
can still pass when the rest of the card is strong. `grade_card.py` reports both ("strict" and "withLeeway").

## How to judge each part from the sheets

- **Centering (measured).** Trust the number when the overview shows the green lines on the card's edge and the magenta
  lines on the inner frame. Accuracy is about plus or minus 1 point, so within 1.5 points of a limit is "on the line".
  Borderless and full-art fronts cannot be measured: use the back, and say the front was judged by eye.
- **Corners (by eye, corners sheet).** A 10 needs all eight corners (front and back) crisp to the tip with no white dot,
  no fraying, no rounding. One corner with the faintest touch of white: 9 at best. Slight fraying on one or two: 8.
  White showing on three or more, or any rounding: 7 or lower.
- **Edges (by eye, edges sheet; whitening % on the back is an aid).** The back's blue border should stay solid to the
  edge. The whitening % only counts white that reaches 0.3 mm or more into the border, so 0% is not proof of a clean
  edge: nicks right on the edge show only on the edges sheet (the Kabutops test back read 0% with clear nicks along
  its top edge). Any visible nick or speck line: 9 at best. Several along one side: 8. Whitening on most sides: 7 or
  lower. A reading above 25% is a reflection, not wear: ask for a retake.
- **Surface (by eye, overview plus an angled-light photo).** Scratches, print lines, dents, scuffs, silvering on holo
  edges, dirt. Flat photos hide most of these: without an angled-light photo say the surface was not checked, and cap
  the estimate at "9 to 10 not separable" rather than calling a 10.
- **Photo quality.** Card 2500px tall or more to separate a 9 from a 10; under 1400px only centering is reliable.
  Out of sleeves and toploaders. Plain surface that contrasts with the card edge (dark for fronts, light for backs).

## The estimate

1. Start from the centering cap (lowest of front and back).
2. Lower it for the worst corner, the worst edge and anything seen on the surface, using the table above.
3. Give a range, not a point ("PSA 8 to 9"), say which single thing limits it, and say what was not checked.
4. Never promise a 10. "10-ready" means: centering within the 10 limits front and back, nothing found on any corner,
   edge or surface in photos sharp enough to show it. PSA still gives many such cards a 9.

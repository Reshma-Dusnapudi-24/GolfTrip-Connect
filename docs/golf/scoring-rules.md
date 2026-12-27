# Golf scoring and game rules

Version 1, as calculated by `backend/app/modules/games/engine.py` and stored in `game_definition_versions`. **No qualified golf-rules reviewer has approved these definitions or the test fixtures.**

## Common rules
Net score is gross minus strokes received. Playing handicap is course handicap times the allowance, halves rounded up. Strokes go to the hardest holes first; a plus handicap gives strokes back from the easiest.

Course handicap follows the WHS form: index x slope / 113 + (rating - par), with half the index over nine holes. Results never involve money.

## Stroke play
- Lowest total net score against par wins.
- A picked-up or withdrawn hole means no stroke-play result for that golfer.
- Ties are shared, or split on the last 9, 6, 3 and 1 holes when countback is chosen.

## Stableford
- Each hole scores 2 plus par minus net score, never below zero.
- A picked-up hole scores zero.
- Most points wins. Ties are shared, or split by countback.

## Match play
- Two sides. Each side plays its best ball on each hole.
- Strokes come off the lowest playing handicap in the match.
- The match ends when one side leads by more holes than remain. A level match is halved.

## Skins
- A hole is won outright by the lowest net score.
- With carry-over on, a tied hole adds its skin to the next hole.
- Skins still carried after the last hole are not awarded.

## Nassau
- Three matches: front nine, back nine and overall, scored as match play.
- A won match is one point and a halved match half a point.
- Presses are not supported.

## Team best ball or aggregate
- Best ball counts the lowest chosen number of net scores on each hole; aggregate counts every score.
- Lowest total against par wins.
- A team without enough scores on a hole has no result.

## Offline scoring
The phone stores each score before showing it as saved, then sends it with a unique ID. Events are append-only, so sending twice or out of order gives the same result. Two different entries for one hole become a conflict that a person settles with a reason. Scorers can score their own group; organizers settle conflicts.

## Evidence
Hand-calculated fixtures are in `tests/unit/test_games.py`, covering ties, incomplete holes, picked-up balls and handicap strokes.

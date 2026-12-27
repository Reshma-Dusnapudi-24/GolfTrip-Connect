"""The six game definitions, version 1, as engine.py calculates them. Stored by migration and never edited:
a rule change gets a new version and a new engine version."""

COMMON = "Net score is gross minus strokes received. Playing handicap is course handicap times the allowance, halves rounded up. Strokes go to the hardest holes first; a plus handicap gives strokes back from the easiest."

DEFINITIONS = {
    "stroke": ("Stroke play", [
        "Lowest total net score against par wins.",
        "A picked-up or withdrawn hole means no stroke-play result for that golfer.",
        "Ties are shared, or split on the last 9, 6, 3 and 1 holes when countback is chosen."]),
    "stableford": ("Stableford", [
        "Each hole scores 2 plus par minus net score, never below zero.",
        "A picked-up hole scores zero.",
        "Most points wins. Ties are shared, or split by countback."]),
    "match": ("Match play", [
        "Two sides. Each side plays its best ball on each hole.",
        "Strokes come off the lowest playing handicap in the match.",
        "The match ends when one side leads by more holes than remain. A level match is halved."]),
    "skins": ("Skins", [
        "A hole is won outright by the lowest net score.",
        "With carry-over on, a tied hole adds its skin to the next hole.",
        "Skins still carried after the last hole are not awarded."]),
    "nassau": ("Nassau", [
        "Three matches: front nine, back nine and overall, scored as match play.",
        "A won match is one point and a halved match half a point.",
        "Presses are not supported."]),
    "team": ("Team best ball or aggregate", [
        "Best ball counts the lowest chosen number of net scores on each hole; aggregate counts every score.",
        "Lowest total against par wins.",
        "A team without enough scores on a hole has no result."]),
}

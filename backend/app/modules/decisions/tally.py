"""Deterministic vote tallies. Pure functions: no database, clock or randomness.

Each ballot contains only the options that voter actually saw (see
service.countable_ballots), so a late option is never treated as rejected by
someone who voted before it existed.
"""

from collections import defaultdict

METHODS = {
    "approval": "Approve every option you would happily accept. The most approvals leads.",
    "single": "Choose one option. The most votes leads.",
    "ranked": "Rank options in order. The lowest option is eliminated and its votes move to each "
              "voter's next choice until one option holds a majority. A tie for elimination goes to overall ranking "
              "points, then the most recently added option is dropped.",
    "score": "Rate every option. The highest average rating leads; equal averages are split by the total of all ratings.",
    "availability": "Say whether each option works for you. The most 'yes' answers leads, then the "
                    "fewest 'no' answers.",
}


def tally(method: str, options: list[str], ballots: list[dict]) -> dict:
    """options are in the order they were added; that order breaks no result ties."""
    if method == "ranked":
        return _ranked(options, ballots)
    rows = {o: _row(method, o, ballots) for o in options}
    keyed = {o: r["key"] for o, r in rows.items() if r["voters"]}
    best = max(keyed.values(), default=None)
    leaders = [o for o in options if o in keyed and keyed[o] == best] if best and best[0] > 0 else []
    order = sorted(options, key=lambda o: (rows[o]["key"], -options.index(o)), reverse=True)
    return {
        "method": method, **_outcome(leaders, bool(keyed)),
        "rows": [{k: v for k, v in {"option_id": o, **rows[o]}.items() if k != "key"} for o in order],
        "rounds": [],
    }


def _outcome(leaders: list[str], answered: bool = False) -> dict:
    """"no_support" is not "no votes": people answered, but nothing got a single yes."""
    outcome = "tie" if len(leaders) > 1 else "winner" if leaders else "no_support" if answered else "no_votes"
    return {"outcome": outcome, "leaders": leaders}


def _row(method: str, option: str, ballots: list[dict]) -> dict:
    answers = [b[option] for b in ballots if option in b]
    if method in ("approval", "single"):
        count = sum(1 for a in answers if a)
        return {"value": count, "voters": len(answers), "key": (count,)}
    if method == "score":
        total = sum(answers)
        average = round(total / len(answers), 4) if answers else 0
        return {"value": average, "total": total, "voters": len(answers), "key": (average, total)}
    yes, maybe, no = (answers.count(a) for a in ("yes", "maybe", "no"))
    return {"value": yes, "maybe": maybe, "no": no, "voters": len(answers), "key": (yes, -no)}


def _ranked(options: list[str], ballots: list[dict]) -> dict:
    """Instant runoff. Ballots map option -> rank (1 is best); unranked options are absent."""
    rankings = [[o for o, rank in sorted(b.items(), key=lambda kv: kv[1]) if rank] for b in ballots]
    borda = defaultdict(int)
    for ranking in rankings:
        for position, option in enumerate(ranking):
            borda[option] += len(options) - position
    remaining, rounds, leaders, first = list(options), [], [], {}
    while remaining:
        counts = {o: 0 for o in remaining}
        for ranking in rankings:
            top = next((o for o in ranking if o in counts), None)
            if top:
                counts[top] += 1
        first = first or dict(counts)
        active = sum(counts.values())
        entry = {"counts": counts, "exhausted": len(rankings) - active, "eliminated": None, "tie_break": None}
        rounds.append(entry)
        if not active:
            break
        top = max(counts.values())
        if top * 2 > active:
            leaders = [o for o in remaining if counts[o] == top]
            break
        level = len(set(counts.values())) == 1
        if level and (len(remaining) == 2 or len({borda[o] for o in remaining}) == 1):
            leaders = list(remaining)  # a genuine tie: people decide it, not the software
            break
        low = [o for o in remaining if counts[o] == min(counts.values())]
        if len(low) > 1:
            weakest = min(borda[o] for o in low)
            entry["tie_break"] = "lowest overall ranking score"
            low = [o for o in low if borda[o] == weakest]
            if len(low) > 1:
                entry["tie_break"] = "lowest overall ranking score, then most recently added"
        entry["eliminated"] = low[-1]
        remaining.remove(low[-1])
    order = sorted(options, key=lambda o: (o in leaders, _survived(rounds, o), borda[o]), reverse=True)
    return {
        "method": "ranked", **_outcome(leaders), "rounds": rounds,
        "rows": [{"option_id": o, "value": first.get(o, 0), "score": borda[o],
                  "voters": sum(1 for r in rankings if o in r)} for o in order],
    }


def _survived(rounds: list[dict], option: str) -> int:
    return next((i for i, r in enumerate(rounds) if r["eliminated"] == option), len(rounds))

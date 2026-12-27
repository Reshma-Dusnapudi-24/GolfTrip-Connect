"""Game results, version 1. Pure and deterministic: same scores and rules, same answer.

Results are points and positions only. Nothing here knows about money (BR-11, FIN-015).

holes   [{"number": 1, "par": 4, "stroke_index": 7}, ...]
rules   {hole number: {"players": {id: {"course_handicap": 9, "team": "A"}}, "games": {key: config}}}
scores  {(player id, hole number): strokes, or PICKED_UP}; absent means not known yet
"""

from collections.abc import Callable
from decimal import ROUND_HALF_UP, Decimal

ENGINE_VERSION = 1
PICKED_UP = "X"
GAME_TYPES = ("stroke", "stableford", "match", "skins", "nassau", "team")


def _round(value: Decimal) -> int:
    """Half away from zero for positives, and towards plus infinity for negatives (WHS: .5 rounds up)."""
    floor = int(value // 1) if value >= 0 or value == int(value) else int(value) - 1
    return floor + (1 if value - floor >= Decimal("0.5") else 0)


def course_handicap(index: Decimal, slope: int, rating: Decimal, par: int, holes: int) -> int:
    """WHS course handicap: index x slope / 113 + (rating - par). Nine holes use half the index."""
    if holes == 9:
        index = (index / 2).quantize(Decimal("0.1"), ROUND_HALF_UP)
    return _round(index * slope / 113 + (rating - par))


def playing_handicap(course: int, allowance: int) -> int:
    return _round(Decimal(course * allowance) / 100)


def strokes_received(playing: int, stroke_index: int, holes: int) -> int:
    """Hardest holes first. A plus handicap gives strokes back, easiest holes first."""
    if playing >= 0:
        return playing // holes + (stroke_index <= playing % holes)
    give = -playing
    return -(give // holes) - (stroke_index > holes - give % holes)


class _Game:
    def __init__(self, holes: list[dict], rules: dict, scores: dict, key: str):
        self.all, self.rules, self.scores, self.key = holes, rules, scores, key
        self.holes = [h for h in holes if key in rules[h["number"]]["games"]]
        self.config = rules[self.holes[-1]["number"]]["games"][key]
        self.type, self.info = self.config["type"], {h["number"]: h for h in holes}

    def cfg(self, hole: int) -> dict:
        return self.rules[hole]["games"][self.key]

    def players(self, hole: int) -> list[str]:
        return [p for p in self.cfg(hole)["players"] if p in self.rules[hole]["players"]]

    def everyone(self) -> list[str]:
        return list(dict.fromkeys(p for h in self.holes for p in self.cfg(h["number"])["players"]))

    def team(self, pid: str, hole: int) -> str:
        return self.rules[hole]["players"][pid]["team"]

    def net(self, pid: str, hole: int, off_low: bool = False) -> int | str | None:
        gross = self.scores.get((pid, hole))
        if gross is None or gross == PICKED_UP:
            return gross
        allowance, people = self.cfg(hole)["allowance"], self.rules[hole]["players"]

        def playing(p):
            return playing_handicap(people[p]["course_handicap"], allowance)
        low = min(playing(p) for p in self.players(hole)) if off_low else 0
        return gross - strokes_received(playing(pid) - low, self.info[hole]["stroke_index"], len(self.all))


def _rank(rows: list[dict], key: Callable[[dict], tuple]) -> list[dict]:
    rows = sorted(rows, key=lambda r: (r["no_result"], key(r), r["id"]))
    for i, row in enumerate(rows):
        same = [r for r in rows if not r["no_result"] and key(r) == key(row)]
        first = next(j for j, r in enumerate(rows) if key(r) == key(row) and r["no_result"] == row["no_result"])
        row["position"] = None if row["no_result"] or not row["thru"] else first + 1
        row["tied"] = row["position"] is not None and len(same) > 1
    return rows


def _status(done: int, total: int) -> str:
    return "complete" if done == total else "in_progress" if done else "not_started"


def _countback(per_hole: dict[int, int], numbers: list[int], sign: int) -> tuple:
    return tuple(sign * sum(per_hole[n] for n in numbers[-last:]) for last in (9, 6, 3, 1))


def _individual(g: _Game) -> dict:
    """Stroke play and Stableford share everything except how a hole is valued."""
    stableford = g.type == "stableford"
    rows, done, needed = [], 0, 0
    for pid in g.everyone():
        per_hole, to_par, no_result = {}, 0, False
        for h in g.holes:
            n = h["number"]
            if pid not in g.players(n):
                no_result = no_result or not stableford  # withdrew: no stroke-play result
                continue
            needed += 1
            net = g.net(pid, n)
            if net is None:
                continue
            done += 1
            if stableford:
                per_hole[n] = 0 if net == PICKED_UP else max(0, 2 + h["par"] - net)
            elif net == PICKED_UP:
                no_result = True
            else:
                per_hole[n] = net
                to_par += net - h["par"]
        rows.append({"id": pid, "members": [pid], "value": sum(per_hole.values()), "to_par": None if stableford else to_par,
                     "thru": len(per_hole), "no_result": no_result, "holes": per_hole})
    numbers, complete = [h["number"] for h in g.holes], needed and done == needed

    def key(row):
        main = -row["value"] if stableford else row["to_par"]
        full = set(numbers) <= set(row["holes"])
        if g.config.get("tie") == "countback" and complete:
            # A card that was not finished never beats one that was.
            return (main, 0, *_countback(row["holes"], numbers, -1 if stableford else 1)) if full else (main, 1)
        return (main,)
    return {"status": _status(done, needed), "rows": _rank(rows, key)}


def _sides(g: _Game, hole: int) -> dict[str, list[str]]:
    sides: dict[str, list[str]] = {}
    for pid in g.players(hole):
        sides.setdefault(g.team(pid, hole), []).append(pid)
    return sides


def _best(values: list) -> int | str | None:
    """A side's ball: unknown while anyone is missing, picked up only when everyone is."""
    if not values or None in values:
        return None
    numbers = [v for v in values if v != PICKED_UP]
    return min(numbers) if numbers else PICKED_UP


def _match(g: _Game, holes: list[dict]) -> dict:
    names = sorted({t for h in holes for t in _sides(g, h["number"])})
    outcome: dict[int, str | None] = {}
    for h in holes:
        n, sides = h["number"], _sides(g, h["number"])
        balls = [_best([g.net(p, n, off_low=True) for p in sides.get(t, [])]) for t in names]
        if None in balls or len(balls) != 2:
            continue
        a, b = (float("inf") if v == PICKED_UP else v for v in balls)
        outcome[n] = names[0] if a < b else names[1] if b < a else ""
    lead, log, closed = 0, [], None
    for i, h in enumerate(holes):
        n = h["number"]
        if n not in outcome:
            continue
        lead += 1 if outcome[n] == names[0] else -1 if outcome[n] else 0
        log.append({"hole": n, "winner": outcome[n] or None, "lead": abs(lead)})
        left = len(holes) - i - 1 + sum(1 for e in holes[:i] if e["number"] not in outcome)
        if abs(lead) > left:
            closed = left
            break
    finished = closed is not None or len(outcome) == len(holes)
    leader = names[0] if lead > 0 else names[1] if lead < 0 else None
    if not log:
        text = "Not started"
    elif leader is None:
        text = "Halved" if finished else "All square"
    elif finished:
        text = f"{abs(lead)} & {closed}" if closed else f"{abs(lead)} up"
    else:
        text = f"{abs(lead)} up"
    return {"sides": names, "leader": leader, "lead": abs(lead), "finished": finished, "text": text, "log": log}


def _members(g: _Game, team: str) -> list[str]:
    return [p for p in g.everyone() if any(
        p in g.players(h["number"]) and g.team(p, h["number"]) == team for h in g.holes)]


def _match_rows(g: _Game, results: list[dict]) -> list[dict]:
    """One point per finished match won, half for a halved one."""
    rows = []
    for team in results[0]["sides"]:
        points = sum((1.0 if r["leader"] == team else 0.5 if r["leader"] is None else 0.0)
                     for r in results if r["finished"])
        rows.append({"id": team, "members": _members(g, team), "value": points, "to_par": None,
                     "thru": len(results[-1]["log"]), "no_result": False, "holes": {}})
    return _rank(rows, lambda r: (-r["value"],))


def _matchplay(g: _Game) -> dict:
    if g.type == "match":
        parts = [("Match", g.holes)]
    else:
        parts = [("Front nine", [h for h in g.holes if h["number"] <= 9]),
                 ("Back nine", [h for h in g.holes if h["number"] > 9]), ("Overall", g.holes)]
    results = [{"name": name} | _match(g, holes) for name, holes in parts]
    status = ("complete" if all(r["finished"] for r in results)
              else "in_progress" if any(r["log"] for r in results) else "not_started")
    return {"status": status, "rows": _match_rows(g, results), "matches": results}


def _skins(g: _Game) -> dict:
    won: dict[str, dict[int, int]] = {p: {} for p in g.everyone()}
    carry, decided, log = 0, 0, []
    for h in g.holes:
        n, people = h["number"], g.players(h["number"])
        nets = {p: g.net(p, n) for p in people}
        # With carry-over a later skin's worth depends on this hole, so stop at the first gap.
        if None in nets.values():
            if g.cfg(n)["carry"]:
                break
            continue
        decided += 1
        numbers = [v for v in nets.values() if v != PICKED_UP]
        best = [p for p, v in nets.items() if numbers and v == min(numbers)]
        worth = 1 + (carry if g.cfg(n)["carry"] else 0)
        if len(best) == 1:
            won[best[0]][n], carry = worth, 0
        else:
            carry = worth if g.cfg(n)["carry"] else 0
        log.append({"hole": n, "winner": best[0] if len(best) == 1 else None, "worth": worth})
    rows = [{"id": p, "members": [p], "value": sum(w.values()), "to_par": None, "thru": decided,
             "no_result": False, "holes": w} for p, w in won.items()]
    return {"status": _status(decided, len(g.holes)), "rows": _rank(rows, lambda r: (-r["value"],)),
            "log": log, "carried": carry}


def _team(g: _Game) -> dict:
    """Best ball counts the lowest `count` net scores on each hole; aggregate counts all of them."""
    teams = sorted({t for h in g.holes for t in _sides(g, h["number"])})
    rows, done = [], 0
    for team in teams:
        per_hole, to_par, no_result = {}, 0, False
        for h in g.holes:
            n = h["number"]
            nets = [g.net(p, n) for p in _sides(g, n).get(team, [])]
            count = len(nets) if g.config["mode"] == "aggregate" else g.cfg(n)["count"]
            if None in nets:
                continue
            done += 1
            numbers = sorted(v for v in nets if v != PICKED_UP)[:count]
            if not numbers or len(numbers) < count:
                no_result = True
                continue
            per_hole[n] = sum(numbers)
            to_par += per_hole[n] - count * h["par"]
        rows.append({"id": team, "members": _members(g, team), "value": sum(per_hole.values()), "to_par": to_par,
                     "thru": len(per_hole), "no_result": no_result, "holes": per_hole})
    return {"status": _status(done, len(teams) * len(g.holes)), "rows": _rank(rows, lambda r: (r["to_par"],))}


CALCULATE = {"stroke": _individual, "stableford": _individual, "match": _matchplay, "nassau": _matchplay,
             "skins": _skins, "team": _team}


def evaluate(holes: list[dict], rules: dict[int, dict], scores: dict) -> list[dict]:
    # Stored JSON does not keep key order, so games carry their own position.
    position = {k: (g.get("position", 0), k) for h in holes for k, g in rules[h["number"]]["games"].items()}
    keys = sorted(position, key=position.get)
    out = []
    for key in keys:
        game = _Game(holes, rules, scores, key)
        result = CALCULATE[game.type](game)
        winners = [r["id"] for r in result["rows"] if r["position"] == 1] if result["status"] == "complete" else []
        if game.type == "skins" and not any(r["value"] for r in result["rows"]):
            winners = []
        out.append({"key": key, "type": game.type, "title": game.config["title"], "engine_version": ENGINE_VERSION,
                    "winners": winners} | result)
    return out

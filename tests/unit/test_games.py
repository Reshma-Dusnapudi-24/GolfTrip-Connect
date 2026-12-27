"""Golden fixtures. Every expected number below was worked out by hand from the scorecard."""

import itertools
from decimal import Decimal as D
from types import SimpleNamespace

import pytest

from app.modules.games.engine import PICKED_UP, course_handicap, evaluate, playing_handicap, strokes_received
from app.modules.scoring.projection import known_scores, project

PARS = [4, 4, 3, 5, 4, 4, 3, 4, 5, 4, 4, 3, 5, 4, 4, 3, 4, 5]  # 36 + 36 = 72
SI = [1, 3, 5, 7, 9, 11, 13, 15, 17, 2, 4, 6, 8, 10, 12, 14, 16, 18]
HOLES = [{"number": i + 1, "par": p, "stroke_index": s} for i, (p, s) in enumerate(zip(PARS, SI))]


def rules(people, holes=HOLES, **game):
    """people: {id: (course handicap, team)}"""
    config = {"title": "Game", "allowance": 100, "players": list(people)} | game
    return {h["number"]: {"players": {p: {"course_handicap": c, "team": t} for p, (c, t) in people.items()},
                          "games": {"g": config}} for h in holes}


def card(**strokes):
    return {(p, i + 1): s for p, row in strokes.items() for i, s in enumerate(row) if s is not None}


def play(people, scores, holes=HOLES, **game):
    return evaluate(holes, rules(people, holes, **game), scores)[0]


def table(result):
    return [(r["id"], r["value"], r["position"], r["tied"]) for r in result["rows"]]


# ---------------------------------------------------------------- handicaps

def test_course_handicap():
    assert course_handicap(D("10.4"), 125, D("71.2"), 72, 18) == 11   # 11.504 - 0.8 = 10.704
    assert course_handicap(D("0.0"), 113, D("72.0"), 72, 18) == 0
    assert course_handicap(D("-2.0"), 130, D("73.0"), 72, 18) == -1   # -2.301 + 1 = -1.301
    assert course_handicap(D("15.0"), 113, D("35.5"), 36, 9) == 7     # 7.5 - 0.5


@pytest.mark.parametrize("course, allowance, expected", [(10, 95, 10), (9, 50, 5), (12, 85, 10), (-1, 50, 0), (-3, 50, -1), (7, 0, 0)])
def test_playing_handicap_rounds_half_up(course, allowance, expected):
    assert playing_handicap(course, allowance) == expected


def test_strokes_go_to_the_hardest_holes_and_plus_players_give_back_on_the_easiest():
    def got(ph):
        return [strokes_received(ph, si, 18) for si in range(1, 19)]
    assert got(3) == [1, 1, 1] + [0] * 15
    assert got(20) == [2, 2] + [1] * 16
    assert got(-2) == [0] * 16 + [-1, -1]
    assert sum(got(-20)) == -20


# ---------------------------------------------------------------- stroke play and Stableford

def test_net_stroke_play():
    # a: 80 gross, 6 strokes = 74. b: 76 gross, 1 stroke = 75.
    a = [p + (1 if i < 8 else 0) for i, p in enumerate(PARS)]
    b = [p + (1 if i < 4 else 0) for i, p in enumerate(PARS)]
    r = play({"a": (6, ""), "b": (1, "")}, card(a=a, b=b), type="stroke")
    assert table(r) == [("a", 74, 1, False), ("b", 75, 2, False)] and r["winners"] == ["a"]
    gross = play({"a": (6, ""), "b": (1, "")}, card(a=a, b=b), type="stroke", allowance=0)
    assert table(gross) == [("b", 76, 1, False), ("a", 80, 2, False)]


def test_stroke_play_tie_is_shared_or_split_on_the_last_nine():
    a = [PARS[0] + 1, *PARS[1:]]      # bogey on 1: back nine 36
    b = [*PARS[:17], PARS[17] + 1]    # bogey on 18: back nine 37
    people = {"a": (0, ""), "b": (0, "")}
    shared = play(people, card(a=a, b=b), type="stroke")
    assert table(shared) == [("a", 73, 1, True), ("b", 73, 1, True)] and shared["winners"] == ["a", "b"]
    split = play(people, card(a=a, b=b), type="stroke", tie="countback")
    assert table(split) == [("a", 73, 1, False), ("b", 73, 2, False)]


def test_stroke_play_incomplete_and_picked_up():
    people = {"a": (0, ""), "b": (0, "")}
    part = play(people, card(a=PARS[:3], b=[5, 4]), type="stroke")
    assert part["status"] == "in_progress" and part["winners"] == []
    assert [(r["id"], r["to_par"], r["thru"]) for r in part["rows"]] == [("a", 0, 3), ("b", 1, 2)]
    picked = play(people, card(a=[PICKED_UP, *PARS[1:]], b=[9, *PARS[1:]]), type="stroke")
    assert picked["status"] == "complete" and picked["winners"] == ["b"]
    assert picked["rows"][1]["no_result"] and picked["rows"][1]["position"] is None


def test_stableford():
    # a, no strokes: birdie, par, bogey, double, eagle, picked up, then twelve pars
    #   3 + 2 + 1 + 0 + 4 + 0 + 24 = 34. b, 2 strokes (holes 1 and 10): all pars = 36 + 2 = 38
    a = [3, 4, 4, 7, 2, PICKED_UP, *PARS[6:]]
    r = play({"a": (0, ""), "b": (2, "")}, card(a=a, b=PARS), type="stableford")
    assert table(r) == [("b", 38, 1, False), ("a", 34, 2, False)] and r["status"] == "complete"


# ---------------------------------------------------------------- match play and Nassau

def test_match_closes_out_and_later_holes_do_not_matter():
    # a wins holes 1-5, everything else halved: 5 up with 4 left after hole 14
    a = [p - 1 if i < 5 else p for i, p in enumerate(PARS)]
    b = [*PARS[:14], 1, 1, 1, 1]
    r = play({"a": (0, "A"), "b": (0, "B")}, card(a=a, b=b), type="match")
    assert r["matches"][0]["text"] == "5 & 4" and r["winners"] == ["A"] and r["status"] == "complete"


def test_match_strokes_come_off_the_lowest_player():
    # b plays off 13 - 10 = 3 and gets strokes on holes 1, 10 and 2. All gross pars: b wins 3 holes.
    # 1 and 2 give 2 up; hole 10 gives 3 up; closed when lead 3 > holes left, after hole 16: "3 & 2"
    r = play({"a": (10, "A"), "b": (13, "B")}, card(a=PARS, b=PARS), type="match")
    assert r["matches"][0]["text"] == "3 & 2" and r["winners"] == ["B"]


def test_match_halved_last_hole_and_running_states():
    people = {"a": (0, "A"), "b": (0, "B")}
    assert play(people, card(a=PARS, b=PARS), type="match")["matches"][0]["text"] == "Halved"
    one = play(people, card(a=[*PARS[:17], 4], b=PARS), type="match")
    assert one["matches"][0]["text"] == "1 up" and one["matches"][0]["finished"]
    live = play(people, card(a=[3], b=[4]), type="match")
    assert live["matches"][0]["text"] == "1 up" and live["status"] == "in_progress" and live["winners"] == []


def test_match_missing_early_hole_keeps_the_match_open():
    # a wins holes 2-10 (9 up, 8 to play plus the missing 1st = 9 left): not closed until hole 11
    a = [None, *[p - 1 for p in PARS[1:10]]]
    b = [None, *PARS[1:10]]
    people = {"a": (0, "A"), "b": (0, "B")}
    assert not play(people, card(a=a, b=b), type="match")["matches"][0]["finished"]
    assert play(people, card(a=a + [4], b=b + [4]), type="match")["matches"][0]["text"] == "9 & 8"


def test_four_ball_match_uses_the_better_ball():
    # B's second player picks up on 1 but their partner's 3 wins the hole
    r = play({"a1": (0, "A"), "a2": (0, "A"), "b1": (0, "B"), "b2": (0, "B")},
             card(a1=[4], a2=[5], b1=[3], b2=[PICKED_UP]), type="match")
    assert r["matches"][0]["log"] == [{"hole": 1, "winner": "B", "lead": 1}]


def test_nassau():
    # Front: a wins 1, b wins 2 and 3 -> B 1 up. Back: a wins 10 -> A 1 up. Overall: 2-2 halved.
    a, b = list(PARS), list(PARS)
    a[0] -= 1
    b[1] -= 1
    b[2] -= 1
    a[9] -= 1
    r = play({"a": (0, "A"), "b": (0, "B")}, card(a=a, b=b), type="nassau")
    assert [m["text"] for m in r["matches"]] == ["1 up", "1 up", "Halved"]
    assert [m["leader"] for m in r["matches"]] == ["B", "A", None]
    assert table(r) == [("A", 1.5, 1, True), ("B", 1.5, 1, True)]


# ---------------------------------------------------------------- skins

def test_skins_carry_over():
    # 1: tied, carries. 2: b wins 2. 3: a wins 1. 4 onwards tied: 15 holes carried and unwon.
    a, b, c = list(PARS), list(PARS), list(PARS)
    b[1] -= 1
    a[2] -= 1
    r = play({x: (0, "") for x in "abc"}, card(a=a, b=b, c=c), type="skins", carry=True)
    assert table(r) == [("b", 2, 1, False), ("a", 1, 2, False), ("c", 0, 3, False)] and r["carried"] == 15
    flat = play({x: (0, "") for x in "abc"}, card(a=a, b=b, c=c), type="skins", carry=False)
    assert [(x["id"], x["value"]) for x in flat["rows"]] == [("a", 1), ("b", 1), ("c", 0)]


def test_skins_wait_for_missing_scores():
    scores = card(a=[4, 3, 2], b=[4, None, 3])
    r = play({"a": (0, ""), "b": (0, "")}, scores, type="skins", carry=True)
    assert [x["hole"] for x in r["log"]] == [1] and r["status"] == "in_progress"
    flat = play({"a": (0, ""), "b": (0, "")}, scores, type="skins", carry=False)
    assert [x["hole"] for x in flat["log"]] == [1, 3]


def test_no_skins_won_means_no_winner():
    r = play({"a": (0, ""), "b": (0, "")}, card(a=PARS, b=PARS), type="skins", carry=True)
    assert r["status"] == "complete" and r["winners"] == []


# ---------------------------------------------------------------- teams

FOUR = {"a1": (0, "A"), "a2": (0, "A"), "b1": (0, "B"), "b2": (0, "B")}


def test_team_best_ball_and_aggregate():
    up = [p + 1 for p in PARS]
    scores = card(a1=PARS, a2=up, b1=[p + (i % 2) for i, p in enumerate(PARS)], b2=[p + (i + 1) % 2 for i, p in enumerate(PARS)])
    # best one ball: A 72, B 72. Two balls: A 72+90 = 162, B (72+9)+(72+9) = 162.
    assert table(play(FOUR, scores, type="team", mode="best_ball", count=1)) == [("A", 72, 1, True), ("B", 72, 1, True)]
    both = play(FOUR, scores, type="team", mode="aggregate", count=2)
    assert table(both) == [("A", 162, 1, True), ("B", 162, 1, True)] and both["rows"][0]["to_par"] == 18


def test_team_picked_up_ball():
    scores = card(a1=PARS, a2=[PICKED_UP] + PARS[1:], b1=PARS, b2=PARS)
    assert not play(FOUR, scores, type="team", mode="best_ball", count=1)["rows"][0]["no_result"]
    r = play(FOUR, scores, type="team", mode="aggregate", count=2)
    assert r["winners"] == ["B"] and r["rows"][1]["no_result"]


# ---------------------------------------------------------------- versions

def test_played_holes_keep_their_ruleset():
    # b gets no strokes on holes 1-9 and a full 18 from hole 10: 72 gross - 9 = 63
    before, after = rules({"a": (0, ""), "b": (0, "")}, type="stroke"), rules({"a": (0, ""), "b": (18, "")}, type="stroke")
    mixed = {n: before[n] if n < 10 else after[n] for n in before}
    r = evaluate(HOLES, mixed, card(a=PARS, b=PARS))[0]
    assert table(r) == [("b", 63, 1, False), ("a", 72, 2, False)]


# ---------------------------------------------------------------- projection

def ev(i, strokes, actor="A", parents=(), kind="score", hole=1, result="strokes"):
    return SimpleNamespace(id=str(i), player_id="p", hole=hole, result=result, strokes=strokes, parents=list(parents),
                           actor_id=actor, kind=kind)


def outcome(events):
    c = project(events)[("p", 1)]
    return c["conflict"], c["strokes"], [str(h.id) for h in c["heads"]]


@pytest.mark.parametrize("events, expected", [
    ([ev(1, 5), ev(2, 4, parents=["1"])], (False, 4, ["2"])),                       # own correction
    ([ev(1, 5), ev(2, 4, "B")], (True, None, ["1", "2"])),                          # two scorers disagree
    ([ev(1, 5), ev(2, 5, "B")], (False, 5, ["1", "2"])),                            # two scorers agree
    ([ev(1, 5), ev(2, 4, "B", ["1"])], (True, None, ["1", "2"])),                   # cannot overwrite someone else
    ([ev(1, 5), ev(2, 4, "B"), ev(3, 4, parents=["1"])], (False, 4, ["2", "3"])),   # first scorer accepts
    ([ev(1, 5), ev(2, 4, "B"), ev(3, 6, "O", ["1", "2"], "resolution")], (False, 6, ["3"])),
    ([ev(1, 5), ev(2, 4, "B"), ev(3, 5, "O", ["1", "2"], "resolution"), ev(4, 7, parents=["1"])], (True, None, ["3", "4"])),
    ([ev(2, 4, parents=["1"])], (False, 4, ["2"])),                                 # parent still on its way
])
def test_projection_is_the_same_in_every_arrival_order(events, expected):
    assert {str(outcome(order)) for order in itertools.permutations(events)} == {str(expected)}


def test_conflicts_and_cleared_scores_are_unknown_to_games():
    events = [ev(1, 5), ev(2, 4, "B"), ev(3, 4, hole=2), ev(4, None, hole=2, parents=["3"], result="cleared"),
              ev(5, None, hole=3, result="picked_up"), ev(6, 3, hole=4)]
    assert known_scores(project(events), PICKED_UP) == {("p", 3): PICKED_UP, ("p", 4): 3}


def test_countback_never_ranks_an_unfinished_card_above_a_finished_one():
    config = {"title": "Game", "allowance": 100, "type": "stableford", "tie": "countback", "players": ["a", "b"]}
    full = {p: (0, "") for p in ("a", "b")}
    versions = {h["number"]: {"players": {p: {"course_handicap": 0, "team": ""} for p in (full if h["number"] <= 9 else {"a": 1})},
                              "games": {"g": config}} for h in HOLES}
    # a plays all 18 for 18 points; b leaves after 9 holes of birdies-and-pars worth the same 18 points.
    scores = {("a", h["number"]): h["par"] + 1 for h in HOLES} | {("b", h["number"]): h["par"] for h in HOLES[:9]}
    rows = evaluate(HOLES, versions, scores)[0]["rows"]
    assert [(r["id"], r["value"], r["position"]) for r in rows] == [("a", 18, 1), ("b", 18, 2)]

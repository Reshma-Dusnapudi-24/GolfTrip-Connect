"""Hand-calculated tally fixtures (tally rules)."""

import random

import pytest

from app.modules.decisions.tally import tally

A, B, C, D = "a", "b", "c", "d"


def test_approval_counts_and_winner():
    result = tally("approval", [A, B, C], [{A: True, B: True, C: False}, {A: True, B: False, C: False},
                                           {A: False, B: True, C: True}, {A: True, B: False, C: False}])
    assert [(r["option_id"], r["value"]) for r in result["rows"]] == [(A, 3), (B, 2), (C, 1)]
    assert (result["outcome"], result["leaders"]) == ("winner", [A])


def test_single_choice_tie_is_reported_not_broken():
    result = tally("single", [A, B], [{A: True, B: False}, {A: False, B: True}])
    assert (result["outcome"], result["leaders"]) == ("tie", [A, B])


def test_score_uses_average_so_late_options_are_not_penalized():
    # A: (5+4+3)/3 = 4.0. B was added late and rated by two people: (5+4)/2 = 4.5.
    result = tally("score", [A, B], [{A: 5, B: 5}, {A: 4, B: 4}, {A: 3}])
    assert result["rows"][0] | {} == {"option_id": B, "value": 4.5, "total": 9, "voters": 2}
    assert result["leaders"] == [B]


def test_ranked_choice_transfers_votes():
    # Firsts: A4 B3 C2. C is eliminated; both C ballots move to B: B5 beats A4.
    ballots = [{A: 1, B: 2, C: 3}] * 4 + [{B: 1, A: 2, C: 3}] * 3 + [{C: 1, B: 2, A: 3}] * 2
    result = tally("ranked", [A, B, C], ballots)
    assert result["rounds"][0]["counts"] == {A: 4, B: 3, C: 2}
    assert result["rounds"][0]["eliminated"] == C
    assert result["rounds"][1]["counts"] == {A: 4, B: 5}
    assert result["leaders"] == [B]


def test_ranked_choice_exhausted_ballots():
    # Firsts A2 B2 C1; the C ballot ranks nobody else, so it exhausts and A/B tie.
    result = tally("ranked", [A, B, C], [{A: 1}, {A: 1}, {B: 1}, {B: 1}, {C: 1}])
    assert result["rounds"][1] == {"counts": {A: 2, B: 2}, "exhausted": 1, "eliminated": None, "tie_break": None}
    assert (result["outcome"], result["leaders"]) == ("tie", [A, B])


def test_ranked_elimination_tie_break_is_documented():
    # B and C both have one first choice; C has the lower overall ranking score, so C goes.
    ballots = [{A: 1, B: 2}, {A: 1, B: 2}, {B: 1, A: 2}, {C: 1, B: 2}]
    result = tally("ranked", [A, B, C], ballots)
    assert result["rounds"][0]["eliminated"] == C
    assert result["rounds"][0]["tie_break"] == "lowest overall ranking score"
    assert result["outcome"] == "tie"


def test_availability_prefers_fewest_no_on_equal_yes():
    result = tally("availability", [A, B], [{A: "yes", B: "yes"}, {A: "yes", B: "yes"}, {A: "no", B: "maybe"}])
    assert result["leaders"] == [B]


@pytest.mark.parametrize("method", ["approval", "single", "ranked", "score", "availability"])
def test_no_votes(method):
    assert tally(method, [A, B], [])["outcome"] == "no_votes"


def test_ballot_order_never_changes_the_result():
    rng = random.Random(7)
    ballots = [dict(zip(rng.sample([A, B, C, D], 4), range(1, 5))) for _ in range(25)]
    expected = tally("ranked", [A, B, C, D], ballots)
    for _ in range(50):
        rng.shuffle(ballots)
        assert tally("ranked", [A, B, C, D], ballots) == expected

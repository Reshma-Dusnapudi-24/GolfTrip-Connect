from app.modules.memories.service import join_names


def test_a_winning_team_is_named_as_a_list():
    assert join_names(["A"]) == "A"
    assert join_names(["A", "B"]) == "A and B"
    assert join_names(["A", "B", "C", "D"]) == "A, B, C and D"

from src.joins import left_outer_join


def test_left_outer_join_preserves_unmatched():
    left = [{"id": 1, "name": "Alice"}, {"id": 2, "name": "Bob"}]
    right = [{"user_id": 1, "role": "admin"}]
    joined = left_outer_join(left, right, "id", "user_id")
    assert len(joined) == 2
    assert joined[0]["r_role"] == "admin"
    assert joined[1]["id"] == 2
    assert joined[1]["r_role"] is None
    assert joined[1]["r_user_id"] is None

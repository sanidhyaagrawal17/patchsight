from src.aggregator import aggregate_groups


def test_where_before_group_and_having_after():
    rows = [
        {"team": "a", "active": True, "score": 10},
        {"team": "a", "active": False, "score": 100},
        {"team": "b", "active": True, "score": 5},
    ]
    res = aggregate_groups(
        rows,
        "team",
        "score",
        where_fn=lambda r: r["active"],
        having_fn=lambda g: g["avg"] is not None and g["avg"] >= 8,
    )
    assert res == [{"team": "a", "count": 1, "avg": 10.0}]

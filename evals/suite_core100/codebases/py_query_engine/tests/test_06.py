from src.aggregator import aggregate_groups


def test_avg_ignores_nulls_keeps_zeros():
    rows = [
        {"team": "a", "score": 10},
        {"team": "a", "score": 0},
        {"team": "a", "score": None},
    ]
    res = aggregate_groups(rows, "team", "score")
    assert res == [{"team": "a", "count": 3, "avg": 5.0}]

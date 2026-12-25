from src.paginator import keyset_paginate


def test_keyset_pagination_ties_no_duplicates_or_skips():
    rows = [
        {"ts": 10, "id": 1},
        {"ts": 10, "id": 2},
        {"ts": 10, "id": 3},
        {"ts": 20, "id": 4},
    ]
    p1, cursor = keyset_paginate(rows, "ts", "id", limit=2)
    assert [r["id"] for r in p1] == [1, 2]
    assert cursor == (10, 2)
    p2, cursor2 = keyset_paginate(rows, "ts", "id", after_cursor=cursor, limit=2)
    assert [r["id"] for r in p2] == [3, 4]
    assert cursor2 is None

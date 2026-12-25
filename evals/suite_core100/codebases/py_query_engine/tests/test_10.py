from src.paginator import multi_sort


def test_multi_key_mixed_asc_desc_sort_stability():
    rows = [
        {"dept": "b", "score": 10, "id": 1},
        {"dept": "a", "score": 5, "id": 2},
        {"dept": "a", "score": 10, "id": 3},
        {"dept": "a", "score": 10, "id": 4},
    ]
    sorted_rows = multi_sort(rows, [("dept", False), ("score", True)])
    assert [r["id"] for r in sorted_rows] == [3, 4, 2, 1]

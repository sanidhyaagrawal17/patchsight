from src.aggregator import aggregate_groups


def test_group_by_empty_group_count():
    rows = [{"dept": "eng", "salary": 100}, {"dept": "eng", "salary": 120}]
    res = aggregate_groups(rows, "dept", "salary", expected_groups=["eng", "sales"])
    by_dept = {r["dept"]: r for r in res}
    assert by_dept["eng"]["count"] == 2
    assert by_dept["sales"]["count"] == 0
    assert by_dept["sales"]["avg"] is None

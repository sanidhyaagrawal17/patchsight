from src.evaluator import get_nested


def test_nested_dotted_path_missing_intermediate():
    row = {"user": None, "meta": {"tier": "pro"}}
    assert get_nested(row, "meta.tier") == "pro"
    assert get_nested(row, "user.profile.email") is None
    assert get_nested(row, "missing.key") is None

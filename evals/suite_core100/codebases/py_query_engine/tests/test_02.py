from src.evaluator import matches_where
from src.parser import parse_expression


def test_and_or_precedence():
    ast = parse_expression("a = 1 OR b = 2 AND c = 3")
    assert ast[0] == "OR"
    assert matches_where(ast, {"a": 1, "b": 0, "c": 0}) is True
    assert matches_where(ast, {"a": 0, "b": 2, "c": 0}) is False
    assert matches_where(ast, {"a": 0, "b": 2, "c": 3}) is True

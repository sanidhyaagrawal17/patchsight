from src.evaluator import eval_ast, matches_where
from src.parser import parse_expression


def test_null_three_valued_logic():
    ast_eq = parse_expression("score = NULL")
    assert eval_ast(ast_eq, {"score": None}) is None
    assert matches_where(ast_eq, {"score": None}) is False

    ast_is = parse_expression("score IS NULL")
    assert eval_ast(ast_is, {"score": None}) is True
    assert matches_where(ast_is, {"score": None}) is True

    ast_and = parse_expression("score = NULL AND active = 1")
    assert eval_ast(ast_and, {"score": None, "active": 0}) is False
    assert eval_ast(ast_and, {"score": None, "active": 1}) is None

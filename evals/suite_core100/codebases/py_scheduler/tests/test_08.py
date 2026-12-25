from src.dag import collect_downstream
from src.runner import execute_dag


def test_dependency_cancellation_cascade():
    deps = {"a": [], "b": ["a"], "c": ["b"], "d": []}
    assert collect_downstream(deps, "a") == {"b", "c"}

    def boom():
        raise RuntimeError("boom")

    executed, cancelled, _ = execute_dag(
        deps,
        {"a": boom, "b": lambda: "b", "c": lambda: "c", "d": lambda: "d"},
    )
    assert executed == ["d"]
    assert cancelled == {"b", "c"}

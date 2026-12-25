from src.runner import execute_dag


def test_diamond_dag_runs_each_node_once():
    deps = {
        "a": [],
        "b": ["a"],
        "c": ["a"],
        "d": ["b", "c", "b"],
    }
    counts: dict[str, int] = {}

    def make_fn(name: str):
        def _run():
            counts[name] = counts.get(name, 0) + 1
            return name
        return _run

    executed, cancelled, results = execute_dag(deps, {k: make_fn(k) for k in deps})
    assert not cancelled
    assert executed == ["a", "b", "c", "d"]
    assert counts == {"a": 1, "b": 1, "c": 1, "d": 1}
    assert results["d"] == "d"

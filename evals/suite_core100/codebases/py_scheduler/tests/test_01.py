import pytest

from src.dag import CycleError, topological_sort


def test_topological_sort_cycle_detection():
    with pytest.raises(CycleError):
        topological_sort({"a": ["a"]})
    with pytest.raises(CycleError):
        topological_sort({"a": ["b"], "b": ["a"]})
    assert topological_sort({"c": ["a", "b"], "b": ["a"], "a": []}) == ["a", "b", "c"]

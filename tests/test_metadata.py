import pytest

from docchat.metadata import matches, normalise, resolve_filters


def test_normalise_trims_and_dedupes_tags():
    meta = normalise({"Title": "  Handbook ", "tags": "Policy, hr ,policy", "Category": "HR", "empty": "  "})
    assert meta == {"title": "Handbook", "tags": ["hr", "policy"], "category": "HR"}
    with pytest.raises(ValueError):
        normalise({f"k{i}": "v" for i in range(25)})


def test_filters_match_case_insensitively_and_tags_intersect():
    meta = {"category": "HR", "tags": ["policy", "leave"]}
    assert matches(meta, {"category": "hr"})
    assert matches(meta, {"tags": ["LEAVE"]})
    assert not matches(meta, {"tags": ["finance"]})
    assert not matches(meta, {"category": "Finance"})
    assert matches(meta, {"category": ""})  # empty filter is ignored


def test_resolve_filters_scope():
    docs = [{"id": "a", "metadata": {"category": "HR"}}, {"id": "b", "metadata": {"category": "Finance", "tags": ["travel"]}}]
    assert resolve_filters(docs, None, None) is None
    assert resolve_filters(docs, {"category": "Finance"}, None) == ("b",)
    assert resolve_filters(docs, {"tags": ["travel"]}, ["a"]) == ()
    assert resolve_filters(docs, None, ["a"]) == ("a",)

import pytest

from docchat.metadata import (
    documents_in_scope,
    effective,
    facets,
    folder_chain_metadata,
    matches,
    normalise,
    resolve_scope,
    with_folder_metadata,
)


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


DOCS = [{"id": "a", "metadata": {"category": "HR"}}, {"id": "b", "metadata": {"category": "Finance", "tags": ["travel"]}}]
CHUNKS = [
    {"id": "a1", "document_id": "a", "metadata": {}},
    {"id": "a2", "document_id": "a", "metadata": {"tags": ["travel"], "category": "Finance"}},  # chunk overrides its document
    {"id": "b1", "document_id": "b", "metadata": {}},
]


def test_effective_metadata_merges_chunk_over_document():
    assert effective({"category": "HR", "tags": ["x"]}, {"category": "Finance", "tags": ["y"]}) == {"category": "Finance", "tags": ["x", "y"]}
    assert effective(None, {"tags": ["y"]}) == {"tags": ["y"]}


def test_resolve_scope_is_per_chunk():
    assert resolve_scope(DOCS, CHUNKS, None, None) is None
    assert resolve_scope(DOCS, CHUNKS, {"category": ""}, None) is None  # empty filter = no scope
    assert resolve_scope(DOCS, CHUNKS, {"category": "Finance"}, None) == ("a2", "b1")
    assert resolve_scope(DOCS, CHUNKS, {"category": "hr"}, None) == ("a1",)
    assert resolve_scope(DOCS, CHUNKS, {"tags": ["travel"]}, ["a"]) == ("a2",)
    assert resolve_scope(DOCS, CHUNKS, None, ["a"]) == ("a1", "a2")
    assert resolve_scope(DOCS, CHUNKS, {"category": "Legal"}, None) == ()


def test_facets_count_chunks_per_value():
    f = facets(DOCS, CHUNKS)
    assert f["categories"] == [{"value": "Finance", "chunks": 2}, {"value": "HR", "chunks": 1}]
    assert f["tags"] == [{"value": "travel", "chunks": 2}]
    assert "category" in f["keys"] and "tags" in f["keys"]


FOLDERS = [
    {"id": "f_hr", "parent_id": None, "metadata": {"category": "HR", "tags": ["policy"]}},
    {"id": "f_hr_leave", "parent_id": "f_hr", "metadata": {"tags": ["leave"]}},
    {"id": "f_fin", "parent_id": None, "metadata": {"category": "Finance"}},
]
FOLDER_DOCS = [
    {"id": "d1", "folder_id": "f_hr_leave", "metadata": {}},
    {"id": "d2", "folder_id": "f_hr", "metadata": {"category": "People"}},  # document overrides its folder
    {"id": "d3", "folder_id": None, "metadata": {}},
]


def test_folder_metadata_cascades_down_the_chain():
    chain = folder_chain_metadata(FOLDERS)
    assert chain["f_hr_leave"] == {"category": "HR", "tags": ["leave", "policy"]}
    docs = {d["id"]: d["metadata"] for d in with_folder_metadata(FOLDER_DOCS, FOLDERS)}
    assert docs["d1"] == {"category": "HR", "tags": ["leave", "policy"]}
    assert docs["d2"] == {"category": "People", "tags": ["policy"]}
    assert docs["d3"] == {}


def test_documents_in_scope_expands_folders_and_subfolders():
    assert documents_in_scope(FOLDER_DOCS, FOLDERS, None, None) is None
    assert documents_in_scope(FOLDER_DOCS, FOLDERS, [], []) is None
    assert documents_in_scope(FOLDER_DOCS, FOLDERS, None, ["f_hr"]) == ["d1", "d2"]
    assert documents_in_scope(FOLDER_DOCS, FOLDERS, ["d3"], ["f_hr_leave"]) == ["d1", "d3"]
    assert documents_in_scope(FOLDER_DOCS, FOLDERS, None, ["f_fin"]) == []

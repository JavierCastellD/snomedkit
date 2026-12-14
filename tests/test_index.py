"""Tests for the search indexes. FAISS tests are skipped if it is not installed."""

import importlib.util

import numpy as np
import pytest

from snomedkit.embeddings import FaissIndex, NumpyIndex, build_index

HAS_FAISS = importlib.util.find_spec("faiss") is not None
needs_faiss = pytest.mark.skipif(not HAS_FAISS, reason="faiss is not installed")
BACKENDS = ["numpy", pytest.param("faiss", marks=needs_faiss)]

EMBEDDINGS = {"east": [2, 0], "north": [0, 5], "northeast": [1, 1], "west": [-1, 0]}


@pytest.mark.parametrize("backend", BACKENDS)
def test_cosine_similarity(backend: str) -> None:
    similarities, ids = build_index(EMBEDDINGS, backend).search_similar([[10, 1], [0, 0.1]], n=2)
    assert ids == [["east", "northeast"], ["north", "northeast"]]
    assert similarities[0] == pytest.approx([10 / 101**0.5, 11 / 202**0.5])
    assert similarities[1] == pytest.approx([1, 0.5**0.5])


@pytest.mark.parametrize("backend", BACKENDS)
def test_asking_for_more_than_there_are(backend: str) -> None:
    similarities, ids = build_index(EMBEDDINGS, backend).search_similar([[1, 0]], n=50)
    assert sorted(ids[0]) == sorted(EMBEDDINGS)
    assert len(similarities[0]) == 4


@pytest.mark.parametrize("backend", BACKENDS)
def test_inputs_are_not_modified(backend: str) -> None:
    vector, query = np.array([3, 4], dtype=np.float32), np.array([[6, 8]], dtype=np.float32)
    build_index({1: vector}, backend).search_similar(query)
    assert vector.tolist() == [3, 4]
    assert query.tolist() == [[6, 8]]


def test_numpy_matches_a_full_sort() -> None:
    rng = np.random.default_rng(0)
    vectors, queries = rng.normal(size=(500, 16)), rng.normal(size=(150, 16))
    _, ids = NumpyIndex(dict(enumerate(vectors))).search_similar(queries, n=10)
    unit = vectors / np.linalg.norm(vectors, axis=1, keepdims=True)
    assert ids == np.argsort(-(queries @ unit.T), axis=1)[:, :10].tolist()


@needs_faiss
def test_numpy_and_faiss_agree() -> None:
    rng = np.random.default_rng(1)
    embeddings = dict(enumerate(rng.normal(size=(500, 16))))
    queries = rng.normal(size=(150, 16))
    numpy_similarities, numpy_ids = NumpyIndex(embeddings).search_similar(queries, n=10)
    faiss_similarities, faiss_ids = FaissIndex(embeddings).search_similar(queries, n=10)
    assert numpy_ids == faiss_ids
    np.testing.assert_allclose(numpy_similarities, faiss_similarities, atol=1e-5)


@needs_faiss
@pytest.mark.parametrize("description", ["HNSW8", "IVF2,Flat"])
def test_other_faiss_indexes(description: str) -> None:
    rng = np.random.default_rng(2)
    embeddings = dict(enumerate(rng.normal(size=(200, 8))))
    index = build_index(embeddings, f"faiss:{description}")
    similarities, ids = index.search_similar([embeddings[7]], n=200)
    assert ids[0][0] == 7
    # These may find fewer, but never repeat an entry to fill the gap.
    assert len(ids[0]) == len(set(ids[0])) == len(similarities[0])


def test_auto_and_missing_faiss(monkeypatch: pytest.MonkeyPatch) -> None:
    assert isinstance(build_index(EMBEDDINGS), FaissIndex if HAS_FAISS else NumpyIndex)
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)
    monkeypatch.setitem(__import__("sys").modules, "faiss", None)
    assert isinstance(build_index(EMBEDDINGS), NumpyIndex)
    with pytest.raises(ImportError, match=r"snomedkit\[faiss\]"):
        build_index(EMBEDDINGS, "faiss")


def test_errors() -> None:
    with pytest.raises(ValueError, match="is empty"):
        build_index({}, "numpy")
    with pytest.raises(ValueError, match="index must be"):
        build_index(EMBEDDINGS, "other")
    with pytest.raises(ValueError, match="at least 1"):
        build_index(EMBEDDINGS, "numpy").search_similar([[1, 0]], n=0)

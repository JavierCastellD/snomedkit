"""Similarity search over a dictionary of embeddings, with NumPy or FAISS."""

from __future__ import annotations

import importlib.util
from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

# Queries compared at once by NumpyIndex, to limit the memory used.
_BATCH_SIZE = 64


def _normalized(vectors: ArrayLike) -> NDArray[np.float32]:
    """Return a copy of the vectors with length 1, so a dot product is a cosine similarity."""
    matrix = np.array(vectors, dtype=np.float32)
    if matrix.ndim != 2:
        raise ValueError("Expected a list of embeddings of the same size.")
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    matrix /= np.where(norms == 0, 1, norms)
    return matrix


class VectorIndex(ABC):
    """Finds the embeddings most similar to a given one, by cosine similarity.

    Attributes:
        index2entity: The ID of each embedding, in the order they are stored.
    """

    def __init__(self, embedding_dictionary: Mapping[Any, ArrayLike]) -> None:
        """Build the index from a dictionary that maps IDs to embeddings."""
        if not embedding_dictionary:
            raise ValueError("The embedding dictionary is empty.")
        self.index2entity = list(embedding_dictionary)
        self._build(_normalized(list(embedding_dictionary.values())))

    def __len__(self) -> int:
        return len(self.index2entity)

    def search_similar(
        self, embeddings: ArrayLike, n: int = 10
    ) -> tuple[list[list[float]], list[list[Any]]]:
        """Return the ``n`` most similar entries for each embedding, most similar first.

        Returns:
            The similarities and the IDs, each with one list per embedding. The lists are
            shorter than ``n`` if the index has fewer entries.
        """
        if n < 1:
            raise ValueError("n must be at least 1.")
        similarities, positions = self._search(_normalized(embeddings), min(n, len(self)))
        # FAISS fills the places it could not find with position -1.
        found = positions >= 0
        return (
            [row[ok].tolist() for row, ok in zip(similarities, found, strict=True)],
            [
                [self.index2entity[i] for i in row[ok]]
                for row, ok in zip(positions, found, strict=True)
            ],
        )

    @abstractmethod
    def _build(self, vectors: NDArray[np.float32]) -> None:
        """Store the normalized embeddings."""

    @abstractmethod
    def _search(
        self, queries: NDArray[np.float32], n: int
    ) -> tuple[NDArray[np.float32], NDArray[np.int64]]:
        """Return the similarities and positions of the ``n`` best entries for each query."""


class NumpyIndex(VectorIndex):
    """Exact search with NumPy."""

    def _build(self, vectors: NDArray[np.float32]) -> None:
        self._vectors = vectors

    def _search(
        self, queries: NDArray[np.float32], n: int
    ) -> tuple[NDArray[np.float32], NDArray[np.int64]]:
        similarities = np.empty((len(queries), n), dtype=np.float32)
        positions = np.empty((len(queries), n), dtype=np.int64)
        for start in range(0, len(queries), _BATCH_SIZE):
            batch = slice(start, start + _BATCH_SIZE)
            scores = queries[batch] @ self._vectors.T
            # Pick the n best without sorting everything, then sort only those.
            best = np.argpartition(-scores, n - 1, axis=1)[:, :n]
            best_scores = np.take_along_axis(scores, best, axis=1)
            order = np.lexsort((best, -best_scores), axis=1)
            positions[batch] = np.take_along_axis(best, order, axis=1)
            similarities[batch] = np.take_along_axis(best_scores, order, axis=1)
        return similarities, positions


class FaissIndex(VectorIndex):
    """Search with FAISS. Needs ``pip install "snomedkit[faiss]"``.

    Attributes:
        faiss_index: The FAISS index.
    """

    def __init__(
        self, embedding_dictionary: Mapping[Any, ArrayLike], description: str = "Flat"
    ) -> None:
        """Build the index.

        Parameters:
            embedding_dictionary: Maps IDs to embeddings.
            description: The kind of index, as in ``faiss.index_factory``. ``"Flat"`` (default)
                is exact. Others, such as ``"HNSW32"``, are faster but miss some results, and many
                when ``n`` is large.
        """
        self._description = description
        super().__init__(embedding_dictionary)

    def _build(self, vectors: NDArray[np.float32]) -> None:
        try:
            import faiss
        except ImportError as error:
            raise ImportError(
                'FAISS is not installed. Install it with: pip install "snomedkit[faiss]"'
            ) from error
        self.faiss_index = faiss.index_factory(
            vectors.shape[1], self._description, faiss.METRIC_INNER_PRODUCT
        )
        if not self.faiss_index.is_trained:
            self.faiss_index.train(vectors)
        self.faiss_index.add(vectors)

    def _search(
        self, queries: NDArray[np.float32], n: int
    ) -> tuple[NDArray[np.float32], NDArray[np.int64]]:
        return self.faiss_index.search(queries, n)


def build_index(embedding_dictionary: Mapping[Any, ArrayLike], index: str = "auto") -> VectorIndex:
    """Build an index over a dictionary that maps IDs to embeddings.

    Parameters:
        embedding_dictionary: Maps IDs to embeddings.
        index: ``"numpy"``, ``"faiss"``, or ``"auto"`` (default) to use FAISS if it is
            installed and NumPy otherwise. All three are exact. ``"faiss:<description>"``
            chooses another kind of FAISS index, such as ``"faiss:HNSW32"``.
    """
    if index == "auto":
        index = "faiss" if importlib.util.find_spec("faiss") else "numpy"
    if index == "numpy":
        return NumpyIndex(embedding_dictionary)
    backend, _, description = index.partition(":")
    if backend == "faiss":
        return FaissIndex(embedding_dictionary, description or "Flat")
    raise ValueError(
        f"index must be 'auto', 'numpy', 'faiss' or 'faiss:<description>', not {index!r}"
    )

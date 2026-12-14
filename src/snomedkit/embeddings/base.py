"""The interface of embedding models, and saving and loading embeddings."""

from __future__ import annotations

import warnings
from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
from numpy.typing import ArrayLike, NDArray

from .._rf2 import StrPath


def save_embeddings(embedding_dictionary: Mapping[Any, ArrayLike], filename: StrPath) -> None:
    """Save a dictionary of embeddings to a compressed NumPy file (``.npz``).

    Parameters:
        embedding_dictionary: Maps IDs to embeddings. IDs must be all ``int`` or all ``str``.
        filename: The file to write. ``.npz`` is added if it is missing.
    """
    if len({isinstance(key, str) for key in embedding_dictionary}) > 1:
        raise TypeError("The IDs must be all int or all str.")
    ids = np.array(list(embedding_dictionary))
    vectors = np.array(list(embedding_dictionary.values()), dtype=np.float32)
    np.savez_compressed(filename, ids=ids, vectors=vectors)


def load_embeddings(filename: StrPath) -> dict[Any, NDArray[np.float32]]:
    """Load a dictionary of embeddings saved with :func:`save_embeddings`."""
    with np.load(filename, allow_pickle=False) as data:
        return dict(zip(data["ids"].tolist(), data["vectors"], strict=True))


class EmbeddingModel(ABC):
    """Base class for embedding models, such as BERT or FastText.

    To use a model, write a subclass with :meth:`get_embedding`. If the model can embed many
    texts at once, override :meth:`get_embeddings` too, which makes building the embeddings of
    a whole release much faster. The other methods are optional.

    Attributes:
        model: The model loaded or trained by the constructor, or ``None``.
    """

    def __init__(self, model_path: str | None = None, corpora: list[str] | None = None) -> None:
        """Load the model from ``model_path``, or train it with ``corpora``, if given.

        Parameters:
            model_path: Passed to :meth:`load_model`.
            corpora: Paths of the corpora, passed to :meth:`train_model`. Ignored, with a
                warning, if ``model_path`` is also given.
        """
        self.model: Any = None
        if model_path is not None:
            if corpora is not None:
                warnings.warn(
                    "Both model_path and corpora were given: corpora is ignored.", stacklevel=2
                )
            self.model = self.load_model(model_path)
        elif corpora is not None:
            self.model = self.train_model(corpora)

    @abstractmethod
    def get_embedding(self, word: str) -> ArrayLike:
        """Return the embedding of a text, which can have one or more words."""

    def get_embeddings(self, words_list: Sequence[str]) -> ArrayLike:
        """Return the embeddings of several texts, in the same order."""
        return [self.get_embedding(word) for word in words_list]

    def get_embedding_from_list(
        self, names_list: Sequence[str], agg_average: bool = True
    ) -> NDArray[Any]:
        """Return one embedding for several texts: their average, or their sum.

        Parameters:
            names_list: The texts. At least one is needed.
            agg_average: Whether to average the embeddings or to add them up.
        """
        if len(names_list) == 0:
            raise ValueError("names_list is empty: at least one text is needed.")
        vectors = np.asarray(self.get_embeddings(names_list))
        return vectors.mean(axis=0) if agg_average else vectors.sum(axis=0)

    def train_model(self, corpora: list[str]) -> Any:
        """Train a model from a list of corpus paths and return it. Optional."""
        raise NotImplementedError(f"{type(self).__name__} does not support training.")

    def save_model(self, model_path: str) -> None:
        """Save the model. Optional."""
        raise NotImplementedError(f"{type(self).__name__} does not support saving.")

    def load_model(self, model_path: str) -> Any:
        """Load a model from a path and return it. Optional."""
        raise NotImplementedError(f"{type(self).__name__} does not support loading.")

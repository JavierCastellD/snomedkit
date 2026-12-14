"""Creation of embedding dictionaries from SNOMED CT concepts."""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import numpy as np
from numpy.typing import NDArray

from ..snomed import Snomed, _warn_not_found
from .base import EmbeddingModel

# Texts given at once to EmbeddingModel.get_embeddings.
_BATCH_SIZE = 1024


def create_embedding_dictionary(
    snomed: Snomed,
    embedding_model: EmbeddingModel,
    concepts: Iterable[int] | None = None,
    dictionary_descriptions: bool = True,
) -> dict[Any, NDArray[np.float32]]:
    """Compute the embeddings of SNOMED CT concepts from their descriptions.

    Parameters:
        snomed: The SNOMED CT release.
        embedding_model: The model that turns descriptions into embeddings.
        concepts: IDs of the concepts to include, such as those of some hierarchies. Repeated
            IDs are included once. By default, all active concepts outside the metadata.
        dictionary_descriptions: Compute one embedding per description (default) or, if false,
            one per concept: the average of all its descriptions.

    Returns:
        A dictionary that maps keys such as ``"22298006_0"`` (concept and position of the
        description) to embeddings or, without ``dictionary_descriptions``, concept IDs to
        embeddings. Concepts without descriptions are left out.
    """
    if concepts is None:
        selected = [concept for concept in snomed.concepts.values() if concept.active]
    else:
        selected = []
        for sct_id in dict.fromkeys(concepts):
            concept = snomed.get_concept(sct_id)
            if concept is None:
                _warn_not_found(sct_id)
            else:
                selected.append(concept)
    selected = [concept for concept in selected if concept.descriptions]

    result: dict[Any, NDArray[np.float32]] = {}
    batch: list[Any] = []
    texts: list[str] = []
    for i, concept in enumerate(selected):
        batch.append(concept)
        texts += concept.descriptions
        if len(texts) < _BATCH_SIZE and i < len(selected) - 1:
            continue
        vectors = np.asarray(embedding_model.get_embeddings(texts), dtype=np.float32)
        start = 0
        for done in batch:
            end = start + len(done.descriptions)
            if dictionary_descriptions:
                for position in range(start, end):
                    # Copied so that the whole batch is not kept in memory.
                    result[f"{done.id}_{position - start}"] = vectors[position].copy()
            else:
                result[done.id] = vectors[start:end].mean(axis=0)
            start = end
        batch, texts = [], []
    return result

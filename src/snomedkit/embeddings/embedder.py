"""Similarity search and postcoordination over SNOMED CT with embeddings."""

from __future__ import annotations

import warnings
from collections import Counter
from collections.abc import Hashable, Iterable, Mapping, Sequence
from typing import Any, TypeVar

import numpy as np
from numpy.typing import ArrayLike, NDArray

from ..constants import IS_A_ID
from ..rules import SnomedRulesFilter
from ..snomed import Snomed
from .base import EmbeddingModel
from .index import VectorIndex, build_index

T = TypeVar("T", bound=Hashable)

# Texts given at once to EmbeddingModel.get_embeddings.
_BATCH_SIZE = 1024


def _by_frequency(values: Iterable[T]) -> list[T]:
    """Return the distinct values, most frequent first. Ties keep their original order."""
    return [value for value, _ in Counter(values).most_common()]


class SnomedEmbedder:
    """Finds SNOMED CT concepts similar to a text, and postcoordinates clinical terms.

    Attributes:
        snomed: The SNOMED CT release.
        embedding_model: The model that turns texts into embeddings.
        embedding_dictionary: Maps concept IDs to embeddings or, with
            ``dictionary_descriptions``, keys such as ``"22298006_0"`` (concept and position of
            the description).
        rules_filter: The concept model rules, or ``None``.
        dictionary_descriptions: Whether there is one embedding per description.
        types: The types available to filter searches.
        search_k: How many similar concepts are examined to find a reference or target concept.
    """

    def __init__(
        self,
        snomed: Snomed,
        embedding_model: EmbeddingModel,
        id2name: Mapping[Any, str] | None = None,
        embedding_dictionary: Mapping[Any, ArrayLike] | None = None,
        embedding_types_dictionary: Mapping[str, Mapping[Any, ArrayLike]] | None = None,
        rules_filter: SnomedRulesFilter | None = None,
        dictionary_descriptions: bool = False,
        index: str = "auto",
        search_k: int = 1000,
    ) -> None:
        """Prepare the embeddings and the search index.

        Without ``embedding_dictionary`` or ``embedding_types_dictionary``, the embeddings of
        all active concepts outside the metadata are computed, which can take long. Save them
        with ``save_embeddings(embedder.embedding_dictionary, path)`` to reuse them.

        Parameters:
            snomed: The SNOMED CT release.
            embedding_model: The model that turns texts into embeddings.
            id2name: Names to show in the results, with the same keys as the embeddings. By
                default, the FSN or, with ``dictionary_descriptions``, the description.
            embedding_dictionary: Embeddings already computed, by concept ID.
            embedding_types_dictionary: Embeddings grouped by type, as ``{type: {ID: embedding}}``,
                to allow searches within a type. The types can be any grouping you choose.
            rules_filter: If given, postcoordination only uses values that the rules allow.
            dictionary_descriptions: Use one embedding per description instead of the average
                of all the descriptions of a concept. Embeddings given must then have keys such
                as ``"22298006_0"``.
            index: The search backend: ``"auto"``, ``"numpy"``, ``"faiss"`` or
                ``"faiss:<description>"``. See :func:`~snomedkit.embeddings.build_index`.
                Approximate FAISS indexes are not recommended for postcoordination.
            search_k: How many similar concepts are examined to find a reference or target
                concept for postcoordination.
        """
        self.snomed = snomed
        self.embedding_model = embedding_model
        self.rules_filter = rules_filter
        self.dictionary_descriptions = dictionary_descriptions
        self.search_k = search_k
        self._names = self._with_normal_keys(id2name or {})

        by_type = {
            concept_type: self._with_normal_keys(embeddings)
            for concept_type, embeddings in (embedding_types_dictionary or {}).items()
        }
        if embedding_dictionary is not None:
            self.embedding_dictionary = self._with_normal_keys(embedding_dictionary)
        elif by_type:
            self.embedding_dictionary = {
                key: embedding for group in by_type.values() for key, embedding in group.items()
            }
        else:
            self.embedding_dictionary = self._compute_embeddings()

        self.types = list(by_type)
        self._index = build_index(self.embedding_dictionary, index)
        self._type_indexes = {t: build_index(group, index) for t, group in by_type.items()}

    # ------------------------------------------------------------------- search

    def get_most_similar_concept(
        self, word: str, n: int = 1, concept_type: str | None = None, unique: bool = True
    ) -> list[tuple[int, float, str]]:
        """Return the ``n`` concepts most similar to a text, most similar first.

        Similarity is the cosine similarity between the embedding of the text and those in
        ``embedding_dictionary``.

        Parameters:
            word: The text.
            n: How many results to return.
            concept_type: Search only concepts of this type (see ``types``).
            unique: Only matters with one embedding per description. If true, each concept is
                returned once, with its most similar description. If false, each description
                is a separate result, so a concept can appear several times.

        Returns:
            ``(concept ID, similarity, name)`` for each result. With one embedding per
            description, the name is the description that matched.
        """
        return self._most_similar(self._embed(word)[np.newaxis], n, concept_type, unique)[0]

    def get_most_similar_concept_embedding(
        self,
        embedding: ArrayLike,
        n: int = 1,
        concept_type: str | None = None,
        unique: bool = True,
    ) -> list[tuple[int, float, str]]:
        """Return the ``n`` concepts most similar to an embedding, most similar first.

        Works like :meth:`get_most_similar_concept`.
        """
        return self._most_similar(np.asarray(embedding)[np.newaxis], n, concept_type, unique)[0]

    def get_most_similar_concepts(
        self,
        words_list: Sequence[str],
        n: int = 1,
        concept_type: str | None = None,
        unique: bool = True,
    ) -> list[list[tuple[int, float, str]]]:
        """Return the ``n`` concepts most similar to each of several texts.

        Gives the same results as calling :meth:`get_most_similar_concept` for each text, but
        faster, because the texts are embedded and searched together. Concepts with the same
        similarity can come in a different order.

        Returns:
            One list of results per text, in the same order.
        """
        if len(words_list) == 0:
            return []
        embeddings = self.embedding_model.get_embeddings(words_list)
        return self._most_similar(embeddings, n, concept_type, unique)

    def get_most_similar_concepts_embeddings(
        self,
        embeddings: ArrayLike,
        n: int = 1,
        concept_type: str | None = None,
        unique: bool = True,
    ) -> list[list[tuple[int, float, str]]]:
        """Return the ``n`` concepts most similar to each of several embeddings.

        Works like :meth:`get_most_similar_concepts`.
        """
        return self._most_similar(embeddings, n, concept_type, unique)

    def identify_semantic_type(self, clinical_term: str, n: int = 5) -> list[str]:
        """Return the likely semantic types of a term, most likely first.

        They are the semantic types of its ``n`` most similar concepts, by frequency.
        """
        return self._semantic_types(self._embed(clinical_term), n)

    def identify_top_level_hierarchy(self, clinical_term: str, n: int = 5) -> list[int]:
        """Return the likely top-level concepts of a term, most likely first.

        They are the top-level concepts of its ``n`` most similar concepts, by frequency.
        """
        similar = self._similar_ids(self._embed(clinical_term), n)
        hierarchies = (self.snomed.get_top_level_concept(sct_id) for sct_id in similar)
        return _by_frequency(h for h in hierarchies if h is not None)

    # --------------------------------------------------------- postcoordination

    def get_postcoordinated_expression(self, clinical_term: str) -> dict[str, Any]:
        """Return a postcoordinated expression for a clinical term.

        Takes the relationships of a similar concept (the reference concept) and finds the
        value of each one by analogy between embeddings. See
        https://doi.org/10.1016/j.jbi.2023.104297. Relationships for which no value is found
        are left out, with a warning.

        Returns:
            A dictionary with ``clinical_term``, ``semantic_type`` and ``relations``, a list of
            dictionaries with ``relation_name``, ``relation_id``, ``target_concept_name`` and
            ``target_concept_id``.
        """
        embedding = self._embed(clinical_term)
        semantic_types = self._semantic_types(embedding, n=5)
        semantic_type = semantic_types[0] if semantic_types else ""
        reference_id = self._reference_concepts(embedding, semantic_type, n=1)[0]

        relations = []
        related = self.snomed.get_related_concepts(reference_id)
        for relation_id in dict.fromkeys(rel_id for rel_id, _ in related):
            targets = self._target_concepts(embedding, reference_id, relation_id, 1, True)
            if targets:
                relations.append(
                    {
                        "relation_name": self.snomed.get_fsn(relation_id),
                        "relation_id": relation_id,
                        "target_concept_name": self.snomed.get_fsn(targets[0]),
                        "target_concept_id": targets[0],
                    }
                )
        return {
            "clinical_term": clinical_term,
            "semantic_type": semantic_type,
            "relations": relations,
        }

    def identify_reference_concept(
        self, clinical_term: str, semantic_type: str, n: int = 5
    ) -> list[int]:
        """Return the concepts most similar to a term that can serve as a reference.

        They have the given semantic type and at least one relationship other than |Is a|. If
        there are none among the ``search_k`` most similar concepts, the most similar concept is
        returned, with a warning.
        """
        return self._reference_concepts(self._embed(clinical_term), semantic_type, n)

    def identify_target_concept(
        self,
        clinical_term: str,
        reference_concept_id: int,
        relation_id: int,
        n: int = 5,
        apply_filtering: bool = True,
    ) -> list[int]:
        """Return the likely values of a relationship for a term, most likely first.

        Found by analogy: the term is to its value as the reference concept is to its own.

        Parameters:
            clinical_term: The term.
            reference_concept_id: A concept similar to the term that has the relationship.
            relation_id: The relationship type.
            n: How many concepts to return.
            apply_filtering: Return only values that ``rules_filter`` allows, if there is one.
                If none of the ``search_k`` most similar concepts is allowed, they are returned
                unfiltered, with a warning. |Is a| relationships are never filtered.

        Returns:
            Concept IDs. Empty, with a warning, if the reference concept does not have the
            relationship or there are no embeddings for it.
        """
        return self._target_concepts(
            self._embed(clinical_term), reference_concept_id, relation_id, n, apply_filtering
        )

    # ---------------------------------------------------------------- internals

    def _semantic_types(self, embedding: NDArray[Any], n: int) -> list[str]:
        similar = self._similar_ids(embedding, n)
        return _by_frequency(t for t in map(self.snomed.get_semantic_type, similar) if t)

    def _reference_concepts(self, embedding: NDArray[Any], semantic_type: str, n: int) -> list[int]:
        similar = self._similar_ids(embedding, self.search_k)
        found = []
        for sct_id in similar:
            if self.snomed.get_semantic_type(sct_id) == semantic_type and any(
                rel_id != IS_A_ID for rel_id, _ in self.snomed.get_related_concepts(sct_id)
            ):
                found.append(sct_id)
                if len(found) == n:
                    return found
        if found:
            warnings.warn(
                f"Only {len(found)} reference concepts of type {semantic_type!r} found among the "
                f"{len(similar)} most similar concepts.",
                stacklevel=3,
            )
            return found
        warnings.warn(
            f"No reference concept of type {semantic_type!r} found among the {len(similar)} most "
            "similar concepts. Using the most similar concept instead.",
            stacklevel=3,
        )
        return similar[:1]

    def _target_concepts(
        self,
        embedding: NDArray[Any],
        reference_id: int,
        relation_id: int,
        n: int,
        apply_filtering: bool,
    ) -> list[int]:
        reference = self._concept_embedding(reference_id)
        values = self.snomed.get_related_concepts(reference_id, filter_rels=[relation_id])
        value_embeddings = (self._concept_embedding(sct_id) for _, sct_id in values)
        value = next((e for e in value_embeddings if e is not None), None)
        if reference is None or value is None:
            warnings.warn(
                f"Cannot find a value for relationship {relation_id}: concept {reference_id} does "
                "not have it, or there are no embeddings for them.",
                stacklevel=3,
            )
            return []

        analogy = value - reference + embedding
        if not apply_filtering or self.rules_filter is None or relation_id == IS_A_ID:
            return self._similar_ids(analogy, n)

        # The term should have the same kind of relationships as the reference concept.
        similar = self._similar_ids(analogy, self.search_k)
        allowed = []
        for sct_id in similar:
            if self.rules_filter.is_in_valid_range(reference_id, relation_id, sct_id):
                allowed.append(sct_id)
                if len(allowed) == n:
                    return allowed
        if allowed:
            warnings.warn(
                f"Only {len(allowed)} values allowed for relationship {relation_id} found among "
                f"the {len(similar)} most similar concepts.",
                stacklevel=3,
            )
            return allowed
        warnings.warn(
            f"No value allowed for relationship {relation_id} found among the {len(similar)} most "
            "similar concepts. The concepts returned do not follow the SNOMED CT concept model.",
            stacklevel=3,
        )
        return similar[:n]

    def _most_similar(
        self, embeddings: ArrayLike, n: int, concept_type: str | None, unique: bool
    ) -> list[list[tuple[int, float, str]]]:
        index = self._index
        if concept_type is not None:
            if concept_type in self._type_indexes:
                index = self._type_indexes[concept_type]
            else:
                warnings.warn(
                    f"Type {concept_type!r} is not available (types: {self.types}). "
                    "Searching all concepts instead.",
                    stacklevel=3,
                )
        return [
            [(self._concept_id(key), similarity, self._name(key)) for key, similarity in found]
            for found in self._search(index, embeddings, n, unique)
        ]

    def _search(
        self, index: VectorIndex, embeddings: ArrayLike, n: int, unique: bool = True
    ) -> list[list[tuple[Any, float]]]:
        """Return the keys and similarities of the ``n`` best results for each embedding."""
        queries = np.asarray(embeddings, dtype=np.float32)
        results: list[list[tuple[Any, float]]] = [[] for _ in queries]
        pending = list(range(len(queries)))
        k = n
        while pending:
            similarities, keys = index.search_similar(queries[pending], k)
            unfinished = []
            for query, row in enumerate(pending):
                found = list(zip(keys[query], similarities[query], strict=True))
                if unique:
                    best: dict[int, tuple[Any, float]] = {}
                    for key, similarity in found:
                        best.setdefault(self._concept_id(key), (key, similarity))
                    # Several descriptions of a concept may take up places: search further.
                    if len(best) < n and len(found) == k and k < len(index):
                        unfinished.append(row)
                        continue
                    found = list(best.values())
                results[row] = found[:n]
            pending = unfinished
            k *= 2
        return results

    def _similar_ids(self, embedding: ArrayLike, n: int) -> list[int]:
        """Return the IDs of the ``n`` most similar concepts that are in the release."""
        (found,) = self._search(self._index, np.asarray(embedding)[np.newaxis], n)
        ids = (self._concept_id(key) for key, _ in found)
        return [sct_id for sct_id in ids if self.snomed.get_concept(sct_id) is not None]

    def _embed(self, text: str) -> NDArray[Any]:
        return np.asarray(self.embedding_model.get_embedding(text))

    def _concept_embedding(self, sct_id: int) -> NDArray[Any] | None:
        key = f"{sct_id}_0" if self.dictionary_descriptions else sct_id
        embedding = self.embedding_dictionary.get(key)
        return None if embedding is None else np.asarray(embedding)

    def _concept_id(self, key: Any) -> int:
        return int(key.split("_")[0]) if self.dictionary_descriptions else key

    def _with_normal_keys(self, dictionary: Mapping[Any, Any]) -> dict[Any, Any]:
        """Return a copy whose keys are ``int`` concept IDs, or ``str`` description keys."""
        key_type = str if self.dictionary_descriptions else int
        return {key_type(key): value for key, value in dictionary.items()}

    def _name(self, key: Any) -> str:
        if key in self._names:
            return self._names[key]
        sct_id = self._concept_id(key)
        concept = self.snomed.get_concept(sct_id)
        if concept is None:
            return ""
        if self.dictionary_descriptions:
            position = int(key.split("_")[1])
            if position < len(concept.descriptions):
                return concept.descriptions[position]
        return concept.fsn

    def _compute_embeddings(self) -> dict[Any, NDArray[np.float32]]:
        """Embed the descriptions of the active concepts, in batches."""
        concepts = [c for c in self.snomed.concepts.values() if c.active and c.descriptions]
        result: dict[Any, NDArray[np.float32]] = {}
        batch: list[Any] = []
        texts: list[str] = []
        for i, concept in enumerate(concepts):
            batch.append(concept)
            texts += concept.descriptions
            if len(texts) < _BATCH_SIZE and i < len(concepts) - 1:
                continue
            vectors = np.asarray(self.embedding_model.get_embeddings(texts), dtype=np.float32)
            start = 0
            for done in batch:
                end = start + len(done.descriptions)
                if self.dictionary_descriptions:
                    for position in range(start, end):
                        # Copied so that the whole batch is not kept in memory.
                        result[f"{done.id}_{position - start}"] = vectors[position].copy()
                else:
                    result[done.id] = vectors[start:end].mean(axis=0)
                start = end
            batch, texts = [], []
        return result

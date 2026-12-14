"""Walks on the SNOMED CT graph, and text corpora made from them to train embedding models."""

from __future__ import annotations

import itertools
import random
from collections.abc import Collection, Iterator

from ._rf2 import StrPath
from .snomed import Snomed


def sct_concept_walk(
    snomed: Snomed,
    initial_concept: int,
    depth: int = 1,
    concepts: Collection[int] | None = None,
) -> list[tuple[int, ...]]:
    """Return every walk that starts at a concept and follows its relationships.

    A walk alternates concepts and relationship types. For example, a walk of depth 1 is
    ``(concept, relationship type, concept)``.

    Parameters:
        snomed: The SNOMED CT release.
        initial_concept: ID of the first concept.
        depth: How many relationships to follow. A walk is shorter if it reaches a concept
            without relationships to follow.
        concepts: If given, only relationships to these concepts are followed. A ``set`` is
            much faster than a ``list``.
    """
    if depth < 0:
        raise ValueError("depth cannot be negative.")
    walks: list[tuple[int, ...]] = [(initial_concept,)]
    for _ in range(depth):
        longer = []
        for walk in walks:
            # The same relationship can appear in several groups of a concept.
            steps = dict.fromkeys(snomed.get_related_concepts(walk[-1]))
            if concepts is not None:
                steps = [step for step in steps if step[1] in concepts]
            longer += [walk + step for step in steps] or [walk]
        walks = longer
    return walks


def snomed_walks(
    snomed: Snomed, depth: int = 1, concepts: Collection[int] | None = None
) -> Iterator[tuple[int, ...]]:
    """Generate the walks of every concept, one at a time.

    There can be millions, so avoid storing them in a list for a whole release.

    Parameters:
        snomed: The SNOMED CT release.
        depth: How many relationships to follow. See :func:`sct_concept_walk`.
        concepts: If given, walks only contain these concepts. By default, walks start at all
            active concepts outside the metadata.
    """
    if concepts is None:
        starts = [sct_id for sct_id, concept in snomed.concepts.items() if concept.active]
        allowed = None
    else:
        starts = list(dict.fromkeys(concepts))
        allowed = set(starts)
    for sct_id in starts:
        yield from sct_concept_walk(snomed, sct_id, depth, allowed)


def create_walk_corpus(
    snomed: Snomed,
    corpus_path: StrPath,
    concepts: Collection[int] | None = None,
    uri_depth: int = 1,
    word_depth: int = 1,
    do_uri_walks: bool = True,
    do_word_walks: bool = True,
    do_mix_walks: bool = True,
    seed: int | None = None,
) -> None:
    """Write a text corpus made from walks, with one sentence per line.

    There are three kinds of sentences. Relationship types are always written as IDs:

    - URI sentences have the IDs of the concepts;
    - word sentences have descriptions of the concepts, with one sentence for each combination
      of descriptions;
    - mix sentences are word sentences where one concept, chosen at random, is written as its ID.

    The number of word and mix sentences grows very fast with ``word_depth``.

    Parameters:
        snomed: The SNOMED CT release.
        corpus_path: The file to write.
        concepts: If given, walks only contain these concepts.
        uri_depth: Depth of the walks for URI sentences. See :func:`sct_concept_walk`.
        word_depth: Depth of the walks for word and mix sentences.
        do_uri_walks: Whether to write URI sentences.
        do_word_walks: Whether to write word sentences.
        do_mix_walks: Whether to write mix sentences.
        seed: Makes the random choices of the mix sentences repeatable.
    """
    rng = random.Random(seed)
    with open(corpus_path, "w", encoding="utf-8") as corpus:
        if do_uri_walks:
            for walk in snomed_walks(snomed, uri_depth, concepts):
                if len(walk) > 1:
                    corpus.write(" ".join(map(str, walk)) + "\n")

        if do_word_walks or do_mix_walks:
            for walk in snomed_walks(snomed, word_depth, concepts):
                # Concepts are at the even positions and relationship types at the odd ones.
                options = [
                    snomed.get_descriptions(sct_id) if i % 2 == 0 else [str(sct_id)]
                    for i, sct_id in enumerate(walk)
                ]
                for sentence in itertools.product(*options):
                    if do_word_walks:
                        corpus.write(" ".join(sentence) + "\n")
                    if do_mix_walks and len(walk) > 1:
                        position = 2 * rng.randrange(len(walk) // 2 + 1)
                        mixed = (
                            *sentence[:position],
                            str(walk[position]),
                            *sentence[position + 1 :],
                        )
                        corpus.write(" ".join(mixed) + "\n")

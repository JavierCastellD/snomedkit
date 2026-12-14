"""Tests for walks and walk corpora on the mini release."""

from collections import Counter
from pathlib import Path

import pytest

from snomedkit import Snomed
from snomedkit.constants import IS_A_ID, ROOT_CONCEPT
from snomedkit.walks import create_walk_corpus, sct_concept_walk, snomed_walks

from .conftest import MINI_RF2

FINDING, BODY = 404684003, 123037004
DISORDER_1, DISORDER_2, COMBINED = 1000001, 1000002, 1000004
STRUCTURE, SUBSTRUCTURE = 2000001, 2000002
FINDING_SITE = 363698007


def read(path: Path) -> list[str]:
    return path.read_text(encoding="utf-8").splitlines()


def test_walks_from_a_concept(snomed: Snomed) -> None:
    assert sct_concept_walk(snomed, DISORDER_1, depth=0) == [(DISORDER_1,)]
    assert set(sct_concept_walk(snomed, DISORDER_1)) == {
        (DISORDER_1, IS_A_ID, FINDING),
        (DISORDER_1, FINDING_SITE, STRUCTURE),
    }
    assert set(sct_concept_walk(snomed, DISORDER_1, depth=2)) == {
        (DISORDER_1, IS_A_ID, FINDING, IS_A_ID, ROOT_CONCEPT),
        (DISORDER_1, FINDING_SITE, STRUCTURE, IS_A_ID, BODY),
    }


def test_walks_stop_at_concepts_without_relationships(snomed: Snomed) -> None:
    assert sct_concept_walk(snomed, ROOT_CONCEPT, depth=3) == [(ROOT_CONCEPT,)]
    assert sct_concept_walk(snomed, FINDING, depth=3) == [(FINDING, IS_A_ID, ROOT_CONCEPT)]


def test_walks_within_some_concepts(snomed: Snomed) -> None:
    walks = list(snomed_walks(snomed, depth=2, concepts=[COMBINED, DISORDER_2, FINDING]))
    assert sorted(walks) == sorted(
        [
            (COMBINED, IS_A_ID, DISORDER_2, IS_A_ID, FINDING),
            (DISORDER_2, IS_A_ID, FINDING),
            (FINDING,),
        ]
    )


def test_walks_of_a_release(snomed: Snomed) -> None:
    walks = list(snomed_walks(snomed, depth=2))
    assert len(walks) == len(set(walks))
    assert {walk[0] for walk in walks} == set(snomed.concepts)


def test_walks_do_not_start_at_inactive_concepts() -> None:
    full = Snomed.from_release(MINI_RF2, add_inactive=True)
    assert 1000009 in full.concepts
    assert 1000009 not in {walk[0] for walk in snomed_walks(full)}


def test_negative_depth(snomed: Snomed) -> None:
    with pytest.raises(ValueError, match="negative"):
        sct_concept_walk(snomed, FINDING, depth=-1)


def test_corpus(snomed: Snomed, tmp_path: Path) -> None:
    path = tmp_path / "corpus.txt"
    concepts = [DISORDER_1, STRUCTURE]

    create_walk_corpus(snomed, path, concepts, do_word_walks=False, do_mix_walks=False)
    assert read(path) == [f"{DISORDER_1} {FINDING_SITE} {STRUCTURE}"]

    create_walk_corpus(snomed, path, concepts, do_uri_walks=False, do_mix_walks=False)
    starts, ends = snomed.get_descriptions(DISORDER_1), snomed.get_descriptions(STRUCTURE)
    words = [f"{a} {FINDING_SITE} {b}" for a in starts for b in ends]
    assert Counter(read(path)) == Counter(words + ends)  # STRUCTURE is also a walk on its own

    create_walk_corpus(snomed, path, concepts, do_uri_walks=False, do_word_walks=False)
    mixed = read(path)
    assert len(mixed) == len(words)
    possible = {f"{DISORDER_1} {FINDING_SITE} {b}" for b in ends}
    possible |= {f"{a} {FINDING_SITE} {STRUCTURE}" for a in starts}
    assert set(mixed) <= possible


def test_corpus_has_all_kinds_by_default(snomed: Snomed, tmp_path: Path) -> None:
    parts = []
    for i in range(3):
        kinds = {
            name: i == j for j, name in enumerate(["do_uri_walks", "do_word_walks", "do_mix_walks"])
        }
        create_walk_corpus(snomed, tmp_path / "part.txt", uri_depth=2, word_depth=2, **kinds)
        parts.append(len(read(tmp_path / "part.txt")))
    create_walk_corpus(snomed, tmp_path / "all.txt", uri_depth=2, word_depth=2)
    assert len(read(tmp_path / "all.txt")) == sum(parts)
    assert all(parts)


def test_seed_makes_the_corpus_repeatable(snomed: Snomed, tmp_path: Path) -> None:
    texts = []
    for i, seed in enumerate([1, 1, 2]):
        create_walk_corpus(snomed, tmp_path / f"{i}.txt", word_depth=2, seed=seed)
        texts.append(read(tmp_path / f"{i}.txt"))
    assert texts[0] == texts[1] != texts[2]

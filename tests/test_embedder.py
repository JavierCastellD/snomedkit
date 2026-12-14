"""Tests for SnomedEmbedder on the mini release, with a toy model that counts words."""

import re
import shutil
import warnings
from pathlib import Path

import numpy as np
import pytest

from snomedkit import ConceptNotFoundWarning, Snomed, SnomedRulesFilter
from snomedkit.constants import IS_A_ID
from snomedkit.embeddings import EmbeddingModel, SnomedEmbedder, create_embedding_dictionary

from .conftest import MINI_RF2

FINDING, BODY = 404684003, 123037004
DISORDER_1, DISORDER_2, COMBINED, NESTED = 1000001, 1000002, 1000004, 1000005
STRUCTURE, SUBSTRUCTURE, TEST_PROCEDURE = 2000001, 2000002, 3000001
FINDING_SITE = 363698007
UNKNOWN = 999999999


class WordCountModel(EmbeddingModel):
    """One dimension per known word, plus a constant one."""

    WORDS = (
        "first",
        "second",
        "combined",
        "nested",
        "detail",
        "retired",
        "disorder",
        "one",
        "quoted",
        "finding",
        "structure",
        "substructure",
        "body",
        "procedure",
        "hierarchy",
        "root",
        "test",
        "na",
    )

    def __init__(self) -> None:
        super().__init__()
        self.batches: list[int] = []

    def get_embedding(self, word):
        words = re.findall(r"\w+", word.lower())
        return np.array([words.count(w) for w in self.WORDS] + [0.1])

    def get_embeddings(self, words_list):
        self.batches.append(len(words_list))
        return super().get_embeddings(words_list)


@pytest.fixture(scope="module")
def rules(snomed: Snomed) -> SnomedRulesFilter:
    return SnomedRulesFilter.from_release(snomed, MINI_RF2, content="postcoordinated")


@pytest.fixture(scope="module")
def embedder(snomed: Snomed, rules: SnomedRulesFilter) -> SnomedEmbedder:
    return SnomedEmbedder(
        snomed, WordCountModel(), rules_filter=rules, dictionary_descriptions=False, index="numpy"
    )


@pytest.fixture(scope="module")
def by_description(snomed: Snomed) -> SnomedEmbedder:
    return SnomedEmbedder(snomed, WordCountModel(), index="numpy")


# ------------------------------------------------------------------ embeddings


def test_embeddings_are_the_average_of_the_descriptions(
    snomed: Snomed, embedder: SnomedEmbedder
) -> None:
    model = WordCountModel()
    assert embedder.embedding_dictionary.keys() == snomed.concepts.keys()
    for sct_id, embedding in embedder.embedding_dictionary.items():
        expected = np.mean([model.get_embedding(d) for d in snomed.get_descriptions(sct_id)], 0)
        np.testing.assert_allclose(embedding, expected, rtol=1e-6)


def test_batches_do_not_change_the_result(
    snomed: Snomed, embedder: SnomedEmbedder, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("snomedkit.embeddings.dictionary._BATCH_SIZE", 3)
    model = WordCountModel()
    batched = SnomedEmbedder(snomed, model, dictionary_descriptions=False, index="numpy")
    assert len(model.batches) > 1
    assert list(batched.embedding_dictionary) == list(embedder.embedding_dictionary)
    for sct_id, embedding in embedder.embedding_dictionary.items():
        np.testing.assert_array_equal(batched.embedding_dictionary[sct_id], embedding)


def test_one_embedding_per_description(by_description: SnomedEmbedder) -> None:
    keys = [k for k in by_description.embedding_dictionary if k.startswith(f"{DISORDER_1}_")]
    assert keys == [f"{DISORDER_1}_0", f"{DISORDER_1}_1"]


def test_inactive_concepts_and_concepts_without_terms_are_left_out(tmp_path: Path) -> None:
    shutil.copytree(MINI_RF2, tmp_path, dirs_exist_ok=True)
    with open(next(tmp_path.rglob("sct2_Concept_*")), "a", encoding="utf-8") as f:
        f.write("1000010\t20260101\t1\t0\t0\n")
    with pytest.warns(UserWarning, match="1 concepts have no description"):
        full = Snomed.from_release(tmp_path, add_inactive=True)
    embeddings = create_embedding_dictionary(full, WordCountModel(), dictionary_descriptions=False)
    assert DISORDER_1 in embeddings
    assert 1000009 in full.concepts and 1000009 not in embeddings  # inactive
    assert 1000010 in full.concepts and 1000010 not in embeddings  # no terms


def test_dictionary_of_some_concepts(snomed: Snomed, embedder: SnomedEmbedder) -> None:
    concepts = snomed.get_children_of(BODY) + snomed.get_children_of(STRUCTURE)  # overlapping
    model = WordCountModel()
    some = create_embedding_dictionary(snomed, model, concepts, dictionary_descriptions=False)
    assert sorted(some) == sorted([BODY, STRUCTURE, SUBSTRUCTURE])
    for sct_id, embedding in some.items():
        np.testing.assert_array_equal(embedding, embedder.embedding_dictionary[sct_id])

    per_description = create_embedding_dictionary(snomed, model, [DISORDER_1])
    for i, description in enumerate(snomed.get_descriptions(DISORDER_1)):
        np.testing.assert_allclose(
            per_description[f"{DISORDER_1}_{i}"], model.get_embedding(description), rtol=1e-6
        )
    assert len(per_description) == len(snomed.get_descriptions(DISORDER_1))


def test_dictionary_can_include_metadata(snomed: Snomed) -> None:
    found = create_embedding_dictionary(snomed, WordCountModel(), [FINDING_SITE])
    assert list(found) == [f"{FINDING_SITE}_0"]


def test_dictionary_warns_about_unknown_concepts(snomed: Snomed) -> None:
    with pytest.warns(ConceptNotFoundWarning, match=str(UNKNOWN)):
        found = create_embedding_dictionary(snomed, WordCountModel(), [UNKNOWN, BODY])
    assert {key.split("_")[0] for key in found} == {str(BODY)}
    assert create_embedding_dictionary(snomed, WordCountModel(), []) == {}


# ---------------------------------------------------------------------- search


def test_most_similar_concepts(embedder: SnomedEmbedder) -> None:
    results = embedder.get_most_similar_concept("second quoted disorder", n=3)
    assert len(results) == 3
    sct_id, similarity, name = results[0]
    assert (sct_id, name) == (DISORDER_2, "Second test disorder")
    assert type(sct_id) is int and type(similarity) is float
    similarities = [s for _, s, _ in results]
    assert similarities == sorted(similarities, reverse=True)


def test_search_by_embedding(embedder: SnomedEmbedder) -> None:
    embedding = embedder.embedding_dictionary[SUBSTRUCTURE].tolist()
    ((sct_id, similarity, _),) = embedder.get_most_similar_concept_embedding(embedding)
    assert sct_id == SUBSTRUCTURE
    assert similarity == pytest.approx(1)


def test_concepts_are_not_repeated(snomed: Snomed, by_description: SnomedEmbedder) -> None:
    results = by_description.get_most_similar_concept("disorder one", n=len(snomed.concepts))
    ids = [sct_id for sct_id, _, _ in results]
    assert sorted(ids) == sorted(snomed.concepts)
    # The name is the description that matched, not the FSN.
    assert results[0][0] == DISORDER_1
    assert results[0][2] == "Disorder one"


def test_every_description_as_a_result(snomed: Snomed, by_description: SnomedEmbedder) -> None:
    total = len(by_description.embedding_dictionary)
    results = by_description.get_most_similar_concept("disorder one", n=total, unique=False)
    assert len(results) == total
    names = [name for sct_id, _, name in results if sct_id == DISORDER_1]
    assert sorted(names) == sorted(snomed.get_descriptions(DISORDER_1))


@pytest.mark.parametrize("name", ["embedder", "by_description"])
@pytest.mark.parametrize("unique", [True, False])
@pytest.mark.parametrize("n", [1, 3, 8, 50])
def test_many_texts_at_once(
    name: str, unique: bool, n: int, request: pytest.FixtureRequest
) -> None:
    embedder = request.getfixturevalue(name)
    texts = ["second disorder", "disorder one", "substructure", "procedure", "disorder one"]
    together = embedder.get_most_similar_concepts(texts, n, unique=unique)
    one_by_one = [embedder.get_most_similar_concept(text, n, unique=unique) for text in texts]
    for found, expected in zip(together, one_by_one, strict=True):
        assert [(i, text) for i, _, text in found] == [(i, text) for i, _, text in expected]
        assert [s for _, s, _ in found] == pytest.approx([s for _, s, _ in expected])
    embeddings = embedder.embedding_model.get_embeddings(texts)
    by_embedding = embedder.get_most_similar_concepts_embeddings(embeddings, n, unique=unique)
    assert by_embedding == together


def test_many_texts_are_embedded_in_one_call(snomed: Snomed, embedder: SnomedEmbedder) -> None:
    model = WordCountModel()
    given = SnomedEmbedder(snomed, model, embedding_dictionary=embedder.embedding_dictionary)
    given.get_most_similar_concepts(["disorder", "procedure", "body"])
    assert model.batches == [3]
    assert given.get_most_similar_concepts([]) == []


def test_given_names_and_text_ids(snomed: Snomed) -> None:
    given = {str(DISORDER_1): [1.0, 0.0], str(DISORDER_2): [0.0, 1.0]}
    embedder = SnomedEmbedder(snomed, WordCountModel(), {str(DISORDER_1): "My name"}, given)
    results = embedder.get_most_similar_concept_embedding([1, 0.1], n=2)
    assert [(i, name) for i, _, name in results] == [
        (DISORDER_1, "My name"),
        (DISORDER_2, "Second test disorder"),
    ]


@pytest.mark.parametrize("name", ["embedder", "by_description"])
@pytest.mark.parametrize("as_types", [True, False])
def test_kind_of_given_embeddings_is_detected(
    snomed: Snomed, name: str, as_types: bool, request: pytest.FixtureRequest
) -> None:
    original = request.getfixturevalue(name)
    given = {str(key): value for key, value in original.embedding_dictionary.items()}
    given = (
        {"embedding_types_dictionary": {"all": given}}
        if as_types
        else {"embedding_dictionary": given}
    )
    for option in (True, False):  # ignored
        embedder = SnomedEmbedder(
            snomed, WordCountModel(), dictionary_descriptions=option, index="numpy", **given
        )
        assert embedder.dictionary_descriptions == original.dictionary_descriptions
        assert list(embedder.embedding_dictionary) == list(original.embedding_dictionary)
        for term in ("disorder one", "substructure"):
            found = embedder.get_most_similar_concept(term, n=3)
            assert found == original.get_most_similar_concept(term, n=3)


def test_search_within_a_type(snomed: Snomed, embedder: SnomedEmbedder) -> None:
    all_embeddings = embedder.embedding_dictionary
    by_type = {
        "findings": {i: all_embeddings[i] for i in (DISORDER_1, DISORDER_2)},
        "body": {i: all_embeddings[i] for i in (STRUCTURE, SUBSTRUCTURE)},
    }
    typed = SnomedEmbedder(snomed, WordCountModel(), embedding_types_dictionary=by_type)
    assert typed.types == ["findings", "body"]
    assert typed.get_most_similar_concept("disorder one")[0][0] == DISORDER_1
    assert typed.get_most_similar_concept("disorder", 5, "body")[0][0] in (STRUCTURE, SUBSTRUCTURE)
    assert len(typed.get_most_similar_concept("disorder", 5, "body")) == 2
    with pytest.warns(UserWarning, match="Type 'other' is not available"):
        assert typed.get_most_similar_concept("disorder one", 1, "other")[0][0] == DISORDER_1
    many = typed.get_most_similar_concepts(["disorder", "procedure"], 5, "body")
    assert [len(found) for found in many] == [2, 2]


def test_semantic_type_and_hierarchy(embedder: SnomedEmbedder) -> None:
    assert embedder.identify_semantic_type("second disorder")[0] == "disorder"
    assert embedder.identify_semantic_type("substructure", n=1) == ["body structure"]
    assert embedder.identify_top_level_hierarchy("second disorder")[0] == FINDING
    assert embedder.identify_top_level_hierarchy("substructure", n=1) == [BODY]


# ------------------------------------------------------------ postcoordination


def test_reference_concept_needs_a_relationship(embedder: SnomedEmbedder) -> None:
    # Only DISORDER_1 and NESTED have a relationship other than is-a.
    found = embedder.identify_reference_concept("first disorder one", "disorder", n=2)
    assert found == [DISORDER_1, NESTED]


def test_reference_concept_warnings(embedder: SnomedEmbedder) -> None:
    with pytest.warns(UserWarning, match="Only 2 reference concepts"):
        assert len(embedder.identify_reference_concept("disorder", "disorder", n=5)) == 2
    with pytest.warns(UserWarning, match="No reference concept"):
        found = embedder.identify_reference_concept("substructure", "body structure", n=5)
    assert found == [SUBSTRUCTURE]


def test_target_concept(embedder: SnomedEmbedder) -> None:
    targets = embedder.identify_target_concept("first disorder one", DISORDER_1, FINDING_SITE, n=2)
    assert targets[0] == STRUCTURE


def test_target_concepts_follow_the_rules(
    embedder: SnomedEmbedder, rules: SnomedRulesFilter
) -> None:
    # "procedure" pulls the analogy towards procedures, which are not valid finding sites.
    term = "procedure procedure procedure procedure"
    unfiltered = embedder.identify_target_concept(
        term, DISORDER_1, FINDING_SITE, n=3, apply_filtering=False
    )
    assert TEST_PROCEDURE in unfiltered
    filtered = embedder.identify_target_concept(term, DISORDER_1, FINDING_SITE, n=3)
    assert sorted(filtered) == sorted([BODY, STRUCTURE, SUBSTRUCTURE])
    with pytest.warns(UserWarning, match="Only 3 values allowed"):
        assert len(embedder.identify_target_concept(term, DISORDER_1, FINDING_SITE, n=9)) == 3


def test_target_concept_when_no_value_is_allowed(snomed: Snomed, rules: SnomedRulesFilter) -> None:
    narrow = SnomedEmbedder(snomed, WordCountModel(), rules_filter=rules, index="numpy", search_k=1)
    with pytest.warns(UserWarning, match="do not follow the SNOMED CT concept model"):
        found = narrow.identify_target_concept("procedure " * 9, DISORDER_1, FINDING_SITE, n=1)
    assert found == [TEST_PROCEDURE]


def test_is_a_is_not_filtered(embedder: SnomedEmbedder) -> None:
    assert len(embedder.identify_target_concept("disorder", DISORDER_1, IS_A_ID, n=3)) == 3


def test_target_concept_without_the_relationship(embedder: SnomedEmbedder) -> None:
    with pytest.warns(UserWarning, match="Cannot find a value"):
        assert embedder.identify_target_concept("disorder", DISORDER_2, FINDING_SITE) == []


@pytest.mark.parametrize("name", ["embedder", "by_description"])
def test_postcoordinated_expression(name: str, request: pytest.FixtureRequest) -> None:
    embedder = request.getfixturevalue(name)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        result = embedder.get_postcoordinated_expression("first disorder one")
    assert result["clinical_term"] == "first disorder one"
    assert result["semantic_type"] == "disorder"
    assert [r["relation_id"] for r in result["relations"]] == [IS_A_ID, FINDING_SITE]
    site = result["relations"][1]
    assert site["relation_name"] == "Test finding site"
    assert site["target_concept_name"] == embedder.snomed.get_fsn(site["target_concept_id"])


def test_postcoordination_skips_relationships_without_embeddings(
    snomed: Snomed, embedder: SnomedEmbedder
) -> None:
    given = {k: v for k, v in embedder.embedding_dictionary.items() if k != STRUCTURE}
    partial = SnomedEmbedder(snomed, WordCountModel(), embedding_dictionary=given)
    with pytest.warns(UserWarning, match=f"relationship {FINDING_SITE}"):
        result = partial.get_postcoordinated_expression("first disorder one")
    assert [r["relation_id"] for r in result["relations"]] == [IS_A_ID]


def test_embeddings_of_unknown_concepts_are_not_used_as_references(snomed: Snomed) -> None:
    model = WordCountModel()
    given = {i: model.get_embedding("disorder one first") for i in (UNKNOWN, DISORDER_1)}
    embedder = SnomedEmbedder(snomed, model, embedding_dictionary=given)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert embedder.identify_semantic_type("disorder one") == ["disorder"]

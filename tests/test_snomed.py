"""Tests for Snomed, using the made-up release in tests/fixtures/mini_rf2.

Concept IDs below 10,000,000 are invented; the others are the real structural IDs.
"""

import shutil
import warnings
from pathlib import Path

import pytest

from snomedkit import Concept, ConceptNotFoundWarning, MissingDescriptionsWarning, Snomed
from snomedkit.constants import IS_A_ID, METADATA_ROOT, ROOT_CONCEPT

from .conftest import MINI_RF2

FINDING, BODY, PROCEDURE = 404684003, 123037004, 71388002
DISORDER_1, DISORDER_2, COMBINED, NESTED, RETIRED = 1000001, 1000002, 1000004, 1000005, 1000009
STRUCTURE, SUBSTRUCTURE, TEST_PROCEDURE = 2000001, 2000002, 3000001
FINDING_SITE, ATTRIBUTE = 363698007, 410662002
UNKNOWN = 999999999

TERMINOLOGY = next(MINI_RF2.glob("*/Snapshot/Terminology"))


def test_explicit_paths_match_from_release(snomed: Snomed) -> None:
    explicit = Snomed(
        con_path=next(TERMINOLOGY.glob("sct2_Concept_*")),
        rel_path=next(TERMINOLOGY.glob("sct2_Relationship_*")),
        desc_path=next(TERMINOLOGY.glob("sct2_Description_*")),
        def_path=next(TERMINOLOGY.glob("sct2_TextDefinition_*")),
    )
    assert explicit.concepts == snomed.concepts
    assert explicit.metadata == snomed.metadata


def test_files_only_positional_and_without_definitions(snomed: Snomed) -> None:
    # The call the original code used: plain string paths, in this order.
    loaded = Snomed(
        str(next(TERMINOLOGY.glob("sct2_Concept_*"))),
        str(next(TERMINOLOGY.glob("sct2_Relationship_*"))),
        str(next(TERMINOLOGY.glob("sct2_Description_*"))),
    )
    assert loaded.concepts.keys() == snomed.concepts.keys()
    assert loaded.metadata == snomed.metadata
    assert loaded.get_fsn(DISORDER_1) == "First test disorder"
    assert loaded.concepts[DISORDER_1].definition == ""


# ----------------------------------------------------------- concept attributes


def test_concept_attributes(snomed: Snomed) -> None:
    assert snomed.get_concept(DISORDER_1) == Concept(
        id=DISORDER_1,
        fsn="First test disorder",
        semantic_type="disorder",
        descriptions=["First test disorder", "Disorder one"],
        definition="A made-up disorder used in tests.",
        relations=[(IS_A_ID, FINDING), (FINDING_SITE, STRUCTURE)],
        parents=[FINDING],
        children=[COMBINED],
        active=True,
    )


def test_parents_are_in_file_order(snomed: Snomed) -> None:
    assert snomed.concepts[COMBINED].parents == [DISORDER_1, DISORDER_2]


def test_get_concept(snomed: Snomed) -> None:
    assert snomed.get_concept(DISORDER_1) is snomed.concepts[DISORDER_1]
    assert snomed.get_concept(FINDING_SITE) is snomed.metadata[FINDING_SITE]
    assert snomed.get_concept(UNKNOWN) is None


# --------------------------------------------------------------------- loading


def test_fsn_and_semantic_type(snomed: Snomed) -> None:
    assert snomed.get_fsn(DISORDER_1) == "First test disorder"
    assert snomed.get_semantic_type(DISORDER_1) == "disorder"
    assert snomed.get_semantic_type(STRUCTURE) == "body structure"


def test_fsn_with_parentheses_before_the_tag(snomed: Snomed) -> None:
    assert snomed.get_fsn(NESTED) == "Nested (detail) test disorder"
    assert snomed.get_semantic_type(NESTED) == "disorder"


def test_descriptions_include_fsn_and_synonyms(snomed: Snomed) -> None:
    assert snomed.get_descriptions(DISORDER_1) == ["First test disorder", "Disorder one"]


def test_terms_are_read_verbatim(snomed: Snomed) -> None:
    # With pandas' defaults, quotes broke rows and "NA" became NaN.
    assert '"Quoted" disorder' in snomed.get_descriptions(DISORDER_2)
    assert "NA" in snomed.get_descriptions(SUBSTRUCTURE)


def test_inactive_description_is_skipped(snomed: Snomed) -> None:
    assert "Old procedure name" not in snomed.get_descriptions(TEST_PROCEDURE)


def test_inactive_concept_is_skipped(snomed: Snomed) -> None:
    assert RETIRED not in snomed.concepts
    assert RETIRED not in snomed.get_descendants(FINDING)


def test_add_inactive_loads_inactive_content() -> None:
    full = Snomed.from_release(MINI_RF2, add_inactive=True)
    assert RETIRED in full.concepts
    assert "Old procedure name" in full.get_descriptions(TEST_PROCEDURE)
    assert (FINDING_SITE, SUBSTRUCTURE) in full.get_related_concepts(DISORDER_2)


def test_is_active(snomed: Snomed) -> None:
    full = Snomed.from_release(MINI_RF2, add_inactive=True)
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # a known inactive concept is not "not found"
        for loaded in (snomed, full):
            assert loaded.is_active(DISORDER_1)
            assert loaded.is_active(FINDING_SITE)  # metadata
            assert not loaded.is_active(RETIRED)
    assert full.concepts[DISORDER_1].active
    assert not full.concepts[RETIRED].active


def test_add_inactive_does_not_change_active_concepts(snomed: Snomed, tmp_path: Path) -> None:
    shutil.copytree(MINI_RF2, tmp_path, dirs_exist_ok=True)
    fsn, definition = 900000000000003001, 900000000000550004
    _append(
        tmp_path,
        "sct2_Description_*",
        f"1 | 20200101 | 0 | 0 | {DISORDER_1} | en | {fsn} | Old name (finding) | 0",
        f"2 | 20200101 | 0 | 0 | {RETIRED} | en | {fsn} | Older retired name (finding) | 0",
    )
    _append(
        tmp_path,
        "sct2_TextDefinition_*",
        f"3 | 20200101 | 0 | 0 | {DISORDER_1} | en | {definition} | Old definition. | 0",
    )
    _append(  # a retired is-a that would create a cycle
        tmp_path,
        "sct2_Relationship_*",
        f"4 | 20200101 | 0 | 0 | {DISORDER_1} | {NESTED} | 0 | {IS_A_ID} | 0 | 0",
    )
    full = Snomed.from_release(tmp_path, add_inactive=True)

    for sct_id in snomed.get_sct_concepts():
        expected, loaded = snomed.get_concept(sct_id), full.get_concept(sct_id)
        for name in ("fsn", "semantic_type", "definition", "parents"):
            assert getattr(loaded, name) == getattr(expected, name)
        assert [c for c in loaded.children if c != RETIRED] == expected.children
        assert (sct_id in full.metadata) == (sct_id in snomed.metadata)

    # The retired content is still there.
    assert "Old name" in full.get_descriptions(DISORDER_1)
    assert (IS_A_ID, NESTED) in full.get_related_concepts(DISORDER_1)
    assert full.get_fsn(RETIRED) == "Retired test disorder"


def test_inactive_concept_can_use_inactive_name_and_definition(tmp_path: Path) -> None:
    shutil.copytree(MINI_RF2, tmp_path, dirs_exist_ok=True)
    _append(tmp_path, "sct2_Concept_*", "1000010 | 20200101 | 0 | 0 | 0")
    _append(
        tmp_path,
        "sct2_Description_*",
        "1 | 20200101 | 0 | 0 | 1000010 | en | 900000000000003001 | Old name (finding) | 0",
    )
    _append(
        tmp_path,
        "sct2_TextDefinition_*",
        "2 | 20200101 | 0 | 0 | 1000010 | en | 900000000000550004 | Old definition. | 0",
    )
    full = Snomed.from_release(tmp_path, add_inactive=True)
    assert full.get_fsn(1000010) == "Old name"
    assert full.get_semantic_type(1000010) == "finding"
    assert full.concepts[1000010].definition == "Old definition."
    assert full.get_top_level_concept(1000010) is None


def test_text_definition(snomed: Snomed) -> None:
    assert snomed.concepts[DISORDER_1].definition == "A made-up disorder used in tests."
    assert snomed.concepts[DISORDER_2].definition == ""  # its definition is inactive


def test_metadata_is_split_from_concepts(snomed: Snomed) -> None:
    for sct_id in (METADATA_ROOT, ATTRIBUTE, IS_A_ID, FINDING_SITE):
        assert sct_id in snomed.metadata
        assert sct_id not in snomed.concepts
    assert ROOT_CONCEPT in snomed.concepts
    assert snomed.get_fsn(FINDING_SITE) == "Test finding site"
    assert snomed.get_semantic_type(FINDING_SITE) == "attribute"


def test_get_sct_concepts(snomed: Snomed) -> None:
    concepts = snomed.get_sct_concepts(metadata=False)
    metadata = snomed.get_sct_concepts(concepts=False)
    assert DISORDER_1 in concepts and FINDING_SITE not in concepts
    assert FINDING_SITE in metadata and DISORDER_1 not in metadata
    assert sorted(snomed.get_sct_concepts()) == sorted(concepts + metadata)
    assert snomed.get_sct_concepts(concepts=False, metadata=False) == []


# --------------------------------------------------------------- relationships


def test_related_concepts(snomed: Snomed) -> None:
    assert snomed.get_related_concepts(DISORDER_1) == [
        (IS_A_ID, FINDING),
        (FINDING_SITE, STRUCTURE),
    ]
    assert snomed.get_related_concepts(DISORDER_1, filter_rels=[FINDING_SITE]) == [
        (FINDING_SITE, STRUCTURE)
    ]


def test_inactive_relationship_is_skipped(snomed: Snomed) -> None:
    assert snomed.get_related_concepts(DISORDER_2, filter_rels=[FINDING_SITE]) == []


# ------------------------------------------------------------------- hierarchy


def test_top_level_concept(snomed: Snomed) -> None:
    assert snomed.get_top_level_concept(NESTED) == FINDING
    assert snomed.get_top_level_concept(SUBSTRUCTURE) == BODY
    assert snomed.get_top_level_concept(FINDING) == FINDING
    assert snomed.get_top_level_concept(ROOT_CONCEPT) == ROOT_CONCEPT
    assert snomed.get_top_level_concept(FINDING_SITE) == METADATA_ROOT


def test_top_concept_list_follows_all_parents(snomed: Snomed) -> None:
    top = {DISORDER_1, DISORDER_2, BODY}
    assert snomed.get_top_concept_list(NESTED, top) == [DISORDER_1, DISORDER_2]
    assert snomed.get_top_concept_list(DISORDER_1, top) == [DISORDER_1]
    assert snomed.get_top_concept_list(SUBSTRUCTURE, [BODY]) == [BODY]
    assert snomed.get_top_concept_list(TEST_PROCEDURE, top) == []


def test_top_concept_list_never_returns_roots(snomed: Snomed) -> None:
    assert snomed.get_top_concept_list(ROOT_CONCEPT, [ROOT_CONCEPT]) == []
    assert snomed.get_top_concept_list(DISORDER_1, [ROOT_CONCEPT]) == []
    assert snomed.get_top_concept_list(FINDING_SITE, [METADATA_ROOT, ATTRIBUTE]) == [ATTRIBUTE]


def test_depth(snomed: Snomed) -> None:
    assert snomed.get_depth(ROOT_CONCEPT) == 1
    assert snomed.get_depth(FINDING) == 2
    assert snomed.get_depth(COMBINED) == 4
    assert snomed.get_depth(NESTED) == 5
    assert snomed.get_depth(FINDING_SITE) == 4
    assert snomed.get_depth(UNKNOWN) == -1


def test_ancestors(snomed: Snomed) -> None:
    assert snomed.get_ancestors(NESTED) == sorted(
        [ROOT_CONCEPT, FINDING, DISORDER_1, DISORDER_2, COMBINED]
    )
    assert NESTED in snomed.get_ancestors(NESTED, include_self=True)


def test_descendants(snomed: Snomed) -> None:
    assert snomed.get_descendants(DISORDER_1) == [COMBINED, NESTED]
    assert snomed.get_descendants(DISORDER_1, include_self=True) == [DISORDER_1, COMBINED, NESTED]
    assert snomed.get_descendants(NESTED) == []


def test_get_children_of_includes_the_concept_itself(snomed: Snomed) -> None:
    assert snomed.get_children_of(DISORDER_2) == [DISORDER_2, COMBINED, NESTED]


def test_leaf(snomed: Snomed) -> None:
    assert snomed.is_leaf_concept(NESTED)
    assert not snomed.is_leaf_concept(COMBINED)


def test_is_child_of_and_is_parent_of(snomed: Snomed) -> None:
    assert snomed.is_child_of(NESTED, DISORDER_2)  # through the second parent of COMBINED
    assert snomed.is_child_of(NESTED, ROOT_CONCEPT)
    assert not snomed.is_child_of(DISORDER_1, NESTED)
    assert not snomed.is_child_of(NESTED, NESTED)
    assert not snomed.is_child_of(UNKNOWN, ROOT_CONCEPT)
    assert snomed.is_parent_of(FINDING, NESTED)
    assert not snomed.is_parent_of(BODY, NESTED)


def test_path_between_concepts(snomed: Snomed) -> None:
    assert snomed.path_between_concepts(DISORDER_1, DISORDER_1) == [DISORDER_1]
    assert snomed.path_between_concepts(NESTED, DISORDER_2) == [NESTED, COMBINED, DISORDER_2]
    assert snomed.path_between_concepts(DISORDER_1, STRUCTURE) == [
        DISORDER_1,
        FINDING,
        ROOT_CONCEPT,
        BODY,
        STRUCTURE,
    ]


def test_path_is_none_for_metadata(snomed: Snomed) -> None:
    with pytest.warns(ConceptNotFoundWarning):
        assert snomed.path_between_concepts(DISORDER_1, FINDING_SITE) is None


# --------------------------------------------------------------- unusual data


def _append(folder: Path, pattern: str, *rows: str) -> None:
    with open(next(folder.rglob(pattern)), "a", encoding="utf-8", newline="") as f:
        f.writelines(row.replace(" | ", "\t") + "\r\n" for row in rows)


def test_concept_outside_the_hierarchy_and_without_tag(tmp_path: Path) -> None:
    shutil.copytree(MINI_RF2, tmp_path, dirs_exist_ok=True)
    _append(tmp_path, "sct2_Concept_*", "1000010 | 20260101 | 1 | 0 | 0")
    _append(
        tmp_path,
        "sct2_Description_*",
        "1 | 20260101 | 1 | 0 | 1000010 | en | 900000000000003001 | Loose concept | 0",
    )
    loaded = Snomed.from_release(tmp_path)
    assert loaded.get_fsn(1000010) == "Loose concept"
    assert loaded.get_semantic_type(1000010) == ""
    assert loaded.get_top_level_concept(1000010) is None
    assert loaded.get_depth(1000010) == -1
    assert loaded.path_between_concepts(1000010, DISORDER_1) is None


def test_depth_with_routes_of_different_length(tmp_path: Path) -> None:
    # NESTED also becomes a direct child of FINDING: root > FINDING > NESTED.
    shutil.copytree(MINI_RF2, tmp_path, dirs_exist_ok=True)
    _append(
        tmp_path,
        "sct2_Relationship_*",
        f"1 | 20260101 | 1 | 0 | {NESTED} | {FINDING} | 0 | {IS_A_ID} | 0 | 0",
    )
    loaded = Snomed.from_release(tmp_path)
    assert loaded.get_depth(NESTED) == 3
    assert loaded.get_depth(NESTED, mode="min") == 3
    assert loaded.get_depth(NESTED, mode="max") == 5
    assert loaded.get_depth(ROOT_CONCEPT, mode="max") == 1


def test_depth_rejects_unknown_mode(snomed: Snomed) -> None:
    with pytest.raises(ValueError, match="'min' or 'max'"):
        snomed.get_depth(NESTED, mode="mean")


def test_cyclic_hierarchy_does_not_hang(tmp_path: Path) -> None:
    shutil.copytree(MINI_RF2, tmp_path, dirs_exist_ok=True)
    _append(
        tmp_path,
        "sct2_Concept_*",
        "1000011 | 20260101 | 1 | 0 | 0",
        "1000012 | 20260101 | 1 | 0 | 0",
    )
    _append(
        tmp_path,
        "sct2_Relationship_*",
        f"1 | 20260101 | 1 | 0 | 1000011 | 1000012 | 0 | {IS_A_ID} | 0 | 0",
        f"2 | 20260101 | 1 | 0 | 1000012 | 1000011 | 0 | {IS_A_ID} | 0 | 0",
    )
    with pytest.warns(MissingDescriptionsWarning, match="2 concepts"):
        loaded = Snomed.from_release(tmp_path)
    assert loaded.get_top_level_concept(1000011) is None
    assert loaded.get_depth(1000011) == -1
    assert loaded.get_depth(1000011, mode="max") == -1
    assert loaded.get_ancestors(1000011) == [1000012]
    assert loaded.get_descendants(1000011) == [1000012]
    assert not loaded.is_child_of(1000011, ROOT_CONCEPT)


# ------------------------------------------------------------ unknown concepts


@pytest.mark.parametrize(
    ("method", "expected"),
    [
        ("get_fsn", ""),
        ("get_descriptions", []),
        ("get_semantic_type", ""),
        ("get_related_concepts", []),
        ("get_top_level_concept", None),
        ("get_ancestors", []),
        ("get_descendants", []),
        ("get_children_of", []),
        ("is_leaf_concept", False),
        ("is_active", False),
    ],
)
def test_unknown_concept_warns(snomed: Snomed, method: str, expected: object) -> None:
    with pytest.warns(ConceptNotFoundWarning, match=str(UNKNOWN)):
        assert getattr(snomed, method)(UNKNOWN) == expected


def test_unknown_concept_in_top_concept_list_warns(snomed: Snomed) -> None:
    with pytest.warns(ConceptNotFoundWarning):
        assert snomed.get_top_concept_list(UNKNOWN, [FINDING]) == []


def test_warning_points_at_the_caller(snomed: Snomed) -> None:
    with pytest.warns(ConceptNotFoundWarning) as record:
        snomed.get_fsn(UNKNOWN)
    assert record[0].filename == __file__

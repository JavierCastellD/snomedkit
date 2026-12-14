"""Tests for SnomedRulesFilter, using the made-up rules in tests/fixtures/mini_rf2."""

import warnings
from pathlib import Path

import pytest

from snomedkit import ConceptNotFoundWarning, Snomed, SnomedRulesFilter

from .conftest import MINI_EXTENSION, MINI_RF2, zip_folder

FINDING, BODY, PROCEDURE = 404684003, 123037004, 71388002
DISORDER_1, DISORDER_2, NESTED = 1000001, 1000002, 1000005
STRUCTURE, SUBSTRUCTURE, TEST_PROCEDURE = 2000001, 2000002, 3000001
UNKNOWN = 999999999

FINDING_SITE = 363698007  # finding -> << body structure
BELOW_ONLY = 4000001  # DISORDER_1 -> < STRUCTURE
COUNT = 4000002  # procedure -> a number
EXACTLY = 4000003  # finding -> STRUCTURE itself
TWO_DOMAINS = 4000004  # finding or procedure -> << body structure or << procedure
BY_CONTENT = 4000005  # precoordinated: << body structure; postcoordinated: also << procedure
WITHDRAWN = 4000006  # inactive rule

HEADER = "active\treferencedComponentId\trangeConstraint\tattributeRule\tcontentTypeId\n"


@pytest.fixture(scope="module")
def rules(snomed: Snomed) -> SnomedRulesFilter:
    return SnomedRulesFilter.from_release(snomed, MINI_RF2)


def test_file_folder_and_zip_give_the_same_rules(
    snomed: Snomed, rules: SnomedRulesFilter, tmp_path: Path
) -> None:
    path = next(MINI_RF2.rglob("der2_ssccRefset_MRCMAttributeRange*"))
    assert SnomedRulesFilter(snomed, str(path)).rules == rules.rules
    zipped = zip_folder(MINI_RF2, tmp_path / "release.zip")
    assert SnomedRulesFilter.from_release(snomed, zipped).rules == rules.rules


def test_possible_relations(rules: SnomedRulesFilter) -> None:
    for_findings = [FINDING_SITE, EXACTLY, TWO_DOMAINS, BY_CONTENT]
    assert rules.get_possible_relations(DISORDER_2) == sorted(for_findings)
    assert rules.get_possible_relations(FINDING) == sorted(for_findings)
    assert rules.get_possible_relations(TEST_PROCEDURE) == [COUNT, TWO_DOMAINS, BY_CONTENT]
    assert rules.get_possible_relations(STRUCTURE) == []


def test_narrower_domains_add_to_the_wider_ones(rules: SnomedRulesFilter) -> None:
    # NESTED is below DISORDER_1, which has its own rule, and below FINDING.
    assert rules.get_possible_relations(NESTED) == sorted(
        [FINDING_SITE, BELOW_ONLY, EXACTLY, TWO_DOMAINS, BY_CONTENT]
    )


def test_relations_between_two_concepts(rules: SnomedRulesFilter) -> None:
    assert rules.get_relations(DISORDER_2, STRUCTURE) == sorted(
        [FINDING_SITE, EXACTLY, TWO_DOMAINS, BY_CONTENT]
    )
    assert rules.get_relations(DISORDER_2, TEST_PROCEDURE) == [TWO_DOMAINS, BY_CONTENT]
    assert rules.get_relations(DISORDER_2, DISORDER_1) == []
    assert rules.get_relations(STRUCTURE, DISORDER_1) == []


def test_ranges(rules: SnomedRulesFilter) -> None:
    assert rules.get_ranges(DISORDER_2, FINDING_SITE) == [BODY]
    assert rules.get_ranges(DISORDER_2, TWO_DOMAINS) == sorted([BODY, PROCEDURE])
    assert rules.get_ranges(STRUCTURE, FINDING_SITE) == []
    assert rules.get_ranges(DISORDER_2, UNKNOWN) == []


def test_concept_and_descendants(rules: SnomedRulesFilter) -> None:
    for value in (BODY, STRUCTURE, SUBSTRUCTURE):
        assert rules.is_in_valid_range(DISORDER_2, FINDING_SITE, value)
    assert not rules.is_in_valid_range(DISORDER_2, FINDING_SITE, TEST_PROCEDURE)
    assert not rules.is_in_valid_range(TEST_PROCEDURE, FINDING_SITE, STRUCTURE)


def test_descendants_only(rules: SnomedRulesFilter) -> None:
    assert rules.is_in_valid_range(DISORDER_1, BELOW_ONLY, SUBSTRUCTURE)
    assert not rules.is_in_valid_range(DISORDER_1, BELOW_ONLY, STRUCTURE)


def test_exact_concept_only(rules: SnomedRulesFilter) -> None:
    assert rules.is_in_valid_range(DISORDER_1, EXACTLY, STRUCTURE)
    assert not rules.is_in_valid_range(DISORDER_1, EXACTLY, SUBSTRUCTURE)


def test_numeric_range_has_no_concepts(rules: SnomedRulesFilter) -> None:
    assert COUNT in rules.get_possible_relations(TEST_PROCEDURE)
    assert rules.get_ranges(TEST_PROCEDURE, COUNT) == []
    assert not rules.is_in_valid_range(TEST_PROCEDURE, COUNT, STRUCTURE)


def test_inactive_rules_are_ignored(rules: SnomedRulesFilter) -> None:
    assert WITHDRAWN not in {rule.relation_id for rule in rules.rules}


def test_content(snomed: Snomed, rules: SnomedRulesFilter) -> None:
    pre = SnomedRulesFilter.from_release(snomed, MINI_RF2, content="precoordinated")
    post = SnomedRulesFilter.from_release(snomed, MINI_RF2, content="postcoordinated")
    assert pre.get_ranges(DISORDER_1, BY_CONTENT) == [BODY]
    assert post.get_ranges(DISORDER_1, BY_CONTENT) == sorted([BODY, PROCEDURE])
    assert rules.get_ranges(DISORDER_1, BY_CONTENT) == sorted([BODY, PROCEDURE])
    for loaded in (pre, post):  # rules for all content are always included
        assert FINDING_SITE in loaded.get_possible_relations(DISORDER_1)
    with pytest.raises(ValueError, match="content must be"):
        SnomedRulesFilter.from_release(snomed, MINI_RF2, content="other")


def test_release_relationships_follow_the_rules(snomed: Snomed, rules: SnomedRulesFilter) -> None:
    for sct_id in (DISORDER_1, NESTED):
        for rel_id, value in snomed.get_related_concepts(sct_id, filter_rels=[FINDING_SITE]):
            assert rules.is_in_valid_range(sct_id, rel_id, value)


def test_unknown_concepts_warn(rules: SnomedRulesFilter) -> None:
    calls = [
        lambda: rules.get_possible_relations(UNKNOWN),
        lambda: rules.get_relations(DISORDER_1, UNKNOWN),
        lambda: rules.get_ranges(UNKNOWN, FINDING_SITE),
        lambda: rules.is_in_valid_range(UNKNOWN, FINDING_SITE, STRUCTURE),
        lambda: rules.is_in_valid_range(DISORDER_1, FINDING_SITE, UNKNOWN),
    ]
    for call in calls:
        with pytest.warns(ConceptNotFoundWarning, match=str(UNKNOWN)):
            assert not call()


def test_known_concept_without_rules_does_not_warn(rules: SnomedRulesFilter) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        assert rules.get_relations(STRUCTURE, DISORDER_1) == []


def test_unsupported_rule_is_skipped_with_a_warning(snomed: Snomed, tmp_path: Path) -> None:
    path = tmp_path / "rules.txt"
    path.write_text(
        HEADER
        + f"1\t{FINDING_SITE}\t<< {BODY} MINUS << {STRUCTURE}\t<< {FINDING}: x\t723596005\n"
        + f"1\t{EXACTLY}\t{STRUCTURE}\t<< {FINDING}: x\t723596005\n",
        encoding="utf-8",
    )
    with pytest.warns(UserWarning, match=f"Skipped a rule for relationship {FINDING_SITE}"):
        loaded = SnomedRulesFilter(snomed, path)
    assert [rule.relation_id for rule in loaded.rules] == [EXACTLY]


def test_release_without_rules(snomed: Snomed) -> None:
    with pytest.raises(FileNotFoundError, match="No MRCM attribute range file"):
        SnomedRulesFilter.from_release(snomed, MINI_EXTENSION)

"""Tests for Snomed.from_release: zips, extensions, languages and version checks."""

import shutil
import warnings
from pathlib import Path

import pytest

from snomedkit import MissingDescriptionsWarning, ReleaseMismatchWarning, Snomed

from .conftest import MINI_EXTENSION, MINI_RF2, zip_folder

DISORDER_1, DISORDER_2, COMBINED, NESTED = 1000001, 1000002, 1000004, 1000005
FINDING = 404684003


def _load_spanish(release: Path = MINI_RF2, extension: Path = MINI_EXTENSION) -> Snomed:
    with pytest.warns(MissingDescriptionsWarning, match="1 concepts have no description"):
        return Snomed.from_release(release, extension=extension)


def test_zip_and_folder_give_the_same_result(snomed: Snomed, tmp_path: Path) -> None:
    from_zip = Snomed.from_release(zip_folder(MINI_RF2, tmp_path / "release.zip"))
    assert from_zip.concepts == snomed.concepts
    assert from_zip.metadata == snomed.metadata


def test_international_release_loads_without_warnings() -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        Snomed.from_release(MINI_RF2)


def test_extension_provides_the_terms() -> None:
    spanish = _load_spanish()
    assert spanish.get_fsn(DISORDER_1) == "Primer trastorno de prueba"
    assert spanish.get_semantic_type(DISORDER_1) == "trastorno"
    assert spanish.get_descriptions(DISORDER_1) == ["Primer trastorno de prueba", "Trastorno uno"]
    assert spanish.concepts[DISORDER_1].definition == "Un trastorno inventado para las pruebas."


def test_extension_keeps_international_structure(snomed: Snomed) -> None:
    spanish = _load_spanish()
    assert spanish.concepts.keys() == snomed.concepts.keys()
    assert spanish.metadata.keys() == snomed.metadata.keys()
    for sct_id, concept in snomed.concepts.items():
        assert spanish.concepts[sct_id].relations == concept.relations


def test_concept_without_terms_is_kept_in_the_hierarchy() -> None:
    # The extension has no terms for DISORDER_2. Before, it disappeared and its child lost
    # that parent.
    spanish = _load_spanish()
    assert DISORDER_2 in spanish.concepts
    assert spanish.get_fsn(DISORDER_2) == ""
    assert spanish.get_semantic_type(DISORDER_2) == ""
    assert spanish.get_descriptions(DISORDER_2) == []
    assert spanish.is_child_of(NESTED, DISORDER_2)
    assert spanish.get_ancestors(DISORDER_2) == [138875005, FINDING]


def test_extension_from_zips(tmp_path: Path) -> None:
    spanish = _load_spanish(
        zip_folder(MINI_RF2, tmp_path / "international.zip"),
        zip_folder(MINI_EXTENSION, tmp_path / "spanish.zip"),
    )
    assert spanish.get_fsn(DISORDER_1) == "Primer trastorno de prueba"


def test_release_mismatch_warns(tmp_path: Path) -> None:
    newer = tmp_path / "international"
    shutil.copytree(MINI_RF2, newer)
    for path in newer.rglob("*_20260101.txt"):
        path.rename(path.with_name(path.name.replace("20260101", "20260401")))
    with (
        pytest.warns(ReleaseMismatchWarning, match="built on .* 20260101.* from 20260401"),
        pytest.warns(MissingDescriptionsWarning),
    ):
        Snomed.from_release(newer, extension=MINI_EXTENSION)


def test_language_choice(tmp_path: Path) -> None:
    both = tmp_path / "both"
    shutil.copytree(MINI_RF2, both)
    terminology = next(both.rglob("Terminology"))
    for path in next(MINI_EXTENSION.glob("*")).rglob("sct2_*Snapshot-es_*"):
        shutil.copy(path, terminology / path.name)

    with pytest.raises(ValueError, match="several languages"):
        Snomed.from_release(both)
    assert Snomed.from_release(both, language="en").get_fsn(DISORDER_1) == "First test disorder"
    with pytest.warns(MissingDescriptionsWarning):
        spanish = Snomed.from_release(both, language="es")
    assert spanish.get_fsn(DISORDER_1) == "Primer trastorno de prueba"


def test_release_without_concepts(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="No relationships file"):
        Snomed.from_release(MINI_EXTENSION)


def test_extension_without_descriptions(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="No descriptions file"):
        Snomed.from_release(MINI_RF2, extension=tmp_path)

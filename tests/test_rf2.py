import shutil
from pathlib import Path

import pytest

from snomedkit._rf2 import ZipMember, extension_base_version, find_release_files, read_columns

from .conftest import MINI_EXTENSION, MINI_RF2, zip_folder


def test_find_release_files_in_folder() -> None:
    files = find_release_files(MINI_RF2)
    assert Path(files.concepts).name == "sct2_Concept_Snapshot_INT_20260101.txt"
    assert Path(files.descriptions).name == "sct2_Description_Snapshot-en_INT_20260101.txt"
    assert Path(files.relationships).name == "sct2_Relationship_Snapshot_INT_20260101.txt"
    assert files.text_definitions is not None
    assert files.mrcm_attribute_range is not None
    assert files.version == "20260101"


def test_find_release_files_in_zip(tmp_path: Path) -> None:
    files = find_release_files(zip_folder(MINI_RF2, tmp_path / "release.zip"))
    assert isinstance(files.concepts, ZipMember)
    assert files.concepts.filename == "sct2_Concept_Snapshot_INT_20260101.txt"
    assert files.version == "20260101"


def test_national_file_names() -> None:
    files = find_release_files(MINI_EXTENSION)
    assert Path(files.descriptions).name.startswith("sct2_Description_TestExtensionSnapshot-es")
    assert Path(files.concepts).name.startswith("sct2_Concept_TestExtensionSnapshot")
    assert files.relationships is None
    assert files.module_dependency is not None


def test_only_requested_kinds() -> None:
    files = find_release_files(MINI_RF2, kinds=["concepts"])
    assert files.concepts is not None
    assert files.descriptions is None


def test_similar_file_names_are_not_confused(tmp_path: Path) -> None:
    shutil.copytree(MINI_RF2, tmp_path, dirs_exist_ok=True)
    terminology = next(tmp_path.rglob("Terminology"))
    for name in [
        "sct2_StatedRelationship_Snapshot_INT_20260101.txt",
        "sct2_RelationshipConcreteValues_Snapshot_INT_20260101.txt",
        "sct2_Concept_Full_INT_20260101.txt",
        "._sct2_Concept_Snapshot_INT_20260101.txt",  # macOS metadata file
    ]:
        (terminology / name).write_text("id\n", encoding="utf-8")
    files = find_release_files(tmp_path)
    assert Path(files.relationships).name == "sct2_Relationship_Snapshot_INT_20260101.txt"
    assert Path(files.concepts).name == "sct2_Concept_Snapshot_INT_20260101.txt"


def _add_spanish(folder: Path) -> None:
    for kind in ("Description", "TextDefinition"):
        english = next(folder.rglob(f"sct2_{kind}_Snapshot-en_*"))
        shutil.copy(english, english.with_name(f"sct2_{kind}_Snapshot-es_INT_20260101.txt"))


def test_several_languages_need_a_choice(tmp_path: Path) -> None:
    shutil.copytree(MINI_RF2, tmp_path, dirs_exist_ok=True)
    _add_spanish(tmp_path)
    with pytest.raises(ValueError, match=r"several languages \(en, es\)"):
        find_release_files(tmp_path)

    files = find_release_files(tmp_path, language="es")
    assert "Snapshot-es_" in Path(files.descriptions).name
    assert "Snapshot-es_" in Path(files.text_definitions).name


def test_unknown_language(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="No 'fr' descriptions.*Available languages: en"):
        find_release_files(MINI_RF2, language="fr")


def test_duplicate_files(tmp_path: Path) -> None:
    shutil.copytree(MINI_RF2, tmp_path / "a")
    shutil.copytree(MINI_RF2, tmp_path / "b")
    with pytest.raises(ValueError, match="Found several concepts files"):
        find_release_files(tmp_path, kinds=["concepts"])


def test_missing_release() -> None:
    with pytest.raises(FileNotFoundError, match="Release not found"):
        find_release_files(MINI_RF2 / "does-not-exist")


def test_release_must_be_folder_or_zip(tmp_path: Path) -> None:
    path = tmp_path / "release.txt"
    path.write_text("not a zip", encoding="utf-8")
    with pytest.raises(ValueError, match="neither a folder nor a .zip"):
        find_release_files(path)


def test_extension_base_version() -> None:
    # Latest active dependency on the core module; inactive rows and other modules are ignored.
    files = find_release_files(MINI_EXTENSION, kinds=["module_dependency"])
    assert extension_base_version(files.module_dependency) == "20260101"


def test_read_columns_selects_by_name(tmp_path: Path) -> None:
    path = tmp_path / "file.txt"
    path.write_text('a\tb\tc\r\n1\t"x\t3\r\n4\tNA\t6\r\n', encoding="utf-8")
    assert list(read_columns(path, ["c", "b"])) == [("3", '"x'), ("6", "NA")]


def test_read_columns_active_only(tmp_path: Path) -> None:
    path = tmp_path / "file.txt"
    path.write_text("id\tactive\tterm\n1\t1\ta\n2\t0\tb\n\n3\t1\tc\n", encoding="utf-8")
    assert list(read_columns(path, ["term"], active_only=True)) == [("a",), ("c",)]
    assert list(read_columns(path, ["id"])) == [("1",), ("2",), ("3",)]


def test_read_columns_keeps_unusual_characters(tmp_path: Path) -> None:
    # Only a newline ends a row, and a trailing empty column is kept.
    path = tmp_path / "file.txt"
    path.write_bytes("id\tterm\tnote\r\n1\tx\u2028y\x0bz\t\r\n".encode())
    assert list(read_columns(path, ["term", "note"])) == [("x\u2028y\x0bz", "")]


def test_read_columns_from_zip(tmp_path: Path) -> None:
    files = find_release_files(zip_folder(MINI_RF2, tmp_path / "release.zip"))
    rows = list(read_columns(files.concepts, ["id", "active"]))
    assert ("138875005", "1") in rows


def test_read_columns_missing_column(tmp_path: Path) -> None:
    path = tmp_path / "file.txt"
    path.write_text("a\tb\n1\t2\n", encoding="utf-8")
    with pytest.raises(ValueError, match=r"missing the column\(s\) \['term'\]"):
        list(read_columns(path, ["a", "term"]))


def test_read_columns_empty_file(tmp_path: Path) -> None:
    path = tmp_path / "file.txt"
    path.write_text("", encoding="utf-8")
    with pytest.raises(ValueError, match="empty"):
        list(read_columns(path, ["a"]))

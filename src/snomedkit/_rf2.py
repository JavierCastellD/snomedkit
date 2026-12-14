"""Finding and reading RF2 release files, from a folder or straight from a .zip.

RF2 files are UTF-8, tab-separated text files with a header row and no quoting or escaping, so
splitting each line on tabs is enough (and much faster than the ``csv`` module). Terms that
contain quotes, or that look like missing values (``NA``, ``null``), are kept as written.
"""

from __future__ import annotations

import io
import os
import re
import zipfile
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from operator import itemgetter
from pathlib import Path
from typing import TextIO

from .constants import INTERNATIONAL_CORE_MODULE

StrPath = str | os.PathLike[str]


@dataclass(frozen=True)
class ZipMember:
    """A file inside a .zip archive."""

    zip_path: Path
    name: str

    @property
    def filename(self) -> str:
        return self.name.rsplit("/", 1)[-1]

    def __str__(self) -> str:
        return f"{self.zip_path}::{self.name}"


#: A file on disk or a file inside a .zip.
RF2Source = StrPath | ZipMember


@contextmanager
def _open_text(source: RF2Source) -> Iterator[TextIO]:
    # Only "\n" ends a row, so any other line-breaking character stays inside its term.
    if isinstance(source, ZipMember):
        with zipfile.ZipFile(source.zip_path) as archive, archive.open(source.name) as raw:
            buffered = io.BufferedReader(raw, buffer_size=1 << 20)
            yield io.TextIOWrapper(buffered, encoding="utf-8-sig", newline="\n")
    else:
        with open(source, encoding="utf-8-sig", newline="\n") as f:
            yield f


def read_columns(
    source: RF2Source, columns: Sequence[str], active_only: bool = False
) -> Iterator[tuple[str, ...]]:
    """Yield the values of ``columns`` (as strings) for every data row of an RF2 file.

    With ``active_only``, rows whose ``active`` column is not ``1`` are skipped. Large releases
    have millions of inactive rows, so skipping them here is much faster than in the caller.

    Raises:
        ValueError: if the file has no header or lacks one of the requested columns.
    """
    with _open_text(source) as f:
        header_line = next(f, None)
        if header_line is None:
            raise ValueError(f"{source} is empty: expected an RF2 file with a header row.")
        header = header_line.rstrip("\r\n").split("\t")
        needed = [*columns, "active"] if active_only else columns
        missing = [c for c in needed if c not in header]
        if missing:
            raise ValueError(
                f"{source} is missing the column(s) {missing}. Is it the right RF2 file?"
            )
        indices = [header.index(c) for c in columns]
        # itemgetter is the fastest way to pick columns, but returns no tuple for a single one.
        pick = itemgetter(*indices) if len(indices) > 1 else lambda row: (row[indices[0]],)
        active = header.index("active") if active_only else None
        for line in f:
            row = line.rstrip("\r\n").split("\t")
            if row == [""] or (active is not None and row[active] != "1"):
                continue
            yield pick(row)


# File name patterns. ``\w*`` allows national names such as
# "sct2_Description_SpanishExtensionSnapshot-es_INT_20260210.txt".
_PATTERNS = {
    "concepts": re.compile(r"^sct2_Concept_\w*Snapshot_"),
    "relationships": re.compile(r"^sct2_Relationship_\w*Snapshot_"),
    "descriptions": re.compile(
        r"^sct2_Description_\w*Snapshot-(?P<lang>[A-Za-z]+(?:-[A-Za-z]+)?)_"
    ),
    "text_definitions": re.compile(
        r"^sct2_TextDefinition_\w*Snapshot-(?P<lang>[A-Za-z]+(?:-[A-Za-z]+)?)_"
    ),
    "mrcm_attribute_range": re.compile(r"^der2_ssccRefset_MRCMAttributeRange\w*Snapshot"),
    "module_dependency": re.compile(r"^der2_ssRefset_ModuleDependency\w*Snapshot"),
}
_LANGUAGE_KINDS = ("descriptions", "text_definitions")
_VERSION = re.compile(r"_(\d{8})\.txt$")


@dataclass(frozen=True)
class ReleaseFiles:
    """The Snapshot files found in a release. A file type that is absent (or not looked for)
    is ``None``."""

    concepts: RF2Source | None = None
    relationships: RF2Source | None = None
    descriptions: RF2Source | None = None
    text_definitions: RF2Source | None = None
    mrcm_attribute_range: RF2Source | None = None
    module_dependency: RF2Source | None = None

    @property
    def version(self) -> str | None:
        """Release date (``YYYYMMDD``) taken from the concepts file name, if known."""
        if self.concepts is None:
            return None
        match = _VERSION.search(_filename(self.concepts))
        return match.group(1) if match else None


def _filename(source: RF2Source) -> str:
    return source.filename if isinstance(source, ZipMember) else Path(source).name


def _list_files(release: StrPath) -> list[RF2Source]:
    path = Path(release)
    if path.is_dir():
        return [p for p in path.rglob("*") if p.is_file()]
    if path.is_file() and zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as archive:
            return [ZipMember(path, n) for n in archive.namelist() if not n.endswith("/")]
    if path.exists():
        raise ValueError(f"{path} is neither a folder nor a .zip file.")
    raise FileNotFoundError(f"Release not found: {path}")


def find_release_files(
    release: StrPath,
    kinds: Iterable[str] = tuple(_PATTERNS),
    language: str | None = None,
) -> ReleaseFiles:
    """Find the Snapshot files of an RF2 release (a folder, searched recursively, or a .zip).

    Parameters:
        release: The release folder or .zip file.
        kinds: Which file types to look for (field names of :class:`ReleaseFiles`).
        language: Language code of the descriptions and text definitions to use (e.g. ``"es"``).
            Only needed when the release has several.

    Raises:
        FileNotFoundError: if ``release`` does not exist, or has no descriptions in ``language``.
        ValueError: if a file type matches several files and ``language`` does not settle it.
    """
    files = _list_files(release)
    kinds = tuple(kinds)
    found: dict[str, RF2Source] = {}

    # Descriptions decide the language, so look at them first.
    ordered = sorted(kinds, key=lambda k: k != "descriptions")
    for kind in ordered:
        pattern = _PATTERNS[kind]
        matches = [(f, pattern.match(_filename(f))) for f in files]
        candidates = [(f, m) for f, m in matches if m is not None]
        if kind in _LANGUAGE_KINDS and candidates:
            available = sorted({m.group("lang") for _, m in candidates})
            if language is not None:
                candidates = [(f, m) for f, m in candidates if m.group("lang") == language]
                if not candidates and kind == "descriptions":
                    raise FileNotFoundError(
                        f"No {language!r} descriptions in {release}. "
                        f"Available languages: {', '.join(available)}."
                    )
            elif len(available) > 1:
                raise ValueError(
                    f"{release} has {kind} in several languages ({', '.join(available)}). "
                    "Choose one with language=..."
                )
            if kind == "descriptions" and candidates:
                language = candidates[0][1].group("lang")
        if len(candidates) > 1:
            listed = "\n  ".join(str(f) for f, _ in candidates)
            raise ValueError(f"Found several {kind} files in {release}:\n  {listed}")
        if candidates:
            found[kind] = candidates[0][0]

    return ReleaseFiles(**found)


def extension_base_version(module_dependency: RF2Source) -> str | None:
    """Return the International Edition release (``YYYYMMDD``) an extension was built on.

    Read from the extension's module dependency refset: the active dependency on the
    International core module with the latest ``sourceEffectiveTime``.
    """
    latest: tuple[str, str] | None = None
    core = str(INTERNATIONAL_CORE_MODULE)
    for target_module, source_time, target_time in read_columns(
        module_dependency,
        ("referencedComponentId", "sourceEffectiveTime", "targetEffectiveTime"),
        active_only=True,
    ):
        if target_module == core and (latest is None or source_time > latest[0]):
            latest = (source_time, target_time)
    return latest[1] if latest else None

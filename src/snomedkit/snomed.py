"""Loading SNOMED CT from RF2 files and navigating its is-a hierarchy."""

from __future__ import annotations

import re
import warnings
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Literal

from . import _graph
from ._rf2 import (
    ReleaseFiles,
    RF2Source,
    StrPath,
    extension_base_version,
    find_release_files,
    read_columns,
)
from .constants import FULLY_SPECIFIED_NAME_ID, IS_A_ID, METADATA_ROOT, ROOT_CONCEPT, TOP_CONCEPTS

# "Heart attack (disorder)" -> ("Heart attack", "disorder"). The semantic tag is the last
# parenthesised group at the end of the fully specified name.
_FSN_RE = re.compile(r"^(.+?)\s*\(([^()]+)\)\s*$")


class ConceptNotFoundWarning(UserWarning):
    """Issued when a concept ID is not in the loaded SNOMED CT release."""


class MissingDescriptionsWarning(UserWarning):
    """Issued when some loaded concepts have no description in the descriptions file."""


class ReleaseMismatchWarning(UserWarning):
    """Issued when an extension was built on a different International Edition release."""


@dataclass(slots=True)
class Concept:
    """A SNOMED CT concept as loaded by :class:`Snomed`.

    Attributes:
        id: SNOMED CT identifier (SCTID).
        fsn: Fully specified name without its semantic tag.
        semantic_type: The semantic tag of the FSN, e.g. ``"disorder"``.
        descriptions: The terms of the concept, the FSN (without tag) included. Includes
            inactive terms if they were loaded.
        definition: Text definition, or ``""`` if there is none.
        relations: ``(relationship type ID, destination concept ID)`` pairs. Includes inactive
            relationships if they were loaded.
        parents: Destination IDs of the concept's active |Is a| relationships, in file order.
        children: IDs of the concepts that have an active |Is a| relationship to this one.
        active: Whether the concept is active. Inactive concepts are only loaded with
            ``add_inactive=True``.
    """

    id: int
    fsn: str = ""
    semantic_type: str = ""
    descriptions: list[str] = field(default_factory=list)
    definition: str = ""
    relations: list[tuple[int, int]] = field(default_factory=list)
    parents: list[int] = field(default_factory=list)
    children: list[int] = field(default_factory=list)
    active: bool = True


def _require(files: ReleaseFiles, kinds: Iterable[str], release: StrPath) -> None:
    missing = [kind for kind in kinds if getattr(files, kind) is None]
    if missing:
        raise FileNotFoundError(f"No {' or '.join(missing)} file found in {release}")


def _warn_not_found(sct_id: int, stacklevel: int = 3) -> None:
    warnings.warn(
        f"Concept {sct_id} was not found in this version of SNOMED CT.",
        ConceptNotFoundWarning,
        stacklevel=stacklevel,
    )


class Snomed:
    """The SNOMED CT terminology, loaded from the files of an RF2 release.

    Concepts are split in two dictionaries that map SCTIDs to :class:`Concept` objects:

    Attributes:
        concepts: Every concept outside the metadata hierarchy.
        metadata: The concepts under |SNOMED CT Model Component| (900000000000441003),
            such as relationship types.
    """

    def __init__(
        self,
        con_path: RF2Source,
        rel_path: RF2Source,
        desc_path: RF2Source,
        def_path: RF2Source | None = None,
        add_inactive: bool = False,
    ) -> None:
        """Load SNOMED CT from RF2 Snapshot files.

        The concepts are the (active) concepts of the concepts file. Descriptions and text
        definitions are attached to them; a concept with no description is kept, with an
        empty FSN and semantic type, and a :class:`MissingDescriptionsWarning` is issued.

        Parameters:
            con_path: Concepts file of the International Edition.
            rel_path: Relationships file of the International Edition.
            desc_path: Descriptions file, from the International Edition or a national edition.
            def_path: Text definitions file (optional), from the International Edition or a
                national edition.
            add_inactive: Also load inactive concepts, descriptions and relationships. The
                hierarchy, names and definitions of active concepts are the same either way.
                Inactive concepts are outside the hierarchy; their old parents are in
                ``relations``.
        """
        active_only = not add_inactive

        # While loading, concepts are looked up by their ID exactly as written in the files.
        # That avoids converting millions of IDs to numbers.
        by_id: dict[str, Concept] = {}
        # Kept even when inactive concepts are not loaded, so is_active() can tell them apart
        # from unknown IDs.
        self._inactive_ids: set[int] = set()
        for raw_id, active in read_columns(con_path, ("id", "active")):
            is_active = active == "1"
            if not is_active:
                self._inactive_ids.add(int(raw_id))
            if add_inactive or is_active:
                by_id[raw_id] = Concept(int(raw_id), active=is_active)

        fsn_type = str(FULLY_SPECIFIED_NAME_ID)
        for raw_id, active, raw_type, term in read_columns(
            desc_path, ("conceptId", "active", "typeId", "term"), active_only
        ):
            concept = by_id.get(raw_id)
            if concept is None:
                continue

            if raw_type == fsn_type:
                match = _FSN_RE.match(term)
                semantic_type = ""
                if match is not None:
                    term, semantic_type = match.group(1).strip(), match.group(2).strip()
                # Only an inactive concept can be named by an inactive FSN, if it has no other.
                if active == "1" or not (concept.active or concept.fsn):
                    concept.fsn, concept.semantic_type = term, semantic_type
            if term not in concept.descriptions:
                concept.descriptions.append(term)

        without_terms = sum(1 for c in by_id.values() if not c.descriptions)
        if without_terms:
            warnings.warn(
                f"{without_terms} concepts have no description in {desc_path}. They are kept, "
                "with an empty FSN and semantic type. This usually means the descriptions come "
                "from an edition built on a different International Edition release.",
                MissingDescriptionsWarning,
                stacklevel=2,
            )

        if def_path is not None:
            for raw_id, active, term in read_columns(
                def_path, ("conceptId", "active", "term"), active_only
            ):
                concept = by_id.get(raw_id)
                if concept is None:
                    continue
                if active == "1" or not (concept.active or concept.definition):
                    concept.definition = term

        type_ids: dict[str, int] = {}  # there are only ~100 relationship types
        for raw_source, active, raw_dest, raw_type in read_columns(
            rel_path, ("sourceId", "active", "destinationId", "typeId"), active_only
        ):
            source, dest = by_id.get(raw_source), by_id.get(raw_dest)
            if source is None or dest is None:
                continue
            type_id = type_ids.get(raw_type)
            if type_id is None:
                type_id = type_ids[raw_type] = int(raw_type)
            source.relations.append((type_id, dest.id))
            # Retired is-a relationships contradict the current hierarchy and create cycles.
            if type_id == IS_A_ID and active == "1":
                source.parents.append(dest.id)
                dest.children.append(source.id)

        concepts = {concept.id: concept for concept in by_id.values()}

        # Move the metadata hierarchy to its own dictionary.
        self.metadata: dict[int, Concept] = {}
        to_visit = deque([METADATA_ROOT] if METADATA_ROOT in concepts else [])
        while to_visit:
            sct_id = to_visit.popleft()
            if sct_id in self.metadata:
                continue
            concept = concepts.pop(sct_id)
            to_visit.extend(concept.children)
            self.metadata[sct_id] = concept

        self.concepts: dict[int, Concept] = concepts

    @classmethod
    def from_release(
        cls,
        release: StrPath,
        extension: StrPath | None = None,
        language: str | None = None,
        add_inactive: bool = False,
    ) -> Snomed:
        """Load SNOMED CT from an RF2 release, given as its .zip file or unzipped folder.

        The Snapshot files are found automatically.

        Parameters:
            release: The International Edition (.zip or folder). Concepts and relationships
                always come from it.
            extension: A national edition or extension (.zip or folder), such as the Spanish
                edition. If given, descriptions and text definitions come from it instead.
            language: Language code of the descriptions to use (e.g. ``"es"``). Only needed when
                the package providing descriptions has several languages.
            add_inactive: Also load inactive concepts, descriptions and relationships.

        Issues a :class:`ReleaseMismatchWarning` if ``extension`` was built on a different
        International Edition release than ``release``.
        """
        base = find_release_files(release, kinds=("concepts", "relationships"))
        _require(base, ("concepts", "relationships"), release)

        terms_source = extension if extension is not None else release
        kinds = ["descriptions", "text_definitions"]
        if extension is not None:
            kinds.append("module_dependency")
        terms = find_release_files(terms_source, kinds=kinds, language=language)
        _require(terms, ("descriptions",), terms_source)

        if terms.module_dependency is not None:
            built_on = extension_base_version(terms.module_dependency)
            if built_on is not None and base.version is not None and built_on != base.version:
                warnings.warn(
                    f"The extension {extension} was built on the International Edition of "
                    f"{built_on}, but the International Edition loaded is from {base.version}. "
                    "Concepts added or changed between them may lack descriptions.",
                    ReleaseMismatchWarning,
                    stacklevel=2,
                )

        return cls(
            base.concepts,
            base.relationships,
            terms.descriptions,
            terms.text_definitions,
            add_inactive=add_inactive,
        )

    # ------------------------------------------------------------------ lookups

    def get_concept(self, sct_id: int) -> Concept | None:
        """Return the :class:`Concept` for an ID (metadata included), or ``None``."""
        return self.concepts.get(sct_id) or self.metadata.get(sct_id)

    def is_active(self, sct_id: int) -> bool:
        """Return whether a concept is active in the International Edition loaded.

        Works for inactive concepts even if they were not loaded (``add_inactive=False``).
        Returns ``False`` with a :class:`ConceptNotFoundWarning` if the ID is not in the
        release at all.
        """
        if sct_id in self._inactive_ids:
            return False
        if self.get_concept(sct_id) is None:
            _warn_not_found(sct_id)
            return False
        return True

    def get_fsn(self, sct_id: int) -> str:
        """Return the fully specified name (without semantic tag), or ``""`` if not found."""
        concept = self.get_concept(sct_id)
        if concept is None:
            _warn_not_found(sct_id)
            return ""
        return concept.fsn

    def get_descriptions(self, sct_id: int) -> list[str]:
        """Return the terms of a concept, or ``[]`` if not found."""
        concept = self.get_concept(sct_id)
        if concept is None:
            _warn_not_found(sct_id)
            return []
        return concept.descriptions

    def get_semantic_type(self, sct_id: int) -> str:
        """Return the semantic tag of the concept's FSN (e.g. ``"disorder"``), or ``""``."""
        concept = self.get_concept(sct_id)
        if concept is None:
            _warn_not_found(sct_id)
            return ""
        return concept.semantic_type

    def get_related_concepts(
        self, sct_id: int, filter_rels: Iterable[int] | None = None
    ) -> list[tuple[int, int]]:
        """Return ``(relationship type ID, destination concept ID)`` pairs for a concept.

        Parameters:
            sct_id: ID of the source concept.
            filter_rels: If given, only relationships of these types are returned.
        """
        concept = self.get_concept(sct_id)
        if concept is None:
            _warn_not_found(sct_id)
            return []
        if filter_rels is None:
            return list(concept.relations)
        wanted = set(filter_rels)
        return [(rel_id, dest_id) for rel_id, dest_id in concept.relations if rel_id in wanted]

    def get_sct_concepts(self, concepts: bool = True, metadata: bool = True) -> list[int]:
        """Return the IDs of the loaded concepts, metadata concepts, or both."""
        ids: list[int] = []
        if concepts:
            ids += list(self.concepts)
        if metadata:
            ids += list(self.metadata)
        return ids

    # ---------------------------------------------------------------- hierarchy

    def get_ancestors(self, sct_id: int, include_self: bool = False) -> list[int]:
        """Return every concept above ``sct_id`` in the is-a hierarchy (sorted IDs)."""
        if self.get_concept(sct_id) is None:
            _warn_not_found(sct_id)
            return []
        found = _graph.reachable(sct_id, self._parents)
        if not include_self:
            found.discard(sct_id)
        return sorted(found)

    def get_descendants(self, sct_id: int, include_self: bool = False) -> list[int]:
        """Return every concept below ``sct_id`` in the is-a hierarchy (sorted IDs)."""
        if self.get_concept(sct_id) is None:
            _warn_not_found(sct_id)
            return []
        found = _graph.reachable(sct_id, self._children)
        if not include_self:
            found.discard(sct_id)
        return sorted(found)

    def get_children_of(self, sct_id: int) -> list[int]:
        """Return ``sct_id`` and all its descendants, not only its direct children.

        Kept for compatibility; prefer :meth:`get_descendants`.
        """
        return self.get_descendants(sct_id, include_self=True)

    def get_top_level_concept(self, sct_id: int) -> int | None:
        """Return which of the 19 top-level concepts ``sct_id`` belongs to.

        The root and metadata root return themselves. Returns ``None`` if the concept is not
        found or is not connected to the hierarchy.
        """
        current = sct_id
        for _ in range(len(self.concepts) + len(self.metadata) + 1):
            if current in TOP_CONCEPTS or current in (ROOT_CONCEPT, METADATA_ROOT):
                return current
            concept = self.get_concept(current)
            if concept is None:
                _warn_not_found(current)
                return None
            if not concept.parents:
                return None
            current = concept.parents[0]
        return None  # cycle in the is-a relationships

    def get_top_concept_list(self, sct_id: int, top_list: Iterable[int]) -> list[int]:
        """Return the concepts of ``top_list`` that are ``sct_id`` or one of its ancestors.

        The root and metadata root are never returned. The result is sorted.
        """
        if sct_id in (ROOT_CONCEPT, METADATA_ROOT):
            return []
        if self.get_concept(sct_id) is None:
            _warn_not_found(sct_id)
            return []
        targets = top_list if isinstance(top_list, (set, frozenset)) else set(top_list)
        ancestors = _graph.reachable(sct_id, self._parents, stop=(ROOT_CONCEPT, METADATA_ROOT))
        return sorted(a for a in ancestors if a in targets)

    def get_depth(self, sct_id: int, mode: Literal["min", "max"] = "min") -> int:
        """Return how deep a concept is in the is-a hierarchy; the root has depth 1.

        A concept with several parents can have several routes to the root.

        Parameters:
            sct_id: ID of the concept.
            mode: ``"min"`` (default) counts the concepts on the shortest route to the root,
                ``"max"`` those on the longest one.

        Returns -1 if the concept is not found or has no route to the root. ``"max"`` also
        returns -1 if there is a cycle above the concept, which a valid release never has.
        """
        if mode not in ("min", "max"):
            raise ValueError(f"mode must be 'min' or 'max', not {mode!r}")
        if self.get_concept(sct_id) is None:
            return -1
        measure = _graph.shortest_distance if mode == "min" else _graph.longest_distance
        steps = measure(sct_id, ROOT_CONCEPT, self._parents)
        return -1 if steps is None else steps + 1

    def is_leaf_concept(self, sct_id: int) -> bool:
        """Return whether the concept has no children. ``False`` if it is not found."""
        concept = self.get_concept(sct_id)
        if concept is None:
            _warn_not_found(sct_id)
            return False
        return not concept.children

    def is_child_of(self, sct_id_A: int, sct_id_B: int) -> bool:
        """Return whether A is a descendant (direct or not) of B."""
        if self.get_concept(sct_id_A) is None:
            return False
        seen = {sct_id_A}
        to_visit = deque([sct_id_A])
        while to_visit:
            concept = self.get_concept(to_visit.popleft())
            if concept is None:
                continue
            for parent_id in concept.parents:
                if parent_id == sct_id_B:
                    return True
                if parent_id not in seen:
                    seen.add(parent_id)
                    to_visit.append(parent_id)
        return False

    def is_parent_of(self, sct_id_A: int, sct_id_B: int) -> bool:
        """Return whether A is an ancestor (direct or not) of B."""
        return self.is_child_of(sct_id_B, sct_id_A)

    def path_between_concepts(self, sct_id_A: int, sct_id_B: int) -> list[int] | None:
        """Return the shortest path from A to B moving up or down is-a relationships.

        Both ends are included. Metadata concepts are not traversed. Returns ``None`` if A or B
        is not a (non-metadata) concept, or if no path exists.
        """
        for sct_id in (sct_id_A, sct_id_B):
            if sct_id not in self.concepts:
                warnings.warn(
                    f"Concept {sct_id} was not found in SNOMED CT.",
                    ConceptNotFoundWarning,
                    stacklevel=2,
                )
                return None
        concepts = self.concepts

        def neighbours(sct_id: int) -> list[int]:
            concept = concepts[sct_id]
            return [n for n in concept.children + concept.parents if n in concepts]

        return _graph.shortest_path(sct_id_A, sct_id_B, neighbours)

    # ---------------------------------------------------------------- internals

    def _parents(self, sct_id: int) -> list[int]:
        return (self.concepts.get(sct_id) or self.metadata[sct_id]).parents

    def _children(self, sct_id: int) -> list[int]:
        return (self.concepts.get(sct_id) or self.metadata[sct_id]).children

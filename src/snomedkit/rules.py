"""Domain and range rules of the SNOMED CT concept model (MRCM)."""

from __future__ import annotations

import re
import warnings
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from ._rf2 import RF2Source, StrPath, find_release_files, read_columns
from .snomed import Snomed, _warn_not_found

Content = Literal["precoordinated", "postcoordinated"]

# Content type of a rule -> the content it applies to.
_CONTENT_TYPES: dict[str, tuple[Content, ...]] = {
    "723596005": ("precoordinated", "postcoordinated"),  # All SNOMED CT content
    "723594008": ("precoordinated",),  # All precoordinated content
    "723593002": ("precoordinated",),  # All new precoordinated content
    "723595009": ("postcoordinated",),  # All postcoordinated content
}

_TERM_RE = re.compile(r"\|[^|]*\|")
_CONSTRAINT_RE = re.compile(r"(<<|<|)\s*(\d{6,18})")
# Ranges of numbers and text, such as "dec(>#0..)", contain no concepts.
_CONCRETE_RE = re.compile(r"^\s*(dec|int|str|bool)\s*\(")
# Between the parts of "(<< A: ...) OR (<< B: ...)", where each domain has its own constraints.
_RULE_PARTS_RE = re.compile(r"\)\s*OR\s*\((?=[^()]*:)")


@dataclass(frozen=True)
class ConceptConstraint:
    """A group of concepts, written as in the SNOMED CT Expression Constraint Language.

    Attributes:
        operator: ``"<<"`` for the concept and its descendants, ``"<"`` for its descendants
            only, ``""`` for exactly that concept.
        concept_id: ID of the concept.
    """

    operator: str
    concept_id: int

    def matches(self, sct_id: int, ancestors: set[int]) -> bool:
        """Return whether a concept, given with its ancestors, belongs to the group."""
        if sct_id == self.concept_id:
            return self.operator != "<"
        return self.operator != "" and self.concept_id in ancestors


@dataclass(frozen=True)
class AttributeRule:
    """Where a relationship type can be used, and with which values.

    Attributes:
        relation_id: ID of the relationship type.
        domain: The concepts that can have the relationship.
        range: The concepts it can point to. Empty for relationships whose value is a number
            or text.
        content: The content the rule applies to: ``"precoordinated"`` (concepts of the
            release), ``"postcoordinated"`` (expressions built by users), or both.
    """

    relation_id: int
    domain: tuple[ConceptConstraint, ...]
    range: tuple[ConceptConstraint, ...]
    content: tuple[Content, ...]


def _parse_constraints(text: str) -> tuple[ConceptConstraint, ...]:
    """Parse concept constraints joined by OR, with the terms already removed."""
    rest = re.sub(r"\bOR\b|[()\s]", "", _CONSTRAINT_RE.sub("", text))
    if rest:
        raise ValueError(f"unsupported constraint: {text.strip()!r}")
    return tuple(ConceptConstraint(op, int(sct_id)) for op, sct_id in _CONSTRAINT_RE.findall(text))


def _parse_domain(attribute_rule: str) -> tuple[ConceptConstraint, ...]:
    """Parse the domains of a rule: the part before each colon."""
    text = _TERM_RE.sub("", attribute_rule)
    return tuple(
        constraint
        for part in _RULE_PARTS_RE.split(text)
        for constraint in _parse_constraints(part.split(":")[0])
    )


def _parse_range(range_constraint: str) -> tuple[ConceptConstraint, ...]:
    text = _TERM_RE.sub("", range_constraint)
    return () if _CONCRETE_RE.match(text) else _parse_constraints(text)


def _matches(constraints: Iterable[ConceptConstraint], sct_id: int, ancestors: set[int]) -> bool:
    return any(constraint.matches(sct_id, ancestors) for constraint in constraints)


class SnomedRulesFilter:
    """The relationships and values that the SNOMED CT concept model allows for a concept.

    The |Is a| relationship is not part of these rules.

    Attributes:
        snomed: The release used to navigate the hierarchy.
        rules: The rules loaded, one :class:`AttributeRule` per row of the file.
    """

    def __init__(
        self,
        snomed: Snomed,
        attribute_range_file_path: RF2Source,
        content: Content | None = None,
    ) -> None:
        """Load the rules from the MRCM attribute range file.

        Parameters:
            snomed: The SNOMED CT release the rules belong to.
            attribute_range_file_path: The file, usually named
                ``der2_ssccRefset_MRCMAttributeRangeSnapshot_INT_<date>.txt``.
            content: Load only the rules for ``"precoordinated"`` content (the concepts of a
                release) or ``"postcoordinated"`` content (expressions built by users), which
                allows some more values. By default, all rules are loaded.
        """
        if content not in (None, "precoordinated", "postcoordinated"):
            raise ValueError(
                f"content must be 'precoordinated', 'postcoordinated' or None, not {content!r}"
            )
        self.snomed = snomed
        self.rules: list[AttributeRule] = []
        for raw_id, range_constraint, attribute_rule, content_type in read_columns(
            attribute_range_file_path,
            ("referencedComponentId", "rangeConstraint", "attributeRule", "contentTypeId"),
            active_only=True,
        ):
            applies_to = _CONTENT_TYPES.get(content_type, ())
            if content is not None and content not in applies_to:
                continue
            try:
                domain, range_ = _parse_domain(attribute_rule), _parse_range(range_constraint)
            except ValueError as error:
                warnings.warn(f"Skipped a rule for relationship {raw_id}: {error}.", stacklevel=2)
                continue
            self.rules.append(AttributeRule(int(raw_id), domain, range_, applies_to))

    @classmethod
    def from_release(
        cls, snomed: Snomed, release: StrPath, content: Content | None = None
    ) -> SnomedRulesFilter:
        """Load the rules from the International Edition, given as its .zip file or folder.

        See the constructor for ``content``.
        """
        path = find_release_files(release, kinds=["mrcm_attribute_range"]).mrcm_attribute_range
        if path is None:
            raise FileNotFoundError(f"No MRCM attribute range file found in {release}")
        return cls(snomed, path, content)

    def get_relations(self, subject_id: int, object_id: int) -> list[int]:
        """Return the relationship types that can go from one concept to another (sorted IDs)."""
        object_ancestors = self._ancestors(object_id)
        return sorted(
            {
                rule.relation_id
                for rule in self._rules_for(subject_id)
                if _matches(rule.range, object_id, object_ancestors)
            }
        )

    def get_ranges(self, subject_id: int, rel_id: int) -> list[int]:
        """Return the concepts that define the valid values of a relationship (sorted IDs).

        Valid values are usually these concepts and their descendants, but some rules accept
        only the descendants, or only the concept itself. Use :meth:`is_in_valid_range` to
        check a value. The list is empty if the subject cannot have the relationship, or if
        its values are numbers or text.
        """
        return sorted(
            {c.concept_id for rule in self._rules_for(subject_id, rel_id) for c in rule.range}
        )

    def is_in_valid_range(self, subject_id: int, rel_id: int, concept_id: int) -> bool:
        """Return whether ``subject_id`` can have the relationship ``rel_id`` to ``concept_id``."""
        ancestors = self._ancestors(concept_id)
        return any(
            _matches(rule.range, concept_id, ancestors)
            for rule in self._rules_for(subject_id, rel_id)
        )

    def get_possible_relations(self, subject_id: int) -> list[int]:
        """Return the relationship types that a concept can have (sorted IDs)."""
        return sorted({rule.relation_id for rule in self._rules_for(subject_id)})

    def _rules_for(self, subject_id: int, rel_id: int | None = None) -> list[AttributeRule]:
        """Return the rules whose domain includes the subject."""
        ancestors = self._ancestors(subject_id)
        return [
            rule
            for rule in self.rules
            if (rel_id is None or rule.relation_id == rel_id)
            and _matches(rule.domain, subject_id, ancestors)
        ]

    def _ancestors(self, sct_id: int) -> set[int]:
        if self.snomed.get_concept(sct_id) is None:
            _warn_not_found(sct_id, stacklevel=4)
            return set()
        return set(self.snomed.get_ancestors(sct_id))

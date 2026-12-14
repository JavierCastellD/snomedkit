# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

Changes are listed relative to the original in-house code this package is based on.

### Added
- `Snomed.from_release(release, extension=None, language=None)` finds the Snapshot files itself,
  reading straight from the release `.zip` or an unzipped folder. `extension` takes a national
  edition (such as the Spanish edition) for descriptions and text definitions; `language` picks
  the descriptions when a package has several languages.
- `ReleaseMismatchWarning` when a national edition was built on a different International Edition
  release than the one loaded, and `MissingDescriptionsWarning` when some concepts have no
  description.
- `Snomed.get_ancestors()`, `Snomed.get_descendants()` (both with `include_self`) and
  `Snomed.get_concept()`.
- `Snomed.is_active()` and `Concept.active` tell whether a concept is active. `is_active()` also
  recognises inactive concepts when they were not loaded (`add_inactive=False`).
- `ConceptNotFoundWarning`, issued when an ID is not in the release, so it can be filtered.

### Changed
- The loaded concepts are the active concepts of the concepts file. The original created them from
  the descriptions file, so a concept without a description in the chosen language (common when a
  national edition and the International Edition are from different dates) disappeared, together
  with its relationships, leaving its children without that parent. Such concepts are now kept,
  with an empty FSN and semantic type.
- Concepts are `Concept` objects (`.fsn`, `.semantic_type`, `.descriptions`, `.definition`,
  `.relations`, `.parents`, `.children`) instead of dictionaries. `.relations` holds
  `(relationship type ID, destination ID)` pairs; the original stored `[destination, type]`.
- Hierarchy queries (`is_child_of`, `get_top_concept_list`, `get_children_of`) no longer revisit
  concepts reachable through several parents, which made them exponentially slow.
- `get_top_concept_list`, `get_children_of` and the new hierarchy methods return sorted lists.
- The semantic tag is taken from the last parenthesised group at the end of the FSN. FSNs that do
  not end with one keep their full text and get an empty semantic type.
- pandas is no longer a dependency.

### Fixed
- Terms containing `"`, or equal to `NA`, `null` and similar, are read verbatim. pandas' defaults
  could merge rows or turn them into missing values.
- `get_top_level_concept` returns `None` for concepts without parents instead of raising
  `IndexError`.
- Loading no longer fails when the release has no metadata hierarchy.

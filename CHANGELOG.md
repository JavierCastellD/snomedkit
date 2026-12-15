# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project uses
[Semantic Versioning](https://semver.org/).

## [0.1.0] - 2026-12-15

First stable release, with the same code as 0.1.0a1.

### Changed
- Shorter package description.

## [0.1.0a1] - 2026-12-15

First public release. Changes are listed relative to the original in-house code this package is based on.

### Added
- [Documentation](https://javiercastelld.github.io/snomedkit/) with guides and a reference of every class
  and function.
- `Snomed.from_release(release, extension=None, language=None)` finds the Snapshot files itself,
  reading straight from the release `.zip` or an unzipped folder. `extension` takes a national
  edition (such as the Spanish edition) for descriptions and text definitions; `language` picks
  the descriptions when a package has several languages.
- `ReleaseMismatchWarning` when a national edition was built on a different International Edition
  release than the one loaded, and `MissingDescriptionsWarning` when some concepts have no
  description.
- `Snomed.get_ancestors()`, `Snomed.get_descendants()` (both with `include_self`) and
  `Snomed.get_concept()`.
- `SnomedRulesFilter.from_release(snomed, release)` finds the rules file in the release, and
  `content` chooses between the rules for precoordinated and postcoordinated content.
- Embedding search with NumPy, so FAISS is optional (`pip install "snomedkit[faiss]"`). Choose with
  `SnomedEmbedder(index=...)`, which also accepts other FAISS indexes, such as `"faiss:HNSW32"`.
- `EmbeddingModel.get_embeddings()` embeds many texts at once. `SnomedEmbedder` uses it to compute
  the embeddings of a release in batches.
- `create_embedding_dictionary()` computes the embeddings of the concepts you choose, per concept or
  per description.
- `snomedkit.walks`: walks on the SNOMED CT graph (`sct_concept_walk`, `snomed_walks`) and text corpora
  to train embedding models (`create_walk_corpus`, with a `seed` for repeatable results).
- `SnomedEmbedder.get_most_similar_concepts()` and `get_most_similar_concepts_embeddings()` search for
  many terms at once, which is much faster than one by one, above all with FAISS.
- `Snomed.is_active()` and `Concept.active` tell whether a concept is active. `is_active()` also
  recognises inactive concepts when they were not loaded (`add_inactive=False`).
- `ConceptNotFoundWarning`, issued when an ID is not in the release, so it can be filtered.

### Changed
- The loaded concepts are the active concepts of the concepts file. The original created them from
  the descriptions file, so a concept without a description in the chosen language (common when a
  national edition and the International Edition are from different dates) disappeared, together
  with its relationships, leaving its children without that parent. Such concepts are now kept,
  with an empty FSN and semantic type.
- `get_depth` counts the levels on the shortest route to the root, or on the longest one with
  `mode="max"`. The original followed only the first parent listed in the file, so the depth of a
  concept with several parents depended on the order of the rows. Depths can differ from those
  of the original code.
- `path_between_concepts` searches from both ends at once, which is much faster on a full release.
  It returns the same paths.
- `SnomedRulesFilter` keeps its rules in `.rules` instead of the `dom_range_rel`, `dom_rel_range`,
  `possible_domains` and `possible_ranges` attributes. Its methods return sorted lists, and no
  longer warn when a concept simply has no rules.
- `SnomedEmbedder`: `id2name` is optional (by default, the names in the release), and the fixed limit
  of 1000 similar concepts is now the `search_k` parameter.
- `SnomedEmbedder` computes one embedding per description by default. Use
  `dictionary_descriptions=False` for the average of the descriptions of each concept, the original
  default. For embeddings already computed, the kind is detected from their keys.
- `SnomedEmbedder.get_most_similar_concept` returns each concept once. With one embedding per
  description, the original could repeat a concept; use `unique=False` for that. Types that are not available still give a warning
  and search all concepts.
- `identify_target_concept` returns an empty list, instead of `None`, when the reference concept does
  not have the relationship. `get_postcoordinated_expression` leaves that relationship out.
- `snomed_walks` generates the walks one at a time instead of returning a list.
- `FaissWrapper` is now `FaissIndex`.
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
- `SnomedEmbedder`: `identify_reference_concept`, `identify_target_concept` and therefore
  `get_postcoordinated_expression` did not work, and similarity searches returned a single,
  malformed result unless there was one embedding per description.
- `create_walk_corpus` also writes mix sentences for walks with a single relationship. The original left
  them out, so it wrote none with `word_depth=1`. Lines no longer start or end with a space.
- Asking an index for more results than it has no longer repeats its last entry.
- `SnomedRulesFilter` ignores withdrawn (inactive) rules, and distinguishes rules that accept a
  concept and its descendants, only its descendants, or only the concept itself. The original
  treated all of them as the first kind.
- `add_inactive=True` no longer alters active concepts. Retired is-a relationships were mixed into
  the hierarchy, creating cycles and wrong ancestors, and retired names and definitions could
  replace current ones. Inactive concepts are now outside the hierarchy; their old relationships
  are still returned by `get_related_concepts`.
- Terms containing `"`, or equal to `NA`, `null` and similar, are read verbatim. pandas' defaults
  could merge rows or turn them into missing values.
- `get_top_level_concept` returns `None` for concepts without parents instead of raising
  `IndexError`.
- Loading no longer fails when the release has no metadata hierarchy.

[0.1.0]: https://github.com/JavierCastellD/snomedkit/releases/tag/v0.1.0
[0.1.0a1]: https://github.com/JavierCastellD/snomedkit/releases/tag/v0.1.0a1

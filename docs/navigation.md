# Navigating SNOMED CT

The examples use a loaded release (see [Getting started](getting-started.md)) and the concept
22298006 |Myocardial infarction|:

```python
mi = 22298006
```

All methods are described in the [Snomed reference](reference/snomed.md).

## Look up a concept

```python
snomed.get_fsn(mi)  # 'Myocardial infarction'
snomed.get_semantic_type(mi)  # 'disorder'
snomed.get_descriptions(mi)  # ['Myocardial infarction', 'Heart attack', ...]
snomed.get_related_concepts(mi)  # [(relationship type ID, destination ID), ...]
snomed.get_related_concepts(mi, filter_rels=[363698007])  # [(363698007, 74281007)]: finding site
```

`get_concept` returns everything at once, as a `Concept`:

```python
concept = snomed.get_concept(mi)
concept.fsn  # 'Myocardial infarction'
concept.parents  # [251061000, 414545008]
concept.children  # IDs of its direct children
concept.definition  # text definition, or '' if there is none
```

An ID that is not in the release gives an empty value and a `ConceptNotFoundWarning`.
`get_concept` returns `None` without a warning.

## Move through the hierarchy

Concepts are organised by |Is a| relationships, and one concept can have several parents.

```python
snomed.get_ancestors(mi)  # every concept above it
snomed.get_descendants(mi)  # every concept below it
snomed.get_descendants(mi, include_self=True)  # the same, with the concept itself

snomed.is_child_of(mi, 404684003)  # True: it is below Clinical finding, at any level
snomed.is_parent_of(404684003, mi)  # True
snomed.is_leaf_concept(mi)  # False: there are concepts below it
```

### Top-level concepts

```python
snomed.get_top_level_concept(mi)  # 404684003 (Clinical finding)

# Which of these concepts are above it?
disease, cardiovascular, procedure = 64572001, 49601007, 71388002
snomed.get_top_concept_list(mi, [disease, cardiovascular, procedure])  # [49601007, 64572001]
```

`snomedkit.constants.TOP_CONCEPTS` has the IDs of the 19 top-level concepts.

### Depth

A concept with several parents can be reached from the root by routes of different lengths:

```python
snomed.get_depth(mi)  # 7, by the shortest route
snomed.get_depth(mi, mode="max")  # 12, by the longest route
```

### Path between two concepts

```python
snomed.path_between_concepts(mi, 56265001)
# [22298006, 129574000, 233816003, 56265001]
# Myocardial infarction, Postoperative myocardial infarction,
# Postoperative cardiac complication, Heart disease
```

It is the shortest path through |Is a| relationships, up or down.

## Go through all concepts

`snomed.concepts` and `snomed.metadata` are dictionaries that map IDs to `Concept` objects.
Metadata concepts are those SNOMED CT uses to describe itself, such as relationship types.

```python
disorders = [c.id for c in snomed.concepts.values() if c.semantic_type == "disorder"]
```

---
title: SNOMED CT in Python
---

# snomedkit: SNOMED CT in Python

Load, navigate and search [SNOMED CT](https://www.snomed.org/) release files (RF2) in Python.

```python
from snomedkit import Snomed

snomed = Snomed.from_release("SnomedCT_InternationalRF2_PRODUCTION_20260401T120000Z.zip")
snomed.get_fsn(22298006)  # 'Myocardial infarction'
```

## Install

```bash
pip install snomedkit
```

To search for many terms at once faster, add the optional FAISS backend:

```bash
pip install "snomedkit[faiss]"
```

You also need your own copy of SNOMED CT: see [Getting started](getting-started.md).

## What you can do

| I want to... | Use | Guide |
|---|---|---|
| Load a release | `Snomed.from_release` | [Getting started](getting-started.md) |
| Look up names, synonyms and relationships | `get_fsn`, `get_descriptions`, `get_related_concepts` | [Navigating SNOMED CT](navigation.md#look-up-a-concept) |
| Move through the hierarchy | `get_ancestors`, `get_descendants`, `is_child_of`, `path_between_concepts` | [Navigating SNOMED CT](navigation.md#move-through-the-hierarchy) |
| Know which relationships a concept can have | `SnomedRulesFilter` | [Domain and range rules](rules.md) |
| Find the concepts most similar to a text | `SnomedEmbedder.get_most_similar_concept` | [Embeddings](embeddings.md#search) |
| Generate postcoordinated expressions | `SnomedEmbedder.get_postcoordinated_expression` | [Embeddings](embeddings.md#postcoordination) |
| Create a corpus to train embedding models | `create_walk_corpus` | [Walks](walks.md) |

Every class and function is described in the reference, starting with
[Snomed](reference/snomed.md).

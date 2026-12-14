# snomedkit

Load, navigate and search [SNOMED CT](https://www.snomed.org/) release files (RF2) in Python.

> **Status:** early alpha, under active development. The API may still change.

`snomedkit` reads the RF2 files of a SNOMED CT release (concepts, descriptions, relationships,
text definitions and the MRCM attribute-range refset) and lets you:

- look up concepts: fully specified name, descriptions, semantic type, relationships;
- navigate the is-a hierarchy: top-level concept, ancestors and descendants, depth, shortest path;
- check domain and range constraints from the SNOMED CT concept model (MRCM);
- create walks on the SNOMED CT graph, and text corpora from them to train embedding models;
- search concepts by embedding similarity and generate postcoordinated expressions with analogies
  ([Castell-Díaz et al., 2023](https://doi.org/10.1016/j.jbi.2023.104297)).

## Installation

```bash
pip install snomedkit
```

Embedding search works with NumPy alone. To search for many terms at once faster, install the
optional FAISS backend:

```bash
pip install "snomedkit[faiss]"
```

## Download SNOMED CT

`snomedkit` does **not** include any SNOMED CT content. To use it you need your own copy of the
SNOMED CT International Edition in RF2 format.

Use of SNOMED CT requires a licence. It is free of charge in SNOMED International member countries
and can be obtained through your National Release Centre or the SNOMED International
[Member Licensing and Distribution Service (MLDS)](https://mlds.ihtsdotools.org/). Once your
licence is approved, download the International Edition release package (a `.zip` file) from MLDS
or your National Release Centre. You don't need to unzip it.

`snomedkit` reads the **Snapshot** files of the release:

| File | Location in the release | Required |
|---|---|---|
| `sct2_Concept_Snapshot_INT_<date>.txt` | `Snapshot/Terminology/` | yes |
| `sct2_Description_Snapshot-en_INT_<date>.txt` | `Snapshot/Terminology/` | yes |
| `sct2_Relationship_Snapshot_INT_<date>.txt` | `Snapshot/Terminology/` | yes |
| `sct2_TextDefinition_Snapshot-en_INT_<date>.txt` | `Snapshot/Terminology/` | no |
| `der2_ssccRefset_MRCMAttributeRangeSnapshot_INT_<date>.txt` | `Snapshot/Refset/Metadata/` | only for domain and range rules |

To work with terms in another language, also download your national edition (for example, the
Spanish edition). National editions only contain their own descriptions and text definitions, so
they are always used together with the International Edition. For best results, use the
International Edition release the national edition was built on.

## Usage

Point `Snomed.from_release` at the release `.zip` file (or the unzipped folder). It finds the
Snapshot files itself.

```python
from snomedkit import Snomed

snomed = Snomed.from_release("SnomedCT_InternationalRF2_PRODUCTION_20260101T120000Z.zip")

mi = 22298006  # Myocardial infarction
snomed.get_fsn(mi)  # 'Myocardial infarction'
snomed.get_semantic_type(mi)  # 'disorder'
snomed.get_descriptions(mi)  # FSN and synonyms
snomed.get_related_concepts(mi)  # [(relationship type ID, destination ID), ...]
snomed.get_top_level_concept(mi)  # 404684003 (Clinical finding)
snomed.get_ancestors(mi)  # every concept above it in the is-a hierarchy
snomed.get_descendants(mi)  # every concept below it
snomed.get_depth(mi)  # levels from the root, by the shortest route
snomed.get_depth(mi, mode="max")  # ... by the longest route
```

### Inactive concepts

By default only active concepts are loaded, but `is_active` also recognises the inactive ones:

```python
snomed.is_active(22298006)  # True
snomed.is_active(100005)  # False: in the release, but inactive
```

To load them too, use `Snomed.from_release(release, add_inactive=True)`. Each concept then has its
status in `.active`. Inactive descriptions and relationships are also loaded, but the hierarchy
and the names of active concepts stay the same. Inactive concepts are outside the hierarchy: to see
their old parents, use `get_related_concepts`.

### National editions

Pass the national edition as `extension`. Concepts and relationships come from the International
Edition; descriptions and text definitions come from the national edition:

```python
snomed = Snomed.from_release(
    "SnomedCT_InternationalRF2_PRODUCTION_20260101T120000Z.zip",
    extension="SnomedCT_SpanishRelease-es_PRODUCTION_20260210T120000Z.zip",
)
snomed.get_fsn(22298006)  # 'infarto de miocardio'
snomed.get_semantic_type(22298006)  # 'trastorno'
```

Semantic types are in the language of the descriptions (`trastorno` instead of `disorder`).

If a package contains descriptions in several languages, choose one with `language`, e.g.
`Snomed.from_release(release, language="fr")`.

`snomedkit` warns when the national edition was built on a different International Edition
release (`ReleaseMismatchWarning`), and when some concepts have no description in the chosen
language (`MissingDescriptionsWarning`). Those concepts are kept, with an empty name.

### Domain and range rules

`SnomedRulesFilter` tells which relationships the SNOMED CT concept model (MRCM) allows for a
concept, and with which values:

```python
from snomedkit import SnomedRulesFilter

release = "SnomedCT_InternationalRF2_PRODUCTION_20260101T120000Z.zip"
rules = SnomedRulesFilter.from_release(snomed, release)

finding_site, heart = 363698007, 80891009
rules.get_possible_relations(mi)  # relationship types a myocardial infarction can have
rules.get_relations(mi, heart)  # those that can point to the heart
rules.get_ranges(mi, finding_site)  # concepts that define the valid values
rules.is_in_valid_range(mi, finding_site, heart)  # True
rules.is_in_valid_range(mi, finding_site, mi)  # False: not a body structure
```

Some rules differ between the concepts of a release and the expressions you build yourself. All
rules are used by default; choose one set with `content="precoordinated"` or
`content="postcoordinated"`.

### Similarity search and postcoordination

`snomedkit` does not include an embedding model: you connect your own by writing a small class. For
example, with [Sentence Transformers](https://www.sbert.net/) (`pip install sentence-transformers`):

```python
from sentence_transformers import SentenceTransformer

from snomedkit.embeddings import EmbeddingModel, SnomedEmbedder


class MyModel(EmbeddingModel):
    def load_model(self, model_path):
        return SentenceTransformer(model_path)

    def get_embedding(self, word):
        return self.model.encode(word)

    def get_embeddings(self, words_list):  # optional, but much faster for a whole release
        return self.model.encode(words_list)


model = MyModel("all-MiniLM-L6-v2")
embedder = SnomedEmbedder(snomed, model, rules_filter=rules)

embedder.get_most_similar_concept("heart attack", n=3)  # [(ID, similarity, name), ...]
embedder.get_most_similar_concepts(["heart attack", "asthma"], n=3)  # one list per term
embedder.identify_semantic_type("heart attack")  # most likely first
embedder.get_postcoordinated_expression("bacterial pneumonia of right lung")
```

To search for many terms, use `get_most_similar_concepts`: it is much faster than one call per term,
above all with FAISS.

Creating a `SnomedEmbedder` computes the embeddings of all active concepts, which can take long with
a large model. Save them to reuse them later:

```python
from snomedkit.embeddings import load_embeddings, save_embeddings

save_embeddings(embedder.embedding_dictionary, "embeddings.npz")

embeddings = load_embeddings("embeddings.npz")
embedder = SnomedEmbedder(snomed, model, embedding_dictionary=embeddings, rules_filter=rules)
```

#### Embeddings of some concepts

Use `create_embedding_dictionary` to choose the concepts, for example those of two hierarchies:

```python
from snomedkit.embeddings import create_embedding_dictionary

concepts = snomed.get_children_of(404684003)  # Clinical finding and everything below it
concepts += snomed.get_children_of(71388002)  # Procedure
embeddings = create_embedding_dictionary(snomed, model, concepts)
embedder = SnomedEmbedder(snomed, model, embedding_dictionary=embeddings)
```

Searches then return only these concepts.

#### One embedding per description or per concept

Each description of a concept has its own embedding, so a term is compared with every synonym. By
default, a search returns each concept once, with the description that matched best. To get every
description that matches, use `unique=False`:

```python
embedder.get_most_similar_concept("heart attack", n=10)  # 10 different concepts
embedder.get_most_similar_concept("heart attack", n=10, unique=False)  # concepts can repeat
```

The keys of `embedding_dictionary` are the concept ID and the position of the description, such as
`"22298006_0"`.

To have a single embedding per concept, the average of its descriptions, use
`dictionary_descriptions=False` in `SnomedEmbedder` or `create_embedding_dictionary`. The keys are then
the concept IDs. `SnomedEmbedder` accepts saved embeddings of both kinds.

#### Rules for postcoordination

With `rules_filter`, postcoordination prefers values that the concept model allows.
`SnomedRulesFilter.from_release(snomed, release, content="postcoordinated")` loads the rules meant
for it.

#### Choosing the search index

| `index` | Results | Best for |
|---|---|---|
| `"numpy"` | exact | no extra installation |
| `"faiss"` | exact | searching for many terms at once |
| `"faiss:HNSW32"` | approximate | very fast searches for a few similar concepts |

The default, `"auto"`, uses FAISS if it is installed and NumPy otherwise. For one term at a time,
`"numpy"` and `"faiss"` have similar speed. Approximate indexes miss some results, and many when asked
for a long list, so avoid them for postcoordination.
`benchmarks/search.py` compares the speed on your computer.

### Walks on the graph

A walk starts at a concept and follows its relationships:

```python
from snomedkit.walks import create_walk_corpus, sct_concept_walk, snomed_walks

sct_concept_walk(snomed, mi, depth=2)  # [(concept, relationship type, concept, ...), ...]

for walk in snomed_walks(snomed, depth=1):  # the walks of every concept
    ...
```

`create_walk_corpus` writes the walks as sentences, to train models such as FastText:

```python
create_walk_corpus(snomed, "corpus.txt", uri_depth=2, word_depth=1, seed=0)
```

It writes sentences with concept IDs, with descriptions, and with both. The corpus grows quickly with
`word_depth`, because every combination of descriptions is a sentence. Use `concepts` to limit the
walks to some concepts.

### Loading specific files

You can also give the paths of the Snapshot files yourself:

```python
snomed = Snomed(
    con_path="sct2_Concept_Snapshot_INT_<date>.txt",
    rel_path="sct2_Relationship_Snapshot_INT_<date>.txt",
    desc_path="sct2_Description_Snapshot-en_INT_<date>.txt",
    def_path="sct2_TextDefinition_Snapshot-en_INT_<date>.txt",  # optional
)
```

Looking up an ID that is not in the release returns an empty value and issues a
`ConceptNotFoundWarning`.

## Citation

If you use `snomedkit` in your research, please cite:

> Castell-Díaz, J., Miñarro-Giménez, J. A., & Martínez-Costa, C. (2023). Supporting SNOMED CT
> postcoordination with knowledge graph embeddings. *Journal of Biomedical Informatics*, 139,
> 104297. https://doi.org/10.1016/j.jbi.2023.104297

```bibtex
@article{castelldiaz2023postcoordination,
  title   = {Supporting {SNOMED CT} postcoordination with knowledge graph embeddings},
  author  = {Castell-D{\'i}az, Javier and Mi{\~n}arro-Gim{\'e}nez, Jose Antonio and Mart{\'i}nez-Costa, Catalina},
  journal = {Journal of Biomedical Informatics},
  volume  = {139},
  pages   = {104297},
  year    = {2023},
  doi     = {10.1016/j.jbi.2023.104297}
}
```

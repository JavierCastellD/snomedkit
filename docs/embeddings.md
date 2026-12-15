# Embeddings

`SnomedEmbedder` finds the concepts most similar to a text and generates postcoordinated
expressions. The examples use a loaded release and its rules (see
[Domain and range rules](rules.md)).

## Connect a model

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
```

Only `get_embedding` is required. Creating the `SnomedEmbedder` computes the embeddings of all
active concepts, which can take long with a large model.

## Save and reuse the embeddings

```python
from snomedkit.embeddings import load_embeddings, save_embeddings

save_embeddings(embedder.embedding_dictionary, "embeddings.npz")

embeddings = load_embeddings("embeddings.npz")
embedder = SnomedEmbedder(snomed, model, embedding_dictionary=embeddings, rules_filter=rules)
```

If the embeddings were made with another SNOMED CT release, pass their names with `id2name`.

## Search

```python
embedder.get_most_similar_concept("heart attack", n=3)  # [(ID, similarity, name), ...]
embedder.get_most_similar_concepts(["heart attack", "asthma"], n=3)  # one list per term
```

To search for many terms, use `get_most_similar_concepts`: it is much faster than one call per term,
above all with FAISS. If you already have the embeddings of the terms, use
`get_most_similar_concept_embedding` or `get_most_similar_concepts_embeddings`.

From the most similar concepts you can also get the likely type of a term:

```python
embedder.identify_semantic_type("heart attack")  # semantic types, most likely first
embedder.identify_top_level_hierarchy("heart attack")  # IDs of top-level concepts
```

### One embedding per description or per concept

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
`dictionary_descriptions=False` in `SnomedEmbedder` or `create_embedding_dictionary`. The keys are
then the concept IDs. `SnomedEmbedder` accepts saved embeddings of both kinds.

### Only some concepts

Use `create_embedding_dictionary` to choose the concepts, for example those of two hierarchies:

```python
from snomedkit.embeddings import create_embedding_dictionary

concepts = snomed.get_children_of(404684003)  # Clinical finding and everything below it
concepts += snomed.get_children_of(71388002)  # Procedure
embeddings = create_embedding_dictionary(snomed, model, concepts)
findings_and_procedures = SnomedEmbedder(snomed, model, embedding_dictionary=embeddings)
```

Searches then return only these concepts. To choose the group in each search instead, pass
`embedding_types_dictionary` and use `concept_type`:

```python
by_type = {
    "finding": create_embedding_dictionary(snomed, model, snomed.get_children_of(404684003)),
    "procedure": create_embedding_dictionary(snomed, model, snomed.get_children_of(71388002)),
}
typed = SnomedEmbedder(snomed, model, embedding_types_dictionary=by_type)
typed.get_most_similar_concept("appendix", n=3, concept_type="procedure")
```

## Postcoordination

```python
expression = embedder.get_postcoordinated_expression("bacterial pneumonia of right lung")
expression["semantic_type"]  # the likely semantic type of the term
for relation in expression["relations"]:
    print(relation["relation_name"], "=", relation["target_concept_name"])
```

It takes the relationships of a similar concept, the reference concept, and finds the value of each
one by analogy between embeddings, as described in
[Castell-Díaz et al. (2023)](https://doi.org/10.1016/j.jbi.2023.104297). Review the results:
they are suggestions, and not always correct.

With `rules_filter`, it prefers values that the concept model allows. The rules meant for it are
those loaded with `content="postcoordinated"`. The embeddings must include the concepts that can be
values, such as body structures.

You can also do each step yourself and get several candidates:

```python
term = "bacterial pneumonia of right lung"
semantic_type = embedder.identify_semantic_type(term)[0]
reference = embedder.identify_reference_concept(term, semantic_type, n=1)[0]
embedder.identify_target_concept(term, reference, 363698007, n=5)  # likely finding sites
```

## NumPy or FAISS

Choose how to search with `index`, when creating the `SnomedEmbedder`:

| `index` | Results | Best for |
|---|---|---|
| `"auto"` (default) | exact | FAISS if it is installed, NumPy otherwise |
| `"numpy"` | exact | no extra installation |
| `"faiss"` | exact | searching for many terms at once |
| `"faiss:HNSW32"` | approximate | very fast searches for a few similar concepts |

For one term at a time, `"numpy"` and `"faiss"` have similar speed. Approximate indexes miss some
results, and many when asked for a long list, so avoid them for postcoordination.
[`benchmarks/search.py`](https://github.com/JavierCastellD/snomedkit/blob/main/benchmarks/search.py)
compares the speed on your computer.

`build_index` creates these indexes for any dictionary of embeddings, without `SnomedEmbedder`. All
classes and functions are described in the [embeddings reference](reference/embeddings.md).

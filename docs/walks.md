# Walks

A walk starts at a concept and follows its relationships. It alternates concepts and relationship
types:

```python
from snomedkit.walks import create_walk_corpus, sct_concept_walk, snomed_walks

sct_concept_walk(snomed, 22298006, depth=1)
# [(22298006, 116680003, 251061000), (22298006, 116676008, 55641003), ...]
```

`depth` is the number of relationships to follow. To get the walks of every concept:

```python
for walk in snomed_walks(snomed, depth=1):
    ...
```

## Create a training corpus

`create_walk_corpus` writes the walks as sentences, to train models such as FastText:

```python
create_walk_corpus(snomed, "corpus.txt", uri_depth=2, word_depth=1, seed=0)
```

It writes three kinds of sentences, and you can turn each one off:

| Sentences | Example | Turn off with |
|---|---|---|
| IDs | `22298006 116680003 251061000` | `do_uri_walks=False` |
| Descriptions | `Heart attack 116680003 Myocardial necrosis` | `do_word_walks=False` |
| Descriptions and one ID | `Heart attack 116680003 251061000` | `do_mix_walks=False` |

Every combination of descriptions is a sentence, so the corpus grows quickly with `word_depth`. For
the International Edition, there are about 5 million sentences of descriptions with `word_depth=1`
and 28 million with `word_depth=2`. Use `concepts` to limit the walks to some concepts.

All functions are described in the [walks reference](reference/walks.md).

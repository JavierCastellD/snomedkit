# snomedkit: SNOMED CT in Python

Load, navigate and search [SNOMED CT](https://www.snomed.org/) release files (RF2) in Python.

- **Look up concepts:** names, synonyms, semantic type, relationships.
- **Navigate the hierarchy:** ancestors and descendants, depth, shortest path.
- **Check the concept model (MRCM):** which relationships a concept can have, and with which values.
- **Search by similarity** with your own embedding model, and generate postcoordinated expressions
  ([Castell-Díaz et al., 2023](https://doi.org/10.1016/j.jbi.2023.104297)).
- **Create walks** on the SNOMED CT graph to train embedding models.

**[Documentation](https://javiercastelld.github.io/snomedkit/)**: guides and a reference of every
class and function.

## Installation

```bash
pip install snomedkit
```

To search for many terms at once faster, install the optional FAISS backend with
`pip install "snomedkit[faiss]"`.

`snomedkit` does **not** include any SNOMED CT content. You need your own copy of the International
Edition, which requires a licence (free of charge in SNOMED International member countries).
[How to get it](https://javiercastelld.github.io/snomedkit/getting-started/#download-snomed-ct).

## Usage

Load the release `.zip` file, without unzipping it:

```python
from snomedkit import Snomed

release = "SnomedCT_InternationalRF2_PRODUCTION_20260401T120000Z.zip"
snomed = Snomed.from_release(release)

mi = 22298006
snomed.get_fsn(mi)  # 'Myocardial infarction'
snomed.get_descriptions(mi)  # ['Myocardial infarction', 'Heart attack', ...]
snomed.get_ancestors(mi)  # every concept above it in the hierarchy
snomed.is_child_of(mi, 404684003)  # True: it is a Clinical finding
```

Check which relationships the concept model allows:

```python
from snomedkit import SnomedRulesFilter

rules = SnomedRulesFilter.from_release(snomed, release)
rules.is_in_valid_range(mi, 363698007, 80891009)  # True: its finding site can be the heart
```

Search with your own embedding model
([how to connect one](https://javiercastelld.github.io/snomedkit/embeddings/#connect-a-model)):

```python
from snomedkit.embeddings import SnomedEmbedder

embedder = SnomedEmbedder(snomed, model, rules_filter=rules)
embedder.get_most_similar_concept("heart attack", n=3)  # [(ID, similarity, name), ...]
embedder.get_postcoordinated_expression("bacterial pneumonia of right lung")
```

The documentation also covers
[national editions](https://javiercastelld.github.io/snomedkit/getting-started/#national-editions),
[inactive concepts](https://javiercastelld.github.io/snomedkit/getting-started/#inactive-concepts)
and [walks](https://javiercastelld.github.io/snomedkit/walks/).

## Citation

If you use the postcoordination in your research, please consider citing the paper that describes it:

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

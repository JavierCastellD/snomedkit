# snomedkit

Load, navigate and search [SNOMED CT](https://www.snomed.org/) release files (RF2) in Python.

> **Status:** early alpha, under active development. The API may still change.

`snomedkit` reads the RF2 files of a SNOMED CT release (concepts, descriptions, relationships,
text definitions and the MRCM attribute-range refset) and lets you:

- look up concepts: fully specified name, descriptions, semantic type, relationships;
- navigate the is-a hierarchy: top-level concept, ancestors and descendants, depth, shortest path;
- check domain and range constraints from the SNOMED CT concept model (MRCM);
- search concepts by embedding similarity and generate postcoordinated expressions with analogies
  ([Castell-Díaz et al., 2023](https://doi.org/10.1016/j.jbi.2023.104297)).

## Installation

```bash
pip install snomedkit
```

Embedding search works with NumPy alone. For faster search, install the optional FAISS backend:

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

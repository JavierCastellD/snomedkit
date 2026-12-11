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
or your National Release Centre, and unzip it anywhere on your computer.

`snomedkit` reads the **Snapshot** files of the release. In the unzipped folder
(`SnomedCT_InternationalRF2_PRODUCTION_<date>T<time>Z/`) these are:

| File | Location in the release | Required |
|---|---|---|
| `sct2_Concept_Snapshot_INT_<date>.txt` | `Snapshot/Terminology/` | yes |
| `sct2_Description_Snapshot-en_INT_<date>.txt` | `Snapshot/Terminology/` | yes |
| `sct2_Relationship_Snapshot_INT_<date>.txt` | `Snapshot/Terminology/` | yes |
| `sct2_TextDefinition_Snapshot-en_INT_<date>.txt` | `Snapshot/Terminology/` | no |
| `der2_ssccRefset_MRCMAttributeRangeSnapshot_INT_<date>.txt` | `Snapshot/Refset/Metadata/` | only for domain and range rules |

Descriptions and text definitions can also come from a national edition (for example, to work
with terms in another language). Concepts and relationships are always read from the
International Edition.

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

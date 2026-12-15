# Getting started

## Download SNOMED CT

`snomedkit` does **not** include any SNOMED CT content. You need your own copy of the SNOMED CT
International Edition in RF2 format.

Use of SNOMED CT requires a licence. It is free of charge in SNOMED International member countries
and can be obtained through your National Release Centre or the SNOMED International
[Member Licensing and Distribution Service (MLDS)](https://mlds.ihtsdotools.org/). Once your
licence is approved, download the International Edition release package (a `.zip` file) from MLDS
or your National Release Centre. You don't need to unzip it.

## Load a release

Give the `.zip` file or the unzipped folder. The files needed are found automatically:

```python
from snomedkit import Snomed

snomed = Snomed.from_release("SnomedCT_InternationalRF2_PRODUCTION_20260401T120000Z.zip")
snomed.get_fsn(22298006)  # 'Myocardial infarction'
```

Loading a full release takes some seconds. Continue with
[Navigating SNOMED CT](navigation.md) to see what you can do with it.

## National editions

To work in another language, also download your national edition and pass it as `extension`.
Concepts and relationships come from the International Edition; descriptions and text definitions
come from the national edition:

```python
snomed = Snomed.from_release(
    "SnomedCT_InternationalRF2_PRODUCTION_20260401T120000Z.zip",
    extension="SnomedCT_SpanishRelease-es_PRODUCTION_20260210T120000Z.zip",
)
snomed.get_fsn(22298006)  # 'infarto de miocardio'
snomed.get_semantic_type(22298006)  # 'trastorno'
```

- Semantic types are in the language of the descriptions (`trastorno` instead of `disorder`).
- If a package has descriptions in several languages, choose one with `language`, such as
  `language="fr"`.
- For best results, use the International Edition the national edition was built on. Otherwise you
  get a `ReleaseMismatchWarning`.
- Concepts without a description in the chosen language are kept, with an empty name and a
  `MissingDescriptionsWarning`.

## Inactive concepts

By default only active concepts are loaded, but `is_active` also recognises the inactive ones:

```python
snomed.is_active(22298006)  # True
snomed.is_active(100005)  # False: in the release, but inactive
```

To load them too, use `Snomed.from_release(release, add_inactive=True)`. Each concept then has its
status in `.active`. Inactive descriptions and relationships are also loaded, but the hierarchy
and the names of active concepts stay the same. Inactive concepts are outside the hierarchy: to see
their old parents, use `get_related_concepts`.

## Load specific files

You can also give the paths of the files yourself. All of them are in the `Snapshot` folder of the
release:

```python
snomed = Snomed(
    con_path="sct2_Concept_Snapshot_INT_<date>.txt",
    rel_path="sct2_Relationship_Snapshot_INT_<date>.txt",
    desc_path="sct2_Description_Snapshot-en_INT_<date>.txt",
    def_path="sct2_TextDefinition_Snapshot-en_INT_<date>.txt",  # optional
)
```

| File | Folder | Needed for |
|---|---|---|
| `sct2_Concept_Snapshot_INT_<date>.txt` | `Snapshot/Terminology/` | loading |
| `sct2_Relationship_Snapshot_INT_<date>.txt` | `Snapshot/Terminology/` | loading |
| `sct2_Description_Snapshot-en_INT_<date>.txt` | `Snapshot/Terminology/` | loading |
| `sct2_TextDefinition_Snapshot-en_INT_<date>.txt` | `Snapshot/Terminology/` | text definitions (optional) |
| `der2_ssccRefset_MRCMAttributeRangeSnapshot_INT_<date>.txt` | `Snapshot/Refset/Metadata/` | [domain and range rules](rules.md) |

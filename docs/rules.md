# Domain and range rules

The SNOMED CT concept model (MRCM) defines which relationships a concept can have (the domain) and
which values each relationship accepts (the range). `SnomedRulesFilter` reads those rules from the
International Edition:

```python
from snomedkit import Snomed, SnomedRulesFilter

release = "SnomedCT_InternationalRF2_PRODUCTION_20260401T120000Z.zip"
snomed = Snomed.from_release(release)
rules = SnomedRulesFilter.from_release(snomed, release)
```

```python
mi, finding_site, heart = 22298006, 363698007, 80891009

rules.get_possible_relations(mi)  # relationship types a myocardial infarction can have
rules.get_relations(mi, heart)  # [363698007]: those that can point to the heart
rules.get_ranges(mi, finding_site)  # [442083009] (Anatomical or acquired body structure)
rules.is_in_valid_range(mi, finding_site, heart)  # True
rules.is_in_valid_range(mi, finding_site, mi)  # False: not a body structure
```

To check a value, use `is_in_valid_range` rather than `get_ranges`: some rules accept a concept and
everything below it, others only the concepts below it, or only the concept itself.

## Precoordinated and postcoordinated content

Some rules differ between the concepts of a release (precoordinated) and the expressions you build
yourself (postcoordinated). All rules are used by default. Choose one set with `content`:

```python
rules = SnomedRulesFilter.from_release(snomed, release, content="postcoordinated")
```

If you have the rules file on its own, use `SnomedRulesFilter(snomed, path)`. All methods are
described in the [SnomedRulesFilter reference](reference/rules.md).

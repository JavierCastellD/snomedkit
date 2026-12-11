"""SNOMED CT identifiers used across the package."""

#: Description type of a fully specified name.
FULLY_SPECIFIED_NAME_ID = 900000000000003001
#: The |Is a| relationship type.
IS_A_ID = 116680003
#: |SNOMED CT Concept|, root of the whole hierarchy.
ROOT_CONCEPT = 138875005
#: |SNOMED CT Model Component|, root of the metadata hierarchy.
METADATA_ROOT = 900000000000441003
#: The International Edition's core module (|SNOMED CT core module|).
INTERNATIONAL_CORE_MODULE = 900000000000207008

#: The 19 top-level concepts (direct children of the root), including the metadata root.
TOP_CONCEPTS = (
    123037004,  # Body structure
    404684003,  # Clinical finding
    308916002,  # Environment or geographical location
    272379006,  # Event
    363787002,  # Observable entity
    410607006,  # Organism
    373873005,  # Pharmaceutical / biologic product
    78621006,  # Physical force
    260787004,  # Physical object
    71388002,  # Procedure
    362981000,  # Qualifier value
    419891008,  # Record artifact
    243796009,  # Situation with explicit context
    48176007,  # Social context
    370115009,  # Special concept
    123038009,  # Specimen
    254291000,  # Staging and scales
    105590001,  # Substance
    METADATA_ROOT,  # SNOMED CT Model Component
)

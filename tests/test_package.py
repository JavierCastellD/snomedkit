import re

import snomedkit


def test_version_is_pep440() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+((a|b|rc)\d+)?", snomedkit.__version__)


def test_embeddings_subpackage_imports() -> None:
    import snomedkit.embeddings  # noqa: F401

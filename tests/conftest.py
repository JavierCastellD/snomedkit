import zipfile
from pathlib import Path

import pytest

from snomedkit import Snomed

FIXTURES = Path(__file__).parent / "fixtures"
#: A made-up International Edition (release date 20260101).
MINI_RF2 = FIXTURES / "mini_rf2"
#: A made-up Spanish extension built on it: Spanish terms only, none for concept 1000002.
MINI_EXTENSION = FIXTURES / "mini_rf2_extension"


@pytest.fixture(scope="session")
def snomed() -> Snomed:
    return Snomed.from_release(MINI_RF2)


def zip_folder(folder: Path, zip_path: Path) -> Path:
    """Zip the contents of ``folder`` the way release packages are zipped."""
    with zipfile.ZipFile(zip_path, "w") as archive:
        for path in sorted(folder.rglob("*")):
            archive.write(path, path.relative_to(folder).as_posix())
    return zip_path

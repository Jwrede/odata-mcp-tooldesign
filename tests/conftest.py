import os
from pathlib import Path

import pytest

from omt.capserver import CAP_DIR, CapServer


@pytest.fixture()
def cap():
    if not (CAP_DIR / "node_modules" / ".bin" / "cds-serve").exists():
        if os.environ.get("OMT_REQUIRE_CAP") == "1":
            raise RuntimeError("CAP not installed (npm ci in cap/)")
        pytest.skip("CAP not installed")
    with CapServer() as c:
        yield c


ROOT = Path(__file__).resolve().parent.parent

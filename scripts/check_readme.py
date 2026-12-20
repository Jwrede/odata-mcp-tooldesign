"""Fail if the tables between the results markers in README.md differ from `omt report`."""

import sys
from pathlib import Path

readme = (Path(__file__).resolve().parent.parent / "README.md").read_text()
start, end = "<!-- results:start -->\n", "<!-- results:end -->"
block = readme.split(start, 1)[1].split(end, 1)[0]
want = Path(sys.argv[1]).read_text()
if block.strip() != want.strip():
    print("README tables differ from omt report; run: python scripts/update_readme.py")
    sys.exit(1)
print("README tables match")

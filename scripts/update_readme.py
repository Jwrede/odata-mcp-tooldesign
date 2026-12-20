"""Write `omt report` between the results markers in README.md."""

from pathlib import Path

from omt.report import report

p = Path(__file__).resolve().parent.parent / "README.md"
s = p.read_text()
start, end = "<!-- results:start -->\n", "<!-- results:end -->"
head, rest = s.split(start, 1)
p.write_text(head + start + report(p.parent / "results") + rest[rest.index(end):])

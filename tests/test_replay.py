"""Replay of recorded agent runs against fresh CAP services gives the committed results."""

import json

import pytest

from conftest import ROOT
from omt.measure import measure


@pytest.mark.parametrize("setup", ["generated", "curated"])
def test_replay_matches_committed_results(cap, tmp_path, setup):
    committed = [json.loads(x) for x in (ROOT / "results" / "runs.jsonl").read_text().splitlines()]
    want = [r for r in committed if r["setup"] == setup and r["task"] in ("T04", "T14", "T15")]
    if not want:
        pytest.skip("no committed results")
    rows = measure("replay", [setup], sorted({r["model"] for r in want}), reps=max(r["rep"] for r in want), workers=4,
                   out=tmp_path, tasks=["T04", "T14", "T15"])
    key = lambda r: (r["model"], r["task"], r["rep"])  # noqa: E731
    assert sorted(rows, key=key) == sorted(want, key=key)

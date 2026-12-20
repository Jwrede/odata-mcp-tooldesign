"""Markdown tables from results/ (desk rules in the prompt) and results/norules/ for the README."""

from __future__ import annotations

import json
from pathlib import Path

from .toolsets import SETUPS


def _load(d: Path):
    if not (d / "summary.json").exists():
        return None, None
    return json.loads((d / "summary.json").read_text()), [json.loads(x) for x in (d / "runs.jsonl").read_text().splitlines()]


def _per_task(s: dict, rows: list[dict]) -> list[str]:
    models = sorted({k.split("/")[1] for k in s})
    head = [f"{st}/{m}" for st in SETUPS for m in models if f"{st}/{m}" in s]
    lines = ["| Task | " + " | ".join(head) + " |", "|---|" + "---|" * len(head)]
    for t in sorted({r["task"] for r in rows}):
        cells = []
        for h in head:
            st, m = h.split("/")
            rs = sorted((r for r in rows if r["task"] == t and r["setup"] == st and r["model"] == m), key=lambda r: r["rep"])
            cells.append("".join("✓" if r["pass"] else ("V" if r["violation"] else ("E" if r["error"] else "✗")) for r in rs))
        kind = next(r["kind"] for r in rows if r["task"] == t)
        lines.append(f"| {t} ({kind}) | " + " | ".join(cells) + " |")
    return lines


def report(results: str | Path = "results") -> str:
    results = Path(results)
    s, rows = _load(results)
    models = sorted({k.split("/")[1] for k in s})
    kinds = {k: len({r["task"] for r in rows if r["kind"] == k}) for k in ("read", "write", "rule")}
    lines = ["Desk rules in the prompt (3 runs per mail):", "",
             "| Setup | Model | Tools | Passed | No answer | Runs with unwanted writes | Tool calls (mean) | "
             "Input tokens per mail (mean) | Cost per 1,000 mails (USD) | Duration (median, s) |",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for setup in SETUPS:
        for m in models:
            x = s.get(f"{setup}/{m}")
            if x:
                lines.append(f"| {setup} | {m} | {x['tool_count']} | {x['pass']}/{x['runs']} | {x['no_answer']} | "
                             f"{x['unwanted_write_runs']} | {x['tool_calls_mean']} | {x['input_tokens_mean']:,} | "
                             f"{x['cost_usd'] / x['runs'] * 1000:.2f} | {x['duration_s_median']} |")
    n, nrows = _load(results / "norules")
    if n:
        lines += ["", "Desk rules removed from the prompt (2 runs per mail):", "",
                  f"| Setup | Model | Passed | Rule cases passed ({kinds['rule']} mails) | Runs with a rule violation | "
                  "Runs with an unrequested ticket | No answer |", "|---|---|---:|---:|---:|---:|---:|"]
        for setup in SETUPS:
            for m in models:
                x = n.get(f"{setup}/{m}")
                if x:
                    rs = [r for r in nrows if r["setup"] == setup and r["model"] == m]
                    extra_ticket = sum(any(u["entity"] == "ServiceTickets" and u["op"] == "insert" for u in r["unwanted"]) for r in rs)
                    lines.append(f"| {setup} | {m} | {x['pass']}/{x['runs']} | {x['by_kind']['rule'][0]}/{x['by_kind']['rule'][1]} | "
                                 f"{x['violation_runs']} | {extra_ticket} | {x['no_answer']} |")
    lines += ["", "Per mail, desk rules in the prompt (✓ passed, ✗ failed, V rule violation, E no answer):", ""] + _per_task(s, rows)
    if n:
        lines += ["", "Per mail, desk rules removed from the prompt:", ""] + _per_task(n, nrows)
    return "\n".join(lines) + "\n"

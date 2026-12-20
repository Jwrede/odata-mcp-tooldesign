"""omt: measure, report, show, tools."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .measure import ROOT, measure, tool_stats
from .report import report
from .toolsets import SETUPS


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="omt", description="MCP tool design for an OData ERP agent, measured")
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure", help="run (replay or record) and grade all combinations")
    m.add_argument("--mode", choices=["replay", "record"], default="replay")
    m.add_argument("--setup", action="append", choices=list(SETUPS))
    m.add_argument("--model", action="append")
    m.add_argument("--task", action="append")
    m.add_argument("--reps", type=int, default=3)
    m.add_argument("--workers", type=int, default=6)
    m.add_argument("--effort")
    m.add_argument("--variant", choices=["rules", "norules"], default="rules",
                   help="norules: the same agent without the desk rules in the prompt (results under <out>/norules)")
    m.add_argument("--out", default=str(ROOT / "results"))
    r = sub.add_parser("report", help="README tables from results/")
    r.add_argument("--results", default=str(ROOT / "results"))
    s = sub.add_parser("show", help="print one recorded run")
    s.add_argument("setup")
    s.add_argument("model")
    s.add_argument("task")
    s.add_argument("--rep", type=int, default=1)
    s.add_argument("--variant", choices=["rules", "norules"], default="rules")
    sub.add_parser("tools", help="tool count and definition size per setup")
    a = p.parse_args(argv)
    if a.cmd == "measure":
        out = Path(a.out) / "norules" if a.variant == "norules" else Path(a.out)
        rows = measure(a.mode, a.setup, a.model, a.reps, a.workers, out, effort=a.effort, tasks=a.task, variant=a.variant)
        print(f"{len(rows)} runs, {sum(r['pass'] for r in rows)} passed -> {out}")
    elif a.cmd == "report":
        print(report(a.results), end="")
    elif a.cmd == "tools":
        print(json.dumps(tool_stats(), indent=1))
    else:
        base = ROOT / "recordings" / ("norules" if a.variant == "norules" else "")
        rec = json.loads((base / a.setup / a.model / f"{a.task}.r{a.rep}.json").read_text())
        for c in rec["tool_calls"]:
            res = json.dumps(c["result"], ensure_ascii=False)
            print(f"-> {c['tool']} {json.dumps(c['args'], ensure_ascii=False)}\n   {'ERROR ' if c['error'] else ''}"
                  f"{res[:400]}{' ...' if len(res) > 400 else ''}")
        print(json.dumps(rec["output"], indent=1, ensure_ascii=False))
        print(f"cost {rec['cost_usd']} USD, {rec['duration_ms']} ms, usage {rec['usage']}")


if __name__ == "__main__":
    main()

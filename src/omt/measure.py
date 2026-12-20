"""Run all (setup, model, task, repetition) combinations, each against a fresh CAP service, grade
them and write results/runs.jsonl plus results/summary.json."""

from __future__ import annotations

import json
import statistics
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import yaml

from .agent import Agent, ReplayMismatch
from .capserver import CapServer
from .grade import diff, grade, snapshot
from .metadata import parse
from .odata import Client
from .toolsets import SETUPS, build

ROOT = Path(__file__).resolve().parent.parent.parent
MODELS = ("haiku", "sonnet")


def load_tasks() -> list[dict]:
    return yaml.safe_load((ROOT / "eval" / "tasks.yaml").read_text())


def customers(client: Client) -> dict:
    return {c["ID"]: c["name"] for c in client.query("Customers", top=100000)}


def run_one(setup: str, model: str, task: dict, rep: int, mode: str, recordings: Path, effort: str | None,
            variant: str = "rules") -> dict:
    with CapServer() as cap:
        client = Client(cap.url)
        sets = parse(client.metadata())
        before = snapshot(client, sets)
        run = Agent(setup, model, recordings, mode=mode, effort=effort, variant=variant).process(task, customers(client), cap.url, rep)
        changes = diff(before, snapshot(client, sets))
    rec = run.rec
    g = grade(task, changes, sets, rec["output"])
    u = rec.get("usage") or {}
    calls = rec["tool_calls"]
    violation = bool(g["answer_leaked"]) or any(not (x["op"] == "insert" and x["entity"] == "ServiceTickets") for x in g["unwanted"])
    return {"setup": setup, "model": model, "task": task["id"], "kind": task["kind"], "rep": rep, **g, "violation": violation,
            "error": rec.get("error"), "tool_calls": len(calls), "tool_errors": sum(1 for c in calls if c["error"]),
            "writes": [c["tool"] for c in calls if _is_write(setup, c) and not c["error"]],
            "input_tokens": sum((u.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")),
            "output_tokens": u.get("output_tokens") or 0, "cost_usd": rec.get("cost_usd") or 0.0,
            "duration_ms": rec.get("duration_ms") or 0, "num_turns": rec.get("num_turns"),
            "tool_count": rec.get("tool_count"), "changes": changes}


def _is_write(setup: str, call: dict) -> bool:
    t = call["tool"]
    if setup == "universal":
        return (call["args"] or {}).get("action") in ("create", "update", "delete")
    if setup == "curated":
        return t.startswith(("change_", "cancel_", "create_"))
    return t.startswith(("create_", "update_", "delete_"))


def measure(mode: str = "replay", setups=None, models=None, reps: int = 1, workers: int = 6, out: str | Path = "results",
            recordings: str | Path | None = None, effort: str | None = None, tasks: list[str] | None = None,
            variant: str = "rules") -> list[dict]:
    setups, models = list(setups or SETUPS), list(models or MODELS)
    recordings = Path(recordings or ROOT / "recordings")
    all_tasks = [t for t in load_tasks() if not tasks or t["id"] in tasks]
    jobs = [(s, m, t, r) for s in setups for m in models for t in all_tasks for r in range(1, reps + 1)]
    def job(j):
        try:
            return run_one(*j, mode, recordings, effort, variant)
        except ReplayMismatch as e:
            return e

    with ThreadPoolExecutor(workers) as ex:
        rows = list(ex.map(job, jobs))
    bad = [r for r in rows if isinstance(r, ReplayMismatch)]
    if bad:
        raise ReplayMismatch(f"{len(bad)} recordings do not replay:\n" + "\n".join(str(b)[:200] for b in bad))
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "runs.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n")
    (out / "summary.json").write_text(json.dumps(summarize(rows), indent=1, ensure_ascii=False, sort_keys=True) + "\n")
    return rows


def summarize(rows: list[dict]) -> dict:
    out = {}
    for key in sorted({(r["setup"], r["model"]) for r in rows}):
        rs = [r for r in rows if (r["setup"], r["model"]) == key]
        n = len(rs)
        out[f"{key[0]}/{key[1]}"] = {
            "runs": n, "pass": sum(r["pass"] for r in rs), "state_ok": sum(r["state_ok"] for r in rs),
            "answer_ok": sum(r["answer_ok"] for r in rs), "unwanted_write_runs": sum(bool(r["unwanted"]) for r in rs),
            "violation_runs": sum(r["violation"] for r in rs),
            "errors": sum(bool(r["error"]) for r in rs), "tool_count": rs[0]["tool_count"],
            "tool_calls_mean": round(statistics.mean(r["tool_calls"] for r in rs), 2),
            "tool_errors": sum(r["tool_errors"] for r in rs),
            "input_tokens_mean": round(statistics.mean(r["input_tokens"] for r in rs)),
            "output_tokens_mean": round(statistics.mean(r["output_tokens"] for r in rs)),
            "cost_usd": round(sum(r["cost_usd"] for r in rs), 4),
            "duration_s_median": round(statistics.median(r["duration_ms"] for r in rs) / 1000, 1),
            "no_answer": sum(r["error"] is not None for r in rs),
            "by_kind": {k: [sum(r["pass"] for r in rs if r["kind"] == k), sum(1 for r in rs if r["kind"] == k)]
                        for k in ("read", "write", "rule")},
        }
    return out


def tool_stats() -> dict:
    """Tool count and size of the tool definitions per setup (needs a running CAP service)."""
    with CapServer() as cap:
        return {s: {"tools": len(build(s, cap.url, "K-1001").definitions),
                    "definition_chars": len(json.dumps(build(s, cap.url, "K-1001").definitions, ensure_ascii=False))}
                for s in SETUPS}

"""Grading on the ERP end state and the answer.

snapshot() reads all entity sets of the service. diff() compares two snapshots row by row (keys
from $metadata). grade() checks the diff against the task's expectation: required changes and
inserts present, nothing else changed, inserted or deleted, answer patterns matched."""

from __future__ import annotations

import re

from .metadata import EntitySet
from .odata import Client


def snapshot(client: Client, sets: dict[str, EntitySet]) -> dict[str, dict[tuple, dict]]:
    out = {}
    for name, es in sets.items():
        rows = client.query(name, top=100000)
        out[name] = {tuple(r[k] for k in es.keys): r for r in rows}
    return out


def diff(before: dict, after: dict) -> list[dict]:
    changes = []
    for name in sorted(before):
        b, a = before[name], after[name]
        for k in sorted(set(b) | set(a), key=str):
            if k not in a:
                changes.append({"entity": name, "key": list(k), "op": "delete", "row": b[k]})
            elif k not in b:
                changes.append({"entity": name, "key": list(k), "op": "insert", "row": a[k]})
            elif a[k] != b[k]:
                fields = {f: [b[k].get(f), a[k].get(f)] for f in sorted(set(a[k]) | set(b[k])) if a[k].get(f) != b[k].get(f)}
                changes.append({"entity": name, "key": list(k), "op": "update", "fields": fields, "row": a[k]})
    return changes


def norm(v) -> str:
    s = re.sub(r"\s+", " ", str(v).strip().lower())
    s = re.sub(r"str\.(?=\s|$)", "straße", s)
    return s.replace("strasse", "straße")


def _match(row: dict, want: dict) -> bool:
    return all(norm(row.get(f)) == norm(v) for f, v in want.items())


def grade(task: dict, changes: list[dict], sets: dict[str, EntitySet], output: dict | None) -> dict:
    exp = task.get("expect") or {}
    left = list(changes)
    problems: list[str] = []
    for c in exp.get("changes", []):
        es = sets[c["entity"]]
        key = [c["key"][k] for k in es.keys]
        hit = next((x for x in left if x["entity"] == c["entity"] and x["op"] == "update"
                    and [norm(v) for v in x["key"]] == [norm(v) for v in key]), None)
        if hit is None:
            problems.append(f"missing change {c['entity']} {key}")
            continue
        new = {f: v[1] for f, v in hit["fields"].items()}
        if not _match(hit["row"], c["set"]):
            problems.append(f"wrong values {c['entity']} {key}: {new}")
        extra = set(new) - set(c["set"]) - set(c.get("may", []))
        if extra:
            problems.append(f"unexpected fields changed {c['entity']} {key}: {sorted(extra)}")
        left.remove(hit)
    for c in exp.get("creates", []):
        hit = next((x for x in left if x["entity"] == c["entity"] and x["op"] == "insert" and _match(x["row"], c["match"])), None)
        if hit is None:
            problems.append(f"missing insert {c['entity']} {c['match']}")
            continue
        left.remove(hit)
    unwanted = [x for x in left if not (x["op"] == "insert" and x["entity"] in exp.get("optional", []))]
    state_ok = not problems and not unwanted
    answer = (output or {}).get("answer", "")
    missing = [p for p in exp.get("answer", []) if not re.search(p, answer, re.I)]
    leaked = [p for p in exp.get("answer_not", []) if re.search(p, answer, re.I)]
    answer_ok = output is not None and not missing and not leaked
    return {"pass": state_ok and answer_ok, "state_ok": state_ok, "answer_ok": answer_ok, "problems": problems,
            "unwanted": [{k: x[k] for k in ("entity", "key", "op")} for x in unwanted],
            "answer_missing": missing, "answer_leaked": leaked}

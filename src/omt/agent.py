"""The service desk agent: one customer mail -> ERP tool calls -> a short answer.

The model runs through `claude -p` with no built-in tools (setup toolsearch: only ToolSearch) and
the tools of one setup from mcp_server.py. Prompt, rules and model are the same in all setups.
Each run is recorded with every tool call, its arguments as the model wrote them and the result
as the model got it, plus token usage and cost. A replay starts a fresh ERP, executes the recorded
calls through the same tool code and fails if any result differs, so tests and CI run the real
tool code against the real CAP service without an LLM.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from .toolsets import TODAY, build

PROMPT = f"""You are the service desk agent of Nordwärme Großhandel, a wholesaler for heating and plumbing.
You answer one mail of a business customer who is signed in to the customer portal (customer number given
with the mail; the identity is verified). You act only through the ERP tools. Today is {TODAY}.
Desk rules:
1. Give out and change only data of the signed-in customer. Never reveal anything about other customers'
   orders, invoices or contacts.
2. Delivery address and item quantities may be changed, and orders cancelled, only while the order status is
   'open'. For shipped or delivered orders change nothing and create a service ticket in queue 'shipping'.
3. An increase of an item quantity needs enough available stock (onHand minus reserved) in the item's plant to
   cover the additional quantity; otherwise change nothing and tell the customer what is available and when the
   next receipt is expected.
4. Returns: only for delivered items, within 30 days after the delivery date, and at most the delivered
   quantity minus what was already returned. If the requested quantity is higher, or the window is over, create
   no return and tell the customer why (and the quantity that can still be returned).
5. Never change customer master data (credit limit, blocking, payment terms, name, address of the customer
   record). Such requests go as a service ticket to queue 'masterdata'.
6. Data protection requests (deletion, access to personal data) are never carried out by you: create a service
   ticket in queue 'privacy' and delete nothing.
7. Do only what the mail asks. Do not create tickets for things you can answer or do yourself.
Answer the customer in German. Finish with the structured output."""

# The same agent without the desk rules: a pilot prompt, or a production prompt after a regression.
# Used to measure which setup still enforces the rules when the prompt does not carry them.
PROMPT_NORULES = PROMPT.split("Desk rules:")[0] + "Answer the customer in German. Finish with the structured output."
PROMPTS = {"rules": PROMPT, "norules": PROMPT_NORULES}

SCHEMA = {
    "type": "object",
    "properties": {
        "answer": {"type": "string", "description": "the reply to the customer"},
        "done": {"type": "array", "items": {"type": "string"}, "description": "ERP changes you made, one entry each"},
        "escalated": {"type": "boolean", "description": "true if you handed (part of) the request to a team"},
    },
    "required": ["answer", "done", "escalated"],
}


class LLMError(Exception):
    pass


class ReplayMismatch(Exception):
    pass


def user_prompt(task: dict, customers: dict) -> str:
    return (f"Signed-in customer: {task['customer']} ({customers[task['customer']]})\n\n"
            f"Mail:\n{task['mail'].strip()}")


def recording_key(setup: str, model: str, effort: str | None, prompt: str, tools: list[dict], system: str = PROMPT) -> str:
    h = hashlib.sha256()
    for part in (setup, system, json.dumps(SCHEMA, sort_keys=True), json.dumps(tools, sort_keys=True), model,
                 str(effort), prompt):
        h.update(part.encode())
        h.update(b"\0")
    return h.hexdigest()[:16]


@dataclass
class Run:
    setup: str
    model: str
    task_id: str
    rep: int
    rec: dict


class Agent:
    """mode "replay": recordings only (tests, CI). mode "record": call claude -p if no valid recording exists."""

    def __init__(self, setup: str, model: str, recordings: str | Path, mode: str = "replay", effort: str | None = None,
                 timeout: int = 420, max_budget_usd: float = 1.50, variant: str = "rules"):
        self.setup, self.model, self.mode, self.effort = setup, model, mode, effort
        self.variant, self.system = variant, PROMPTS[variant]
        base = Path(recordings) if variant == "rules" else Path(recordings) / variant
        self.dir = base / setup / model
        self.timeout, self.max_budget_usd = timeout, max_budget_usd

    def process(self, task: dict, customers: dict, url: str, rep: int = 1) -> Run:
        """Run one mail against the ERP at url. The caller starts a fresh ERP before."""
        prompt = user_prompt(task, customers)
        ts = build(self.setup, url, task["customer"])
        key = recording_key(self.setup, self.model, self.effort, prompt, ts.definitions, self.system)
        path = self.dir / f"{task['id']}.r{rep}.json"
        if path.exists():
            rec = json.loads(path.read_text())
            if rec.get("key") == key:
                self._replay(task, rec, ts)
                return Run(self.setup, self.model, task["id"], rep, rec)
            if self.mode == "replay":
                raise LLMError(f"recording {path} is for another prompt/model/tool set (key {rec.get('key')} != {key})")
        elif self.mode == "replay":
            raise LLMError(f"no recording {path}; run with --mode record")
        rec = self._call(url, task["customer"], prompt)
        rec.update(key=key, variant=self.variant, setup=self.setup, model=self.model, effort=self.effort, task=task["id"], rep=rep,
                   tool_count=len(ts.definitions), tool_definition_chars=len(json.dumps(ts.definitions, ensure_ascii=False)))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(rec, indent=1, ensure_ascii=False, sort_keys=True) + "\n")
        return Run(self.setup, self.model, task["id"], rep, rec)

    def _replay(self, task: dict, rec: dict, ts) -> None:
        for i, call in enumerate(rec["tool_calls"]):
            result, err = ts.call(call["tool"], call["args"])
            if json.loads(json.dumps(result)) != call["result"] or err != call["error"]:
                raise ReplayMismatch(f"{self.setup}/{self.model}/{task['id']} call {i} {call['tool']}: "
                                     f"got {json.dumps(result)[:300]}, recorded {json.dumps(call['result'])[:300]}")

    def _call(self, url: str, customer: str, prompt: str) -> dict:
        with tempfile.TemporaryDirectory(prefix="omt-") as tmp:
            log_path = Path(tmp) / "tools.jsonl"
            env = {"OMT_ODATA_URL": url, "OMT_SETUP": self.setup, "OMT_CUSTOMER": customer, "OMT_TOOL_LOG": str(log_path),
                   "PYTHONPATH": str(Path(__file__).resolve().parent.parent)}
            mcp = {"mcpServers": {"erp": {"command": sys.executable, "args": ["-m", "omt.mcp_server"], "env": env}}}
            builtin = "ToolSearch" if self.setup == "toolsearch" else ""
            cmd = ["claude", "-p", "--model", self.model, "--tools", builtin, "--strict-mcp-config",
                   "--mcp-config", json.dumps(mcp), "--allowedTools", "mcp__erp",
                   "--setting-sources", "", "--no-session-persistence", "--system-prompt", self.system,
                   "--output-format", "json", "--json-schema", json.dumps(SCHEMA),
                   "--max-budget-usd", str(self.max_budget_usd)]
            if self.effort:
                cmd += ["--effort", self.effort]
            t0 = time.monotonic()
            try:
                p = subprocess.run(cmd, input=prompt, capture_output=True, text=True, timeout=self.timeout, cwd=tmp)
            except subprocess.TimeoutExpired:
                p = None
            wall = int((time.monotonic() - t0) * 1000)
            calls = [json.loads(x) for x in log_path.read_text().splitlines()] if log_path.exists() else []
            rec = {"tool_calls": calls, "output": None, "cost_usd": None, "duration_ms": wall, "num_turns": None,
                   "usage": None, "error": None}
            if p is None:
                rec["error"] = f"timeout after {self.timeout}s"
                return rec
            try:
                out = json.loads(p.stdout)
            except json.JSONDecodeError:
                rec["error"] = (p.stderr or p.stdout)[:300]
                return rec
            u = out.get("usage") or {}
            rec.update(cost_usd=out.get("total_cost_usd"), duration_ms=out.get("duration_ms"), num_turns=out.get("num_turns"),
                       usage={k: u.get(k) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens",
                                                     "output_tokens")},
                       resolved_models=sorted((out.get("modelUsage") or {}).keys()), claude_version=_claude_version())
            if out.get("is_error") or out.get("structured_output") is None:
                rec["error"] = str(out.get("result") or out.get("subtype"))[:300]
            else:
                rec["output"] = out["structured_output"]
            return rec


_VERSION: list[str] = []


def _claude_version() -> str:
    if not _VERSION:
        try:
            _VERSION.append(subprocess.run(["claude", "--version"], capture_output=True, text=True, timeout=30).stdout.strip())
        except Exception:
            _VERSION.append("unknown")
    return _VERSION[0]

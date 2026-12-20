"""MCP server (stdio, JSON-RPC 2.0, no SDK) exposing one setup's tools.

Environment (set by the operator, not by the model): OMT_ODATA_URL, OMT_SETUP, OMT_CUSTOMER (the
signed-in customer; only the curated setup uses it to scope its tools), OMT_TOOL_LOG (JSON lines,
every call with the result the model got)."""

from __future__ import annotations

import json
import os
import sys

from .toolsets import build

PROTOCOL_VERSION = "2025-06-18"


def handle(ts, msg: dict, log) -> dict | None:
    mid, method, params = msg.get("id"), msg.get("method"), msg.get("params") or {}
    if mid is None:
        return None
    if method == "initialize":
        result = {"protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {}},
                  "serverInfo": {"name": "odata-mcp-tooldesign", "version": "0.1.0"}}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": ts.definitions}
    elif method == "tools/call":
        name, args = params.get("name", ""), params.get("arguments") or {}
        res, err = ts.call(name, args)
        if log:
            log.write(json.dumps({"tool": name, "args": args, "result": res, "error": err}, ensure_ascii=False) + "\n")
            log.flush()
        result = {"content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}], "isError": err}
    else:
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unknown method {method}"}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main() -> None:
    env = os.environ
    ts = build(env["OMT_SETUP"], env["OMT_ODATA_URL"], env.get("OMT_CUSTOMER", ""))
    log = open(env["OMT_TOOL_LOG"], "a", encoding="utf-8") if env.get("OMT_TOOL_LOG") else None
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            resp = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            resp = handle(ts, msg, log)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()

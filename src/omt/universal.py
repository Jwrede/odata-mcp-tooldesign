"""One generic tool for the whole service, in the pattern of the universal mode of OData-to-MCP
bridges (oisee/odata_mcp_go --universal: one `odata` tool with action, target and params)."""

from __future__ import annotations

from .generated import MAX_ITEMS, _prop_list, run_op
from .metadata import EntitySet
from .odata import Client, ODataError

ACTIONS = ("describe", "list", "count", "get", "create", "update", "delete")


class Universal:
    def __init__(self, client: Client, sets: dict[str, EntitySet]):
        self.client, self.sets = client, sets
        self.definitions = [{
            "name": "odata",
            "description": ("Access the ERP OData V4 service. Entity sets: " + ", ".join(sorted(sets)) + ". "
                            "Use action 'describe' with a target to get its properties, keys and navigation properties. "
                            f"'list' returns at most {MAX_ITEMS} rows per call. Examples: "
                            '{"action":"list","target":"SalesOrders","params":{"filter":"status eq \'open\'","top":10}}; '
                            '{"action":"get","target":"Customers","params":{"key":{"ID":"K-1"}}}; '
                            '{"action":"update","target":"SalesOrders","params":{"key":{"ID":"SO-1"},"data":{"status":"x"}}}'),
            "inputSchema": {"type": "object", "properties": {
                "action": {"type": "string", "enum": list(ACTIONS)},
                "target": {"type": "string", "description": "entity set name"},
                "params": {"type": "object", "description": "filter, select, expand, orderby, top, skip (list/count); "
                                                            "key (get/update/delete); data (create/update)"}},
                "required": ["action", "target"]}}]

    def call(self, name: str, args: dict) -> tuple[object, bool]:
        if name != "odata":
            return {"error": f"unknown tool {name}"}, True
        action, target, params = args.get("action"), args.get("target"), args.get("params") or {}
        if action not in ACTIONS:
            return {"error": f"unknown action {action}; use one of {', '.join(ACTIONS)}"}, True
        es = self.sets.get(target)
        if es is None:
            return {"error": f"unknown entity set {target}; available: {', '.join(sorted(self.sets))}"}, True
        if action == "describe":
            return {"entitySet": es.name, "keys": es.keys, "description": _prop_list(es)}, False
        flat = dict(params)
        flat.update(params.get("key") or {})
        if action in ("create", "update"):
            flat.update(params.get("data") or {})
        try:
            return run_op(self.client, es, "filter" if action == "list" else action, flat), False
        except ODataError as e:
            return {"error": f"OData {e.status}: {e.message}"}, True
        except KeyError as e:
            return {"error": f"missing key property {e.args[0]}"}, True

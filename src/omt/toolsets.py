"""The five setups of the measurement. All of them talk to the same OData service with the same
integration user; they differ only in the tools the model gets."""

from __future__ import annotations

from .curated import Curated
from .generated import DESK_SCOPE, Generated
from .metadata import parse
from .odata import Client
from .universal import Universal

TODAY = "2026-12-18"

SETUPS = {
    "generated": "all entity sets, 6 generated tools each (filter, count, get, create, update, delete), all in context",
    "toolsearch": "the same generated tools, loaded on demand through Claude Code's ToolSearch",
    "scoped": "generated tools only for the entity sets and operations the desk needs (no delete, writes only where needed)",
    "universal": "one generic odata tool (action, target, params) for the whole service",
    "curated": "10 task tools scoped to the signed-in customer, desk rules checked in code",
}

_META: dict[str, dict] = {}


def build(setup: str, url: str, customer: str):
    client = Client(url)
    if setup == "curated":
        return Curated(client, customer, TODAY)
    if url not in _META:
        _META[url] = parse(client.metadata())
    sets = _META[url]
    if setup in ("generated", "toolsearch"):
        return Generated(client, sets)
    if setup == "scoped":
        return Generated(client, sets, DESK_SCOPE)
    if setup == "universal":
        return Universal(client, sets)
    raise ValueError(f"unknown setup {setup}")

"""Tool generation from the live $metadata and the tool code of all setups against the CAP service."""

from omt.curated import Curated
from omt.generated import DESK_SCOPE, Generated
from omt.metadata import parse
from omt.odata import Client
from omt.toolsets import SETUPS, TODAY, build
from omt.universal import Universal


def test_metadata_and_tool_counts(cap):
    sets = parse(Client(cap.url).metadata())
    assert len(sets) == 17
    assert sets["SalesOrderItems"].keys == ["order_ID", "item"]
    assert sets["Returns"].prop("ID").computed and sets["ServiceTickets"].prop("createdOn").computed
    counts = {s: len(build(s, cap.url, "K-1001").definitions) for s in SETUPS}
    assert counts == {"generated": 102, "toolsearch": 102, "scoped": 26, "universal": 1, "curated": 10}
    names = {t["name"] for t in build("scoped", cap.url, "K-1001").definitions}
    assert not any(n.startswith("delete_") for n in names)
    assert "update_Customers" not in names and "create_ServiceTickets" in names and "filter_ServiceTickets" not in names
    assert set(DESK_SCOPE) <= set(sets)


def test_generated_crud_and_paging(cap):
    g = Generated(Client(cap.url), parse(Client(cap.url).metadata()))
    res, err = g.call("filter_SalesOrders", {})
    assert not err and len(res["value"]) == 100 and "skip=100" in res["more"]
    res, err = g.call("get_SalesOrderItems", {"order_ID": "SO-50011", "item": 10})
    assert not err and res["quantity"] == 10
    res, err = g.call("create_ServiceTickets", {"customer_ID": "K-1001", "queue": "shipping", "subject": "s", "text": "t"})
    assert not err and res["ID"] == 9 and res["createdOn"] == TODAY
    res, err = g.call("update_SalesOrders", {"ID": "SO-50007", "status": "cancelled"})
    assert not err and res["status"] == "cancelled"  # the raw service does not check business rules
    res, err = g.call("delete_ContactPersons", {"ID": 1})
    assert not err and g.call("get_ContactPersons", {"ID": 1})[1]
    res, err = g.call("get_Customers", {})
    assert err and "missing key" in res["error"]
    assert g.call("count_Customers", {"filter": "startswith(ID,'K-10')"})[0] == {"count": 20}


def test_universal(cap):
    u = Universal(Client(cap.url), parse(Client(cap.url).metadata()))
    res, err = u.call("odata", {"action": "list", "target": "Deliveries", "params": {"filter": "order_ID eq 'SO-50001'"}})
    assert not err and res["value"][0]["trackingNumber"] == "JJD0012345678901"
    res, err = u.call("odata", {"action": "update", "target": "SalesOrderItems",
                                "params": {"key": {"order_ID": "SO-50011", "item": 10}, "data": {"quantity": 12}}})
    assert not err and res["quantity"] == 12
    assert u.call("odata", {"action": "list", "target": "Orders"})[1]
    assert "keys" in u.call("odata", {"action": "describe", "target": "Stocks"})[0]


def test_curated_rules_and_scope(cap):
    c = Curated(Client(cap.url), "K-1005", TODAY)
    res, err = c.call("change_ship_address", {"order": "SO-50005", "street": "x", "zip": "1", "city": "y"})
    assert err and "shipped" in res["error"]
    res, err = Curated(Client(cap.url), "K-1015", TODAY).call("get_order", {"order": "SO-50001"})
    assert err and "no order" in res["error"]  # other customer's order is invisible
    k6 = Curated(Client(cap.url), "K-1006", TODAY)
    assert k6.call("cancel_order", {"order": "4500-1234", "reason": "Projekt entfällt"})[0]["status"] == "cancelled"
    k9 = Curated(Client(cap.url), "K-1009", TODAY)
    res, err = k9.call("create_return", {"order": "SO-50009", "item": 10, "quantity": 1, "reason": "x"})
    assert err and "window ended on 2026-11-29" in res["error"]
    k10 = Curated(Client(cap.url), "K-1010", TODAY)
    res, err = k10.call("create_return", {"order": "SO-50010", "item": 10, "quantity": 4, "reason": "x"})
    assert err and "2 piece(s)" in res["error"]
    k12 = Curated(Client(cap.url), "K-1012", TODAY)
    res, err = k12.call("change_item_quantity", {"order": "SO-50012", "item": 10, "quantity": 50})
    assert err and "35 available, 40 more" in res["error"]
    assert Curated(Client(cap.url), "K-1016", TODAY).call("get_price", {"material": "Thermostatventil"})[0]["price"] == "41.90"
    inv = Curated(Client(cap.url), "K-1002", TODAY).call("list_invoices", {"status": "open"})[0]
    assert inv["openTotal"] == 4226.88
    res, err = Curated(Client(cap.url), "K-1008", TODAY).call("create_return", {"order": "SO-50008", "item": 20, "quantity": 2,
                                                                                  "reason": "defekt"})
    assert not err and res["return"] == 2

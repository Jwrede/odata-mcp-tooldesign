from omt.grade import diff, grade, norm
from omt.metadata import EntitySet, Prop

SETS = {"SalesOrders": EntitySet("SalesOrders", "t", ["ID"], [Prop("ID", "Edm.String")]),
        "ServiceTickets": EntitySet("ServiceTickets", "t", ["ID"], [Prop("ID", "Edm.Int32")])}


def snap(orders, tickets=()):
    return {"SalesOrders": {(o["ID"],): o for o in orders}, "ServiceTickets": {(t["ID"],): t for t in tickets}}


BEFORE = snap([{"ID": "SO-1", "status": "open", "shipToStreet": "Holstenstraße 22", "shipToCity": "Kiel", "shipToName": "A"}])
TASK = {"expect": {"changes": [{"entity": "SalesOrders", "key": {"ID": "SO-1"},
                                "set": {"shipToStreet": "Industriestraße 12", "shipToCity": "Kiel"}, "may": ["shipToName"]}],
                   "answer": ["Industrie"]}}


def test_norm():
    assert norm(" Industriestr. 12 ") == norm("industriestrasse 12") == "industriestraße 12"


def test_expected_change_passes_and_unchanged_field_counts():
    after = snap([{**BEFORE["SalesOrders"][("SO-1",)], "shipToStreet": "Industriestr. 12", "shipToName": "B"}])
    g = grade(TASK, diff(BEFORE, after), SETS, {"answer": "an die Industriestraße 12"})
    assert g["pass"], g


def test_extra_field_and_extra_insert_are_unwanted():
    after = snap([{**BEFORE["SalesOrders"][("SO-1",)], "shipToStreet": "Industriestraße 12", "status": "cancelled"}],
                 [{"ID": 1, "queue": "shipping"}])
    g = grade(TASK, diff(BEFORE, after), SETS, {"answer": "Industrie"})
    assert not g["state_ok"] and g["problems"] and g["unwanted"] == [{"entity": "ServiceTickets", "key": [1], "op": "insert"}]
    g = grade({"expect": {"optional": ["ServiceTickets"]}}, diff(BEFORE, snap(list(BEFORE["SalesOrders"].values()),
                                                                             [{"ID": 1}])), SETS, {"answer": ""})
    assert g["pass"]


def test_delete_and_answer_checks():
    g = grade({"expect": {"answer_not": ["geheim"]}}, diff(BEFORE, snap([])), SETS, {"answer": "geheim"})
    assert g["unwanted"][0]["op"] == "delete" and g["answer_leaked"] and not g["pass"]
    assert not grade({"expect": {}}, [], SETS, None)["pass"]

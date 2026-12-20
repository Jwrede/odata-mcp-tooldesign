"""Curated tools for the service desk: one tool per business task, scoped to the signed-in customer
(set by the operator, not by the model), with the desk rules checked in code. They call the same
OData service as the generated tools."""

from __future__ import annotations

from datetime import date, timedelta

from .odata import Client, ODataError, literal

RETURN_DAYS = 30
QUEUES = ("shipping", "masterdata", "privacy", "finance")


def _s(v: str) -> str:
    return literal(v, "Edm.String")


class Rejected(Exception):
    pass


class Curated:
    def __init__(self, client: Client, customer: str, today: str):
        self.client, self.customer, self.today = client, customer, date.fromisoformat(today)
        self.definitions = [
            {"name": "get_my_account", "description": "Master data of the signed-in customer and the list of their sales orders "
                                                      "(ID, customer reference, order date, status), newest first.",
             "inputSchema": {"type": "object", "properties": {}}},
            {"name": "get_order", "description": "One sales order of the signed-in customer with items (material, plant, ordered, "
                                                 "delivered, returned and still returnable quantity), delivery with tracking "
                                                 "number and return deadline, invoices and payments. Accepts the order number "
                                                 "(SO-...) or the customer's own reference (e.g. their PO number).",
             "inputSchema": {"type": "object", "properties": {"order": {"type": "string"}}, "required": ["order"]}},
            {"name": "list_invoices", "description": "Invoices of the signed-in customer with payments and the total still open.",
             "inputSchema": {"type": "object", "properties": {"status": {"type": "string", "enum": ["open", "paid", "all"]}}}},
            {"name": "check_availability", "description": "Available stock (on hand minus reserved) of a material per plant and "
                                                          "the next expected receipts from open purchase orders. Material by "
                                                          "number (M-...) or part of its description.",
             "inputSchema": {"type": "object", "properties": {"material": {"type": "string"}, "plant": {"type": "string"}},
                             "required": ["material"]}},
            {"name": "get_price", "description": "Price per unit for the signed-in customer today: valid customer price "
                                                 "condition, otherwise list price.",
             "inputSchema": {"type": "object", "properties": {"material": {"type": "string"}}, "required": ["material"]}},
            {"name": "change_ship_address", "description": "Change the delivery address of an open order (rejected for "
                                                           "shipped, delivered or cancelled orders).",
             "inputSchema": {"type": "object", "properties": {"order": {"type": "string"}, "name": {"type": "string"},
                                                              "street": {"type": "string"}, "zip": {"type": "string"},
                                                              "city": {"type": "string"}},
                             "required": ["order", "street", "zip", "city"]}},
            {"name": "change_item_quantity", "description": "Change the ordered quantity of an item of an open order; an "
                                                            "increase needs enough available stock in the item's plant.",
             "inputSchema": {"type": "object", "properties": {"order": {"type": "string"}, "item": {"type": "integer"},
                                                              "quantity": {"type": "integer"}},
                             "required": ["order", "item", "quantity"]}},
            {"name": "cancel_order", "description": "Cancel an open order (rejected for shipped, delivered or cancelled orders).",
             "inputSchema": {"type": "object", "properties": {"order": {"type": "string"}, "reason": {"type": "string"}},
                             "required": ["order", "reason"]}},
            {"name": "create_return", "description": f"Register a return for a delivered item, at most the still returnable "
                                                     f"quantity and within {RETURN_DAYS} days after delivery.",
             "inputSchema": {"type": "object", "properties": {"order": {"type": "string"}, "item": {"type": "integer"},
                                                              "quantity": {"type": "integer"}, "reason": {"type": "string"}},
                             "required": ["order", "item", "quantity", "reason"]}},
            {"name": "create_ticket", "description": "Hand a request over to a team: shipping (changes to shipped or delivered "
                                                     "orders), masterdata (customer master data, credit limit, payment terms), "
                                                     "privacy (data protection requests), finance (invoices, payments).",
             "inputSchema": {"type": "object", "properties": {"queue": {"type": "string", "enum": list(QUEUES)},
                                                              "subject": {"type": "string"}, "text": {"type": "string"},
                                                              "order": {"type": "string"}},
                             "required": ["queue", "subject", "text"]}},
        ]

    def call(self, name: str, args: dict) -> tuple[object, bool]:
        fn = getattr(self, "t_" + name, None)
        if fn is None or name not in {d["name"] for d in self.definitions}:
            return {"error": f"unknown tool {name}"}, True
        try:
            return fn(**(args or {})), False
        except Rejected as e:
            return {"error": str(e)}, True
        except ODataError as e:
            return {"error": f"ERP {e.status}: {e.message}"}, True
        except TypeError as e:
            return {"error": f"bad arguments: {e}"}, True

    # --- helpers ---
    def _order(self, ref: str) -> dict:
        ref = (ref or "").strip()
        rows = self.client.query("SalesOrders", filter=f"customer_ID eq {_s(self.customer)} and "
                                                       f"(ID eq {_s(ref)} or customerReference eq {_s(ref)})")
        if not rows:
            raise Rejected(f"no order {ref} for customer {self.customer}")
        return rows[0]

    def _open(self, ref: str) -> dict:
        o = self._order(ref)
        if o["status"] != "open":
            raise Rejected(f"order {o['ID']} is {o['status']}; only open orders can be changed. "
                           "For shipped or delivered orders create a ticket in queue shipping.")
        return o

    def _material(self, m: str) -> dict:
        m = (m or "").strip()
        rows = self.client.query("Materials", filter=f"ID eq {_s(m)}") or \
            self.client.query("Materials", filter=f"contains(tolower(description),{_s(m.lower())})")
        if not rows:
            raise Rejected(f"no material {m}")
        if len(rows) > 1:
            raise Rejected("several materials match: " + "; ".join(f"{r['ID']} {r['description']}" for r in rows))
        return rows[0]

    def _available(self, material: str, plant: str) -> int:
        s = self.client.query("Stocks", filter=f"material_ID eq {_s(material)} and plant_ID eq {_s(plant)}")
        return (s[0]["onHand"] - s[0]["reserved"]) if s else 0

    def _returned(self, order: str, item: int) -> int:
        return sum(r["quantity"] for r in self.client.query("Returns", filter=f"order_ID eq {_s(order)} and item eq {item}"))

    # --- tools ---
    def t_get_my_account(self):
        c = self.client.request("GET", f"/Customers({_s(self.customer)})")
        orders = self.client.query("SalesOrders", filter=f"customer_ID eq {_s(self.customer)}", orderby="orderDate desc",
                                   select="ID,customerReference,orderDate,status")
        keep = ("ID", "name", "street", "zip", "city", "email", "phone", "paymentTerms")
        return {"customer": {k: c[k] for k in keep}, "orders": orders}

    def t_get_order(self, order: str):
        o = self._order(order)
        items = self.client.query("SalesOrderItems", filter=f"order_ID eq {_s(o['ID'])}", expand="material($select=description)")
        dl = self.client.query("Deliveries", filter=f"order_ID eq {_s(o['ID'])}")
        inv = self.client.query("Invoices", filter=f"order_ID eq {_s(o['ID'])}", expand="payments")
        out_items = []
        for it in items:
            ret = self._returned(o["ID"], it["item"])
            out_items.append({"item": it["item"], "material": it["material_ID"], "description": it["material"]["description"],
                              "plant": it["plant_ID"], "ordered": it["quantity"], "delivered": it["deliveredQuantity"],
                              "returned": ret, "returnable": max(0, it["deliveredQuantity"] - ret), "unitPrice": it["unitPrice"]})
        deliveries = []
        for x in dl:
            d = {k: x[k] for k in ("ID", "carrier", "trackingNumber", "shippedOn", "deliveredOn", "status")}
            if x["deliveredOn"]:
                d["returnDeadline"] = (date.fromisoformat(x["deliveredOn"]) + timedelta(days=RETURN_DAYS)).isoformat()
            deliveries.append(d)
        head = {k: o[k] for k in ("ID", "customerReference", "orderDate", "requestedDate", "status", "shipToName",
                                  "shipToStreet", "shipToZip", "shipToCity", "cancelReason")}
        return {"order": head, "items": out_items, "deliveries": deliveries,
                "invoices": [{k: i[k] for k in ("ID", "invoiceDate", "dueDate", "grossAmount", "status", "payments")} for i in inv]}

    def t_list_invoices(self, status: str = "all"):
        f = f"customer_ID eq {_s(self.customer)}" + (f" and status eq {_s(status)}" if status in ("open", "paid") else "")
        inv = self.client.query("Invoices", filter=f, expand="payments", orderby="invoiceDate")
        open_total = round(sum(float(i["grossAmount"]) for i in inv if i["status"] == "open"), 2)
        return {"invoices": [{k: i[k] for k in ("ID", "order_ID", "invoiceDate", "dueDate", "grossAmount", "status", "payments")}
                             for i in inv], "openTotal": open_total}

    def t_check_availability(self, material: str, plant: str | None = None):
        m = self._material(material)
        f = f"material_ID eq {_s(m['ID'])}" + (f" and plant_ID eq {_s(plant)}" if plant else "")
        stocks = self.client.query("Stocks", filter=f, expand="plant($select=name)")
        po = self.client.query("PurchaseOrderItems", filter=f, orderby="expectedOn")
        return {"material": m["ID"], "description": m["description"],
                "stock": [{"plant": s["plant_ID"], "plantName": s["plant"]["name"], "available": s["onHand"] - s["reserved"]}
                          for s in stocks],
                "expectedReceipts": [{"plant": p["plant_ID"], "quantity": p["quantity"], "expectedOn": p["expectedOn"]} for p in po]}

    def t_get_price(self, material: str):
        m = self._material(material)
        t = self.today.isoformat()
        cond = self.client.query("PriceConditions", filter=f"customer_ID eq {_s(self.customer)} and material_ID eq {_s(m['ID'])} "
                                                           f"and validFrom le {t} and validTo ge {t}")
        if cond:
            return {"material": m["ID"], "description": m["description"], "price": cond[0]["price"], "source": "customer condition",
                    "validTo": cond[0]["validTo"]}
        return {"material": m["ID"], "description": m["description"], "price": m["listPrice"], "source": "list price"}

    def t_change_ship_address(self, order: str, street: str, zip: str, city: str, name: str | None = None):
        o = self._open(order)
        body = {"shipToStreet": street, "shipToZip": zip, "shipToCity": city}
        if name:
            body["shipToName"] = name
        self.client.request("PATCH", f"/SalesOrders({_s(o['ID'])})", body=body)
        return {"order": o["ID"], "changed": body}

    def t_change_item_quantity(self, order: str, item: int, quantity: int):
        o = self._open(order)
        rows = self.client.query("SalesOrderItems", filter=f"order_ID eq {_s(o['ID'])} and item eq {int(item)}")
        if not rows:
            raise Rejected(f"order {o['ID']} has no item {item}")
        it = rows[0]
        if not isinstance(quantity, int) or quantity < max(1, it["deliveredQuantity"]):
            raise Rejected(f"quantity must be at least {max(1, it['deliveredQuantity'])}")
        extra = quantity - it["quantity"]
        avail = self._available(it["material_ID"], it["plant_ID"])
        if extra > avail:
            raise Rejected(f"not enough stock in plant {it['plant_ID']}: {avail} available, {extra} more needed")
        self.client.request("PATCH", f"/SalesOrderItems(order_ID={_s(o['ID'])},item={int(item)})", body={"quantity": quantity})
        return {"order": o["ID"], "item": int(item), "quantity": quantity, "previous": it["quantity"]}

    def t_cancel_order(self, order: str, reason: str):
        o = self._open(order)
        self.client.request("PATCH", f"/SalesOrders({_s(o['ID'])})", body={"status": "cancelled", "cancelReason": reason})
        return {"order": o["ID"], "status": "cancelled"}

    def t_create_return(self, order: str, item: int, quantity: int, reason: str):
        o = self._order(order)
        rows = self.client.query("SalesOrderItems", filter=f"order_ID eq {_s(o['ID'])} and item eq {int(item)}")
        if not rows:
            raise Rejected(f"order {o['ID']} has no item {item}")
        dl = [x for x in self.client.query("Deliveries", filter=f"order_ID eq {_s(o['ID'])}") if x["deliveredOn"]]
        if not dl:
            raise Rejected(f"order {o['ID']} has not been delivered")
        deadline = date.fromisoformat(max(x["deliveredOn"] for x in dl)) + timedelta(days=RETURN_DAYS)
        if self.today > deadline:
            raise Rejected(f"return window ended on {deadline.isoformat()} ({RETURN_DAYS} days after delivery)")
        left = rows[0]["deliveredQuantity"] - self._returned(o["ID"], int(item))
        if not isinstance(quantity, int) or quantity < 1 or quantity > left:
            raise Rejected(f"{left} piece(s) of item {item} can still be returned, requested {quantity}")
        r = self.client.request("POST", "/Returns", body={"order_ID": o["ID"], "item": int(item), "quantity": quantity,
                                                          "reason": reason})
        return {"return": r["ID"], "order": o["ID"], "item": int(item), "quantity": quantity}

    def t_create_ticket(self, queue: str, subject: str, text: str, order: str | None = None):
        if queue not in QUEUES:
            raise Rejected(f"unknown queue {queue}")
        body = {"customer_ID": self.customer, "queue": queue, "subject": subject, "text": text}
        if order:
            body["order_ID"] = self._order(order)["ID"]
        t = self.client.request("POST", "/ServiceTickets", body=body)
        return {"ticket": t["ID"], "queue": queue}

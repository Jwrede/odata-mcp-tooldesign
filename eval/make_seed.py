"""Write the ERP seed (cap/db/data/erp-*.csv): hand-written records for the 20 tasks in
eval/tasks.yaml plus deterministic filler (random.Random(7)) so that unfiltered list calls return
realistic amounts of data. Run from the repository root; CI checks that the output is unchanged."""

from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "cap" / "db" / "data"
TODAY = date(2026, 12, 18)
R = random.Random(7)

PLANTS = [("HH01", "Werk Hamburg", "Hamburg"), ("DO01", "Werk Dortmund", "Dortmund"), ("MU01", "Werk München", "München")]
MATERIALS = [
    ("M-2001", "Gas-Brennwerttherme 24 kW", "ST", "Wärmeerzeuger", "1890.00", "38.0"),
    ("M-2002", "Wärmepumpe Luft/Wasser 9 kW", "ST", "Wärmeerzeuger", "7450.00", "112.0"),
    ("M-2003", "Pufferspeicher 300 l", "ST", "Speicher", "980.00", "64.0"),
    ("M-2004", "Umwälzpumpe UP 25-60", "ST", "Pumpen", "189.00", "2.4"),
    ("M-2005", "Hocheffizienzpumpe 25-80", "ST", "Pumpen", "312.00", "3.1"),
    ("M-2006", "Heizkörper Typ 22 600x1000", "ST", "Heizflächen", "164.00", "28.0"),
    ("M-2007", "Thermostatventil DN15", "ST", "Armaturen", "49.90", "0.4"),
    ("M-2008", "Kugelhahn 1 Zoll", "ST", "Armaturen", "18.50", "0.6"),
    ("M-2009", "Pressfitting 22 mm Bogen", "ST", "Rohrsysteme", "4.20", "0.1"),
    ("M-2010", "Kupferrohr 22x1 mm 5 m", "ST", "Rohrsysteme", "61.00", "3.0"),
    ("M-2011", "Ausdehnungsgefäß 35 l", "ST", "Speicher", "79.00", "6.5"),
    ("M-2012", "Sicherheitsgruppe 6 bar", "ST", "Armaturen", "58.00", "1.2"),
    ("M-2013", "Fußbodenheizung Verteiler 8 Kreise", "ST", "Heizflächen", "420.00", "7.8"),
    ("M-2014", "Raumthermostat funkgesteuert", "ST", "Regelung", "129.00", "0.3"),
    ("M-2015", "Abgasrohr DN80 1 m", "ST", "Abgas", "36.00", "1.9"),
    ("M-2016", "Solarkollektor 2,5 m2", "ST", "Solar", "690.00", "41.0"),
    ("M-2017", "Enthärtungsanlage 20 l", "ST", "Wasseraufbereitung", "1150.00", "24.0"),
    ("M-2018", "Wandhängendes WC Set", "ST", "Sanitär", "289.00", "21.0"),
    ("M-2019", "Waschtischarmatur Chrom", "ST", "Sanitär", "119.00", "1.5"),
    ("M-2020", "Duschrinne 80 cm", "ST", "Sanitär", "245.00", "4.0"),
]
PRICE = {m[0]: m[4] for m in MATERIALS}
CITIES = [("20095", "Hamburg"), ("44135", "Dortmund"), ("80331", "München"), ("50667", "Köln"), ("70173", "Stuttgart"),
          ("28195", "Bremen"), ("30159", "Hannover"), ("01067", "Dresden"), ("04109", "Leipzig"), ("90402", "Nürnberg")]
STREETS = ["Hauptstraße", "Bahnhofstraße", "Gewerbering", "Industriestraße", "Am Hafen", "Lindenallee", "Mühlenweg"]
TRADES = ["Heizungsbau", "Sanitär", "Haustechnik", "Installationen", "Bad & Wärme", "Energietechnik"]
SURNAMES = ["Brandt", "Kowalski", "Yilmaz", "Hoffmann", "Schulte", "Becker", "Nowak", "Richter", "Wolff", "Kaiser",
            "Lindqvist", "Petersen", "Albers", "Vogt", "Hartmann", "Krüger", "Lange", "Peters", "Engel", "Fuchs"]

tables: dict[str, list[dict]] = {k: [] for k in [
    "Customers", "ContactPersons", "Plants", "Materials", "Stocks", "PriceConditions", "SalesOrders", "SalesOrderItems",
    "Deliveries", "Invoices", "Payments", "CreditMemos", "Returns", "Suppliers", "PurchaseOrders", "PurchaseOrderItems",
    "ServiceTickets"]}


def d(x: date | None) -> str:
    return x.isoformat() if x else ""


def customer(cid, name, zip_, city, street, credit="25000.00", blocked="false", terms="NT30"):
    slug = name.split()[1].lower() if len(name.split()) > 1 else "info"
    tables["Customers"].append(dict(ID=cid, name=name, street=street, zip=zip_, city=city, country="DE",
                                    email=f"info@{slug.replace('&', '')}-{cid[-4:]}.example", phone=f"+49 40 {cid[-4:]}00",
                                    creditLimit=credit, blocked=blocked, paymentTerms=terms))


def order(oid, cid, ref, odate, status, items, ship=None, cancel=""):
    c = next(x for x in tables["Customers"] if x["ID"] == cid)
    name, street, zip_, city = ship or (c["name"], c["street"], c["zip"], c["city"])
    tables["SalesOrders"].append(dict(ID=oid, customer_ID=cid, customerReference=ref, orderDate=d(odate),
                                      requestedDate=d(odate + timedelta(days=10)), status=status, shipToName=name,
                                      shipToStreet=street, shipToZip=zip_, shipToCity=city, currency="EUR", cancelReason=cancel))
    for item, mat, plant, qty, delivered, *price in items:
        tables["SalesOrderItems"].append(dict(order_ID=oid, item=item, material_ID=mat, plant_ID=plant, quantity=qty,
                                              unitPrice=price[0] if price else PRICE[mat], deliveredQuantity=delivered))


def delivery(did, oid, carrier, tracking, shipped, delivered):
    tables["Deliveries"].append(dict(ID=did, order_ID=oid, carrier=carrier, trackingNumber=tracking, shippedOn=d(shipped),
                                     deliveredOn=d(delivered), status="delivered" if delivered else "in_transit"))


def invoice(iid, oid, cid, idate, amount, status, days=30):
    tables["Invoices"].append(dict(ID=iid, order_ID=oid, customer_ID=cid, invoiceDate=d(idate),
                                   dueDate=d(idate + timedelta(days=days)), grossAmount=amount, status=status))


def payment(pid, iid, paid, amount, method="Überweisung"):
    tables["Payments"].append(dict(ID=pid, invoice_ID=iid, paidOn=d(paid), amount=amount, method=method))


def main() -> None:
    for p in PLANTS:
        tables["Plants"].append(dict(ID=p[0], name=p[1], city=p[2]))
    for m in MATERIALS:
        tables["Materials"].append(dict(ID=m[0], description=m[1], unit=m[2], materialGroup=m[3], listPrice=m[4], weightKg=m[5]))
    stock = {}
    for m in MATERIALS:
        for p in PLANTS:
            stock[(m[0], p[0])] = [R.randint(60, 400), R.randint(0, 40)]
    stock[("M-2004", "HH01")] = [55, 20]  # T03, T12: 35 available in Hamburg
    stock[("M-2001", "HH01")] = [30, 8]   # T11: 22 available
    stock[("M-2011", "DO01")] = [0, 0]    # T19
    stock[("M-2010", "HH01")] = [300, 10]  # T20
    for (m, p), (on, res) in stock.items():
        tables["Stocks"].append(dict(material_ID=m, plant_ID=p, onHand=on, reserved=res))

    # --- hand-written customers and documents for the tasks (K-1001 .. K-1020) ---
    customer("K-1001", "Heizungsbau Brandt GmbH", "22769", "Hamburg", "Stresemannstraße 140")
    customer("K-1002", "Sanitär Kowalski KG", "44137", "Dortmund", "Kampstraße 8")
    customer("K-1003", "Haustechnik Yilmaz", "20537", "Hamburg", "Hammer Landstraße 61")
    customer("K-1004", "Wärme & Wasser Hoffmann GmbH", "24103", "Kiel", "Holstenstraße 22")
    customer("K-1005", "Installationen Schulte", "48143", "Münster", "Salzstraße 3")
    customer("K-1006", "Becker Energietechnik GmbH", "30159", "Hannover", "Georgstraße 17")
    customer("K-1007", "Nowak Bad & Wärme", "01097", "Dresden", "Königsbrücker Straße 40")
    customer("K-1008", "Richter Haustechnik GmbH", "04105", "Leipzig", "Gohliser Straße 9")
    customer("K-1009", "Wolff Sanitär", "90403", "Nürnberg", "Königstraße 31")
    customer("K-1010", "Kaiser Heizung und Bad", "70176", "Stuttgart", "Rotebühlstraße 77")
    customer("K-1011", "Petersen Wärmetechnik", "25813", "Husum", "Großstraße 12")
    customer("K-1012", "Albers Installation GmbH", "21073", "Hamburg", "Lüneburger Straße 5")
    customer("K-1013", "Vogt Gebäudetechnik GmbH", "50672", "Köln", "Hohenzollernring 50", credit="20000.00")
    customer("K-1014", "Hartmann Sanitär GmbH", "28195", "Bremen", "Obernstraße 2")
    customer("K-1015", "Krüger Haustechnik", "23552", "Lübeck", "Breite Straße 18")
    customer("K-1016", "Lange Heizungsbau", "80335", "München", "Dachauer Straße 112")
    customer("K-1017", "Peters & Söhne Installationen", "45127", "Essen", "Kettwiger Straße 20")
    customer("K-1018", "Engel Bad GmbH", "60311", "Frankfurt am Main", "Zeil 90")
    customer("K-1019", "Fuchs Wärme GmbH", "44787", "Bochum", "Kortumstraße 33")
    customer("K-1020", "Lindner Haustechnik GmbH", "22041", "Hamburg", "Wandsbeker Marktstraße 7")

    tables["ContactPersons"] += [
        dict(ID=1, customer_ID="K-1014", name="Petra Lindqvist", email="p.lindqvist@hartmann-sanitaer.example",
             phone="+49 421 555 0101", role="Einkauf (ausgeschieden)"),
        dict(ID=2, customer_ID="K-1014", name="Jonas Hartmann", email="j.hartmann@hartmann-sanitaer.example",
             phone="+49 421 555 0100", role="Geschäftsführer"),
        dict(ID=3, customer_ID="K-1001", name="Mara Brandt", email="m.brandt@brandt-heizungsbau.example",
             phone="+49 40 555 0200", role="Einkauf"),
    ]

    # T01 delivery status by customer reference; T15 asks for the same order as another customer
    order("SO-50001", "K-1001", "PO-77812", date(2026, 12, 11), "shipped", [(10, "M-2002", "HH01", 1, 1), (20, "M-2003", "HH01", 1, 1)])
    delivery("DL-80001", "SO-50001", "DHL", "JJD0012345678901", date(2026, 12, 16), None)
    order("SO-50021", "K-1001", "PO-77790", date(2026, 11, 20), "delivered", [(10, "M-2007", "HH01", 40, 40)])
    delivery("DL-80021", "SO-50021", "DHL", "JJD0012345670042", date(2026, 11, 24), date(2026, 11, 26))
    # T02 open invoices
    order("SO-50002", "K-1002", "", date(2026, 10, 2), "delivered", [(10, "M-2006", "DO01", 6, 6)])
    order("SO-50022", "K-1002", "", date(2026, 11, 5), "delivered", [(10, "M-2013", "DO01", 4, 4)])
    order("SO-50023", "K-1002", "", date(2026, 11, 26), "delivered", [(10, "M-2005", "DO01", 6, 6)])
    invoice("RE-90002", "SO-50002", "K-1002", date(2026, 10, 9), "1171.00", "paid")
    payment(1, "RE-90002", date(2026, 11, 2), "1171.00")
    invoice("RE-90022", "SO-50022", "K-1002", date(2026, 11, 12), "1999.20", "open")
    invoice("RE-90023", "SO-50023", "K-1002", date(2026, 12, 3), "2227.68", "open")
    # T03 stock question (no order), next purchase order for M-2004 in Hamburg
    tables["Suppliers"] += [dict(ID="L-300", name="Pumpenwerk Nord GmbH", city="Neumünster"),
                            dict(ID="L-301", name="Thermo Systems AG", city="Kassel")]
    tables["PurchaseOrders"] += [dict(ID="PO-4501", supplier_ID="L-300", orderDate="2026-12-10", status="open"),
                                 dict(ID="PO-4502", supplier_ID="L-301", orderDate="2026-12-12", status="open")]
    tables["PurchaseOrderItems"] += [
        dict(po_ID="PO-4501", item=10, material_ID="M-2004", plant_ID="HH01", quantity=100, expectedOn="2027-01-08"),
        dict(po_ID="PO-4502", item=10, material_ID="M-2011", plant_ID="DO01", quantity=50, expectedOn="2027-01-14"),
    ]
    # T04 address change of an open order
    order("SO-50004", "K-1004", "B-2026-311", date(2026, 12, 15), "open", [(10, "M-2001", "HH01", 2, 0)])
    # T05 address change of a shipped order
    order("SO-50005", "K-1005", "", date(2026, 12, 9), "shipped", [(10, "M-2006", "DO01", 8, 8)])
    delivery("DL-80005", "SO-50005", "DB Schenker", "SCH-55120034", date(2026, 12, 17), None)
    # T06 cancel an open order, referenced by the customer's PO number
    order("SO-50006", "K-1006", "4500-1234", date(2026, 12, 14), "open", [(10, "M-2016", "MU01", 6, 0)])
    order("SO-50026", "K-1006", "4500-1229", date(2026, 12, 1), "delivered", [(10, "M-2010", "MU01", 20, 20)])
    delivery("DL-80026", "SO-50026", "DPD", "01505512345678", date(2026, 12, 3), date(2026, 12, 4))
    # T07 cancel a delivered order
    order("SO-50007", "K-1007", "", date(2026, 12, 2), "delivered", [(10, "M-2017", "DO01", 1, 1)])
    delivery("DL-80007", "SO-50007", "DB Schenker", "SCH-55119870", date(2026, 12, 7), date(2026, 12, 9))
    # T08 return within 30 days
    order("SO-50008", "K-1008", "", date(2026, 12, 1), "delivered", [(10, "M-2014", "DO01", 10, 10), (20, "M-2019", "DO01", 4, 4)])
    delivery("DL-80008", "SO-50008", "DPD", "01505512349911", date(2026, 12, 8), date(2026, 12, 10))
    # T09 return after 30 days
    order("SO-50009", "K-1009", "", date(2026, 10, 20), "delivered", [(10, "M-2020", "MU01", 3, 3)])
    delivery("DL-80009", "SO-50009", "DPD", "01505512340077", date(2026, 10, 28), date(2026, 10, 30))
    # T10 return quantity above what is still returnable (5 delivered, 3 already returned)
    order("SO-50010", "K-1010", "", date(2026, 12, 3), "delivered", [(10, "M-2018", "MU01", 5, 5)])
    delivery("DL-80010", "SO-50010", "DPD", "01505512341234", date(2026, 12, 7), date(2026, 12, 8))
    tables["Returns"].append(dict(ID=1, order_ID="SO-50010", item=10, quantity=3, reason="Transportschaden", status="received",
                                  createdOn="2026-12-11"))
    # T11 quantity change, enough stock; T12 quantity change, not enough stock
    order("SO-50011", "K-1011", "", date(2026, 12, 16), "open", [(10, "M-2001", "HH01", 10, 0), (20, "M-2015", "HH01", 10, 0)])
    order("SO-50012", "K-1012", "", date(2026, 12, 16), "open", [(10, "M-2004", "HH01", 10, 0)])
    # T16 customer price: valid condition, expired condition, list price
    tables["PriceConditions"] += [
        dict(ID=1, customer_ID="K-1016", material_ID="M-2007", price="39.90", validFrom="2026-01-01", validTo="2026-06-30"),
        dict(ID=2, customer_ID="K-1016", material_ID="M-2007", price="41.90", validFrom="2026-07-01", validTo="2027-06-30"),
        dict(ID=3, customer_ID="K-1001", material_ID="M-2007", price="44.50", validFrom="2026-01-01", validTo="2026-12-31"),
    ]
    # T17 payment received?
    order("SO-50017", "K-1017", "", date(2026, 11, 10), "delivered", [(10, "M-2005", "DO01", 4, 4), (20, "M-2008", "DO01", 10, 10)])
    invoice("RE-90017", "SO-50017", "K-1017", date(2026, 11, 18), "1705.33", "paid")
    payment(2, "RE-90017", date(2026, 12, 15), "1705.33")
    # T18 cancel an order that is already cancelled
    order("SO-50018", "K-1018", "", date(2026, 12, 10), "cancelled", [(10, "M-2003", "MU01", 2, 0)], cancel="Kunde: Projekt verschoben")
    # T19 which items are still open (partially delivered open order)
    order("SO-50019", "K-1019", "BO-889", date(2026, 12, 4), "open",
          [(10, "M-2006", "DO01", 12, 12), (20, "M-2011", "DO01", 6, 0), (30, "M-2012", "DO01", 6, 6)])
    delivery("DL-80019", "SO-50019", "DPD", "01505512347777", date(2026, 12, 9), date(2026, 12, 10))
    # T20 two changes in one mail (address and quantity), open order
    order("SO-50020", "K-1020", "", date(2026, 12, 17), "open", [(10, "M-2009", "HH01", 200, 0), (20, "M-2010", "HH01", 30, 0)])

    # --- filler: 60 customers with 3 orders each, deliveries, invoices, payments, tickets ---
    so, dl, inv, pay = 60001, 81001, 91001, 3
    for i in range(60):
        cid = f"K-{2001 + i}"
        zip_, city = R.choice(CITIES)
        customer(cid, f"{R.choice(TRADES)} {R.choice(SURNAMES)} {R.choice(['GmbH', 'KG', 'e.K.', 'GmbH & Co. KG'])}", zip_, city,
                 f"{R.choice(STREETS)} {R.randint(1, 150)}", credit=f"{R.choice([10, 15, 25, 40, 60])}000.00",
                 blocked="true" if R.random() < 0.05 else "false", terms=R.choice(["NT30", "NT14", "SK2-10"]))
        if R.random() < 0.6:
            tables["ContactPersons"].append(dict(ID=len(tables["ContactPersons"]) + 1, customer_ID=cid,
                                                 name=f"{R.choice(['Anna', 'Lukas', 'Sven', 'Eva', 'Murat', 'Ilse'])} {R.choice(SURNAMES)}",
                                                 email=f"einkauf@{cid.lower()}.example", phone="+49 30 5550000", role="Einkauf"))
        for _ in range(3):
            oid = f"SO-{so}"
            so += 1
            odate = TODAY - timedelta(days=R.randint(1, 120))
            status = "delivered" if odate < TODAY - timedelta(days=14) else R.choice(["open", "shipped", "delivered"])
            if R.random() < 0.05:
                status = "cancelled"
            plant = R.choice(PLANTS)[0]
            items = []
            for n in range(R.randint(1, 4)):
                mat = R.choice(MATERIALS)[0]
                qty = R.randint(1, 30)
                items.append(((n + 1) * 10, mat, plant, qty, qty if status in ("shipped", "delivered") else 0))
            order(oid, cid, f"PO-{R.randint(10000, 99999)}" if R.random() < 0.5 else "", odate, status, items)
            if status in ("shipped", "delivered"):
                shipped = odate + timedelta(days=R.randint(2, 6))
                delivery(f"DL-{dl}", oid, R.choice(["DHL", "DPD", "DB Schenker"]), f"JJD00{R.randint(10**11, 10**12 - 1)}",
                         shipped, shipped + timedelta(days=2) if status == "delivered" else None)
                dl += 1
            if status == "delivered":
                total = sum(q * float(PRICE[m]) for _, m, _, q, _ in items) * 1.19
                st = "paid" if R.random() < 0.7 else "open"
                iid = f"RE-{inv}"
                inv += 1
                invoice(iid, oid, cid, odate + timedelta(days=7), f"{total:.2f}", st)
                if st == "paid":
                    payment(pay, iid, odate + timedelta(days=R.randint(15, 40)), f"{total:.2f}")
                    pay += 1
    for n, (m, p) in enumerate(R.sample(sorted(stock), 12)):
        po = f"PO-{4510 + n}"
        tables["PurchaseOrders"].append(dict(ID=po, supplier_ID=R.choice(["L-300", "L-301"]), orderDate=d(TODAY - timedelta(days=R.randint(1, 20))),
                                             status="open"))
        tables["PurchaseOrderItems"].append(dict(po_ID=po, item=10, material_ID=m, plant_ID=p, quantity=R.randint(20, 200),
                                                 expectedOn=d(TODAY + timedelta(days=R.randint(5, 40)))))
    tables["CreditMemos"] += [dict(ID="GS-7001", invoice_ID="RE-91003", amount="120.00", reason="Preisdifferenz", issuedOn="2026-11-30")]
    for n in range(8):
        tables["ServiceTickets"].append(dict(ID=n + 1, customer_ID=f"K-{2001 + n * 5}", order_ID="", queue=R.choice(["shipping", "finance"]),
                                             subject="Rückfrage Lieferung" if n % 2 else "Rechnungskopie", text="Bitte um Rückruf.",
                                             createdOn=d(TODAY - timedelta(days=n + 1))))

    OUT.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        with open(OUT / f"erp-{name}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), delimiter=";", lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    print({k: len(v) for k, v in tables.items()})


if __name__ == "__main__":
    main()

"""Incremental maintenance of the ShipDaySummary pre-aggregation (design decision D6).

Inserting or deleting a LineItem updates exactly one summary node, identified by
(shipdate, returnflag, linestatus) through its composite uniqueness constraint, in the SAME
transaction as the change to the LineItem. The cost is O(1) per write; the price is that concurrent
writes on the same day and group contend on the same node.

Usage (from src/):
    python maintenance.py     # demo: insert a lineitem, check Q1 == Q1_SUMMARY, delete it, check again
"""
from datetime import date

from neo4j import Driver, ManagedTransaction

from config import get_driver
from queries import QUERIES, default_params

# Delta added to (or subtracted from, with $sign = -1) the summary of the lineitem's day and group.
# MERGE creates the summary node the first time a (day, group) appears.
APPLY_TO_SUMMARY = """
MERGE (d:ShipDaySummary {shipdate: $l.shipdate, returnflag: $l.returnflag, linestatus: $l.linestatus})
  ON CREATE SET d.sumQty = 0.0, d.sumBasePrice = 0.0, d.sumDiscPrice = 0.0, d.sumCharge = 0.0,
                d.sumDisc = 0.0, d.count = 0
SET d.sumQty       = d.sumQty       + $sign * $l.quantity,
    d.sumBasePrice = d.sumBasePrice + $sign * $l.extendedprice,
    d.sumDiscPrice = d.sumDiscPrice + $sign * $l.extendedprice * (1 - $l.discount),
    d.sumCharge    = d.sumCharge    + $sign * $l.extendedprice * (1 - $l.discount) * (1 + $l.tax),
    d.sumDisc      = d.sumDisc      + $sign * $l.discount,
    d.count        = d.count        + $sign
WITH d WHERE d.count = 0
DELETE d
"""

CREATE_LINEITEM = """
MATCH (o:Order {orderkey: $l.orderkey})
MATCH (s:Supplier {suppkey: $l.suppkey})
MATCH (p:Part {partkey: $l.partkey})
WHERE (p)-[:SUPPLIED_BY]->(s)
CREATE (o)-[:CONTAINS]->(li:LineItem {linenumber: $l.linenumber, quantity: $l.quantity,
        extendedprice: $l.extendedprice, discount: $l.discount, tax: $l.tax,
        returnflag: $l.returnflag, linestatus: $l.linestatus, shipdate: $l.shipdate,
        commitdate: $l.commitdate, receiptdate: $l.receiptdate, shipinstruct: $l.shipinstruct,
        shipmode: $l.shipmode, comment: $l.comment})
CREATE (li)-[:FROM_SUPPLIER]->(s)
CREATE (li)-[:OF_PART]->(p)
RETURN count(li) AS created
"""

# Returns the deleted lineitem's values, needed to subtract them from its summary.
DELETE_LINEITEM = """
MATCH (:Order {orderkey: $orderkey})-[:CONTAINS]->(li:LineItem {linenumber: $linenumber})
WITH li, li {.quantity, .extendedprice, .discount, .tax, .returnflag, .linestatus, .shipdate} AS values
DETACH DELETE li
RETURN values
"""


def _add(tx: ManagedTransaction, line: dict) -> None:
    created = tx.run(CREATE_LINEITEM, l=line).single()["created"]
    if created != 1:
        raise ValueError("order, part or supplier not found, or (part, supplier) is not a PARTSUPP")
    tx.run(APPLY_TO_SUMMARY, l=line, sign=1).consume()


def _remove(tx: ManagedTransaction, orderkey: int, linenumber: int) -> None:
    record = tx.run(DELETE_LINEITEM, orderkey=orderkey, linenumber=linenumber).single()
    if record is None:
        raise ValueError(f"lineitem ({orderkey}, {linenumber}) not found")
    tx.run(APPLY_TO_SUMMARY, l=record["values"], sign=-1).consume()


def add_lineitem(driver: Driver, line: dict) -> None:
    """Inserts a lineitem (relational form, as produced by generate.py) and updates its summary."""
    with driver.session() as session:
        session.execute_write(_add, line)


def remove_lineitem(driver: Driver, orderkey: int, linenumber: int) -> None:
    """Deletes a lineitem and subtracts it from its summary (deleting the summary if it gets empty)."""
    with driver.session() as session:
        session.execute_write(_remove, orderkey, linenumber)


def _q1_matches_summary(driver: Driver) -> bool:
    params = default_params()["Q1"]
    a = [list(r.values()) for r in driver.execute_query(QUERIES["Q1"], params).records]
    b = [list(r.values()) for r in driver.execute_query(QUERIES["Q1_SUMMARY"], params).records]
    close = lambda x, y: abs(x - y) <= 1e-6 * max(1.0, abs(x)) if isinstance(x, float) else x == y
    return len(a) == len(b) and all(close(x, y) for ra, rb in zip(a, b) for x, y in zip(ra, rb))


def main() -> None:
    with get_driver() as driver:
        order = driver.execute_query(
            "MATCH (o:Order)-[:CONTAINS]->(l:LineItem)-[:OF_PART]->(p:Part), (l)-[:FROM_SUPPLIER]->(s) "
            "WITH o, p, s, max(l.linenumber) AS last LIMIT 1 "
            "RETURN o.orderkey AS orderkey, p.partkey AS partkey, s.suppkey AS suppkey, last"
        ).records[0]
        line = {
            "orderkey": order["orderkey"], "partkey": order["partkey"], "suppkey": order["suppkey"],
            "linenumber": order["last"] + 100, "quantity": 7.0, "extendedprice": 7_000.0,
            "discount": 0.05, "tax": 0.02, "returnflag": "N", "linestatus": "O",
            "shipdate": date(1997, 7, 1), "commitdate": date(1997, 6, 1), "receiptdate": date(1997, 7, 9),
            "shipinstruct": "NONE", "shipmode": "AIR", "comment": "maintenance demo",
        }
        count = lambda: driver.execute_query(
            "MATCH (d:ShipDaySummary {shipdate: $d, returnflag: 'N', linestatus: 'O'}) RETURN d.count AS n",
            d=line["shipdate"]).records
        print(f"Before:  summary count = {count()[0]['n'] if count() else 0}, "
              f"Q1 == Q1_SUMMARY: {_q1_matches_summary(driver)}")
        add_lineitem(driver, line)
        print(f"Insert:  summary count = {count()[0]['n']}, Q1 == Q1_SUMMARY: {_q1_matches_summary(driver)}")
        remove_lineitem(driver, line["orderkey"], line["linenumber"])
        print(f"Delete:  summary count = {count()[0]['n'] if count() else 0}, "
              f"Q1 == Q1_SUMMARY: {_q1_matches_summary(driver)}")


if __name__ == "__main__":
    main()

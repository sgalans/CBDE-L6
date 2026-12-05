"""Loads the generated TPC-H data into Neo4j following the graph model of docs/disseny.md.

Foreign keys become edges and are never stored as properties. Every insert is a batched
`UNWIND $rows` that finds the referenced nodes through their uniqueness constraint (index seek).

Usage (from src/):
    python load.py --sf 0.01 --reset              # schema + data
    python load.py --sf 0.01 --reset --summaries  # also build the optional Q1 ShipDaySummary nodes
"""
import argparse
import time

from neo4j import Driver

from config import get_driver
from generate import TpchGenerator
from schema import create_schema, reset_database

BATCH = 5000

CREATE_REGIONS = """
UNWIND $rows AS r
CREATE (:Region {regionkey: r.regionkey, name: r.name, comment: r.comment})
"""

CREATE_NATIONS = """
UNWIND $rows AS r
MATCH (reg:Region {regionkey: r.regionkey})
CREATE (:Nation {nationkey: r.nationkey, name: r.name, comment: r.comment})-[:IN_REGION]->(reg)
"""

CREATE_SUPPLIERS = """
UNWIND $rows AS r
MATCH (n:Nation {nationkey: r.nationkey})
CREATE (:Supplier {suppkey: r.suppkey, name: r.name, address: r.address, phone: r.phone,
                   acctbal: r.acctbal, comment: r.comment})-[:IN_NATION]->(n)
"""

CREATE_CUSTOMERS = """
UNWIND $rows AS r
MATCH (n:Nation {nationkey: r.nationkey})
CREATE (:Customer {custkey: r.custkey, name: r.name, address: r.address, phone: r.phone,
                   acctbal: r.acctbal, mktsegment: r.mktsegment, comment: r.comment})-[:IN_NATION]->(n)
"""

CREATE_PARTS = """
UNWIND $rows AS r
CREATE (:Part {partkey: r.partkey, name: r.name, mfgr: r.mfgr, brand: r.brand, type: r.type,
               size: r.size, container: r.container, retailprice: r.retailprice, comment: r.comment})
"""

# PARTSUPP is an edge with properties (design decision D1).
CREATE_PARTSUPPS = """
UNWIND $rows AS r
MATCH (p:Part {partkey: r.partkey})
MATCH (s:Supplier {suppkey: r.suppkey})
CREATE (p)-[:SUPPLIED_BY {availqty: r.availqty, supplycost: r.supplycost, comment: r.comment}]->(s)
"""

# Orders with their nested lineitems in one statement: no lookup of the order is needed.
CREATE_ORDERS = """
UNWIND $rows AS r
MATCH (c:Customer {custkey: r.custkey})
CREATE (c)-[:PLACED]->(o:Order {orderkey: r.orderkey, orderstatus: r.orderstatus,
        totalprice: r.totalprice, orderdate: r.orderdate, orderpriority: r.orderpriority,
        clerk: r.clerk, shippriority: r.shippriority, comment: r.comment})
WITH o, r
UNWIND r.lines AS l
MATCH (s:Supplier {suppkey: l.suppkey})
MATCH (p:Part {partkey: l.partkey})
CREATE (o)-[:CONTAINS]->(li:LineItem {linenumber: l.linenumber, quantity: l.quantity,
        extendedprice: l.extendedprice, discount: l.discount, tax: l.tax,
        returnflag: l.returnflag, linestatus: l.linestatus, shipdate: l.shipdate,
        commitdate: l.commitdate, receiptdate: l.receiptdate, shipinstruct: l.shipinstruct,
        shipmode: l.shipmode, comment: l.comment})
CREATE (li)-[:FROM_SUPPLIER]->(s)
CREATE (li)-[:OF_PART]->(p)
"""

# Optional Q1 pre-aggregation (design decision D6): one node per (shipdate, returnflag, linestatus).
# Stores sums and the count, so averages can be derived exactly (avg = sum / count).
BUILD_SUMMARIES = """
MATCH (l:LineItem)
WITH l.shipdate AS shipdate, l.returnflag AS returnflag, l.linestatus AS linestatus,
     sum(l.quantity) AS sumQty, sum(l.extendedprice) AS sumBasePrice,
     sum(l.extendedprice * (1 - l.discount)) AS sumDiscPrice,
     sum(l.extendedprice * (1 - l.discount) * (1 + l.tax)) AS sumCharge,
     sum(l.discount) AS sumDisc, count(*) AS count
CREATE (:ShipDaySummary {shipdate: shipdate, returnflag: returnflag, linestatus: linestatus,
        sumQty: sumQty, sumBasePrice: sumBasePrice, sumDiscPrice: sumDiscPrice,
        sumCharge: sumCharge, sumDisc: sumDisc, count: count})
"""


def _batched(rows: list[dict], size: int = BATCH):
    for i in range(0, len(rows), size):
        yield rows[i:i + size]


def _load(driver: Driver, label: str, query: str, rows: list[dict]) -> None:
    t0 = time.perf_counter()
    for batch in _batched(rows):
        driver.execute_query(query, rows=batch)
    print(f"  {label:<10} {len(rows):>9,} in {time.perf_counter() - t0:6.1f}s")


def load_all(driver: Driver, gen: TpchGenerator) -> None:
    _load(driver, "Region", CREATE_REGIONS, gen.regions())
    _load(driver, "Nation", CREATE_NATIONS, gen.nations())
    _load(driver, "Supplier", CREATE_SUPPLIERS, gen.suppliers())
    _load(driver, "Customer", CREATE_CUSTOMERS, gen.customers())
    _load(driver, "Part", CREATE_PARTS, gen.parts())
    _load(driver, "PartSupp", CREATE_PARTSUPPS, gen.partsupps())

    t0, n_orders, n_lines = time.perf_counter(), 0, 0
    for batch in gen.orders(batch_size=1000):  # ~4,000 lineitems per transaction
        driver.execute_query(CREATE_ORDERS, rows=batch)
        n_orders += len(batch)
        n_lines += sum(len(o["lines"]) for o in batch)
    print(f"  {'Order':<10} {n_orders:>9,} + {n_lines:,} LineItem in {time.perf_counter() - t0:6.1f}s")


def build_summaries(driver: Driver) -> None:
    t0 = time.perf_counter()
    driver.execute_query("MATCH (d:ShipDaySummary) DETACH DELETE d")
    summary = driver.execute_query(BUILD_SUMMARIES).summary.counters
    print(f"  {'Summary':<10} {summary.nodes_created:>9,} in {time.perf_counter() - t0:6.1f}s")


def print_counts(driver: Driver) -> None:
    print("Nodes:")
    for r in driver.execute_query(
        "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY n DESC"
    ).records:
        print(f"  {r['label']:<15} {r['n']:>10,}")
    print("Relationships:")
    for r in driver.execute_query(
        "MATCH ()-[e]->() RETURN type(e) AS type, count(*) AS n ORDER BY n DESC"
    ).records:
        print(f"  {r['type']:<15} {r['n']:>10,}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--sf", type=float, default=0.01, help="scale factor (default 0.01)")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--reset", action="store_true", help="wipe the database before loading")
    parser.add_argument("--summaries", action="store_true", help="build Q1 ShipDaySummary nodes")
    args = parser.parse_args()

    gen = TpchGenerator(sf=args.sf, seed=args.seed)
    with get_driver() as driver:
        if args.reset:
            reset_database(driver)
        create_schema(driver)
        print(f"Loading TPC-H SF={args.sf} (seed {args.seed}):")
        t0 = time.perf_counter()
        load_all(driver, gen)
        if args.summaries:
            build_summaries(driver)
        print(f"Total load time: {time.perf_counter() - t0:.1f}s")
        print_counts(driver)


if __name__ == "__main__":
    main()

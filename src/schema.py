"""Schema definition for the TPC-H graph: uniqueness constraints and indexes.

Design rationale: docs/disseny.md (D4, D6). Everything is idempotent (IF NOT EXISTS), so it can be
re-run safely. Optional indexes exist so the benchmark (iteration 5) can compare with / without them.

Usage (from src/):
    python schema.py                 # create base schema
    python schema.py --show          # list constraints and indexes
    python schema.py --reset         # drop ALL data, constraints and indexes, then create base schema
    python schema.py --text-index    # also create the optional TEXT index on Part.type (Q2 alternative)
"""
import argparse

from neo4j import Driver

from config import get_driver

# Primary keys -> uniqueness constraints (each one also creates a RANGE index on the key).
# Needed to load and maintain data: MATCH by key when creating edges, avoiding label scans.
# LineItem has no own key: its identity is (parent Order, linenumber), enforced by the loader.
CONSTRAINTS = {
    "region_key":   "FOR (r:Region)   REQUIRE r.regionkey IS UNIQUE",
    "nation_key":   "FOR (n:Nation)   REQUIRE n.nationkey IS UNIQUE",
    "supplier_key": "FOR (s:Supplier) REQUIRE s.suppkey   IS UNIQUE",
    "customer_key": "FOR (c:Customer) REQUIRE c.custkey   IS UNIQUE",
    "part_key":     "FOR (p:Part)     REQUIRE p.partkey   IS UNIQUE",
    "order_key":    "FOR (o:Order)    REQUIRE o.orderkey  IS UNIQUE",
    # Optional Q1 pre-aggregation (D6): one summary node per (shipdate, returnflag, linestatus).
    "ship_day_summary_key": (
        "FOR (d:ShipDaySummary) REQUIRE (d.shipdate, d.returnflag, d.linestatus) IS UNIQUE"
    ),
}

# Indexes that serve the query workload.
INDEXES = {
    "part_size":           "RANGE INDEX FOR (p:Part)     ON (p.size)",         # Q2: ~2 % of parts
    "customer_mktsegment": "RANGE INDEX FOR (c:Customer) ON (c.mktsegment)",   # Q3: ~20 % of customers
}
# Deliberately NOT indexed (measured in iteration 5, docs/benchmark.md):
#   LineItem.shipdate: Q1 selects ~97 %; a forced index seek is slower than the label scan.
#   Order.orderdate:   the planner starts Q3 from it (o_orderdate < D keeps ~48 %): 3.1x db hits, 1.8x time.
#                      Q4 does 1.4x db hits with it and gains nothing in time.
#   Part.type (TEXT):  the planner prefers it over Part.size for Q2 and does 2.8x db hits.
#   Region.name:       5 nodes.

# Optional alternatives, measured in iteration 5.
OPTIONAL_INDEXES = {
    "part_type_text": "TEXT INDEX FOR (p:Part) ON (p.type)",  # Q2: supports ENDS WITH
}
OBSOLETE_INDEXES = ["order_orderdate"]  # dropped by create_schema if a previous version created it


def create_schema(driver: Driver, text_index: bool = False) -> None:
    for name, body in CONSTRAINTS.items():
        driver.execute_query(f"CREATE CONSTRAINT {name} IF NOT EXISTS {body}")
    indexes = dict(INDEXES)
    if text_index:
        indexes.update(OPTIONAL_INDEXES)
    for name, body in indexes.items():
        kind, rest = body.split(" INDEX ", 1)
        driver.execute_query(f"CREATE {kind} INDEX {name} IF NOT EXISTS {rest}")
    for name in OBSOLETE_INDEXES:
        drop_index(driver, name)
    driver.execute_query("CALL db.awaitIndexes(300)")


def drop_index(driver: Driver, name: str) -> None:
    driver.execute_query(f"DROP INDEX {name} IF EXISTS")


def reset_database(driver: Driver) -> None:
    """Deletes all data, constraints and indexes (except Neo4j's built-in lookup indexes)."""
    # CALL ... IN TRANSACTIONS needs an implicit (auto-commit) transaction: session.run, not execute_query.
    # Relationships first, in bounded batches: a DETACH DELETE of dense nodes (a Supplier has ~680
    # relationships) would put hundreds of thousands of deletions in one transaction and exhaust memory.
    with driver.session() as session:
        session.run(
            "MATCH ()-[r]->() CALL (r) { DELETE r } IN TRANSACTIONS OF 50000 ROWS"
        ).consume()
        session.run(
            "MATCH (n) CALL (n) { DELETE n } IN TRANSACTIONS OF 50000 ROWS"
        ).consume()
    for rec in driver.execute_query("SHOW CONSTRAINTS YIELD name").records:
        driver.execute_query(f"DROP CONSTRAINT {rec['name']} IF EXISTS")
    for rec in driver.execute_query(
        "SHOW INDEXES YIELD name, type WHERE type <> 'LOOKUP' RETURN name"
    ).records:
        driver.execute_query(f"DROP INDEX {rec['name']} IF EXISTS")


def show_schema(driver: Driver) -> None:
    print("Constraints:")
    for r in driver.execute_query(
        "SHOW CONSTRAINTS YIELD name, type, labelsOrTypes, properties"
    ).records:
        print(f"  {r['name']:<22} {r['type']:<20} {r['labelsOrTypes'][0]}{r['properties']}")
    print("Indexes:")
    for r in driver.execute_query(
        "SHOW INDEXES YIELD name, type, labelsOrTypes, properties, state, owningConstraint"
    ).records:
        owner = f"  (constraint {r['owningConstraint']})" if r["owningConstraint"] else ""
        target = f"{(r['labelsOrTypes'] or ['*'])[0]}{r['properties'] or ''}"
        print(f"  {r['name']:<22} {r['type']:<7} {target:<45} {r['state']}{owner}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--reset", action="store_true", help="wipe data and schema first")
    parser.add_argument("--text-index", action="store_true", help="create optional TEXT index on Part.type")
    parser.add_argument("--show", action="store_true", help="only list the current schema")
    args = parser.parse_args()

    with get_driver() as driver:
        if not args.show:
            if args.reset:
                reset_database(driver)
                print("Database reset.")
            create_schema(driver, text_index=args.text_index)
            print("Schema created.")
        show_schema(driver)


if __name__ == "__main__":
    main()

"""Quantitative evaluation of the design decisions (iteration 5), on the currently loaded database.

For every experiment: the schema is put in the required state (indexes dropped / created, model B
structures built), query caches are cleared, the query is run WARMUP times and then RUNS times
(median wall time reported), and a PROFILE gives total db hits, page-cache hits and the operators
that start the plan (to show which index, if any, the planner used).

Experiments (design decisions of docs/disseny.md):
  D4  indexes: Part.size / TEXT Part.type (Q2), Customer.mktsegment / Order.orderdate (Q3, Q4, finally not created),
      forced index on LineItem.shipdate (Q1)
  D6  Q1 over ShipDaySummary pre-aggregation
  D1  PARTSUPP as an edge (model A) vs as a node (model B) for Q2 and Q4

Usage (from src/, after `python load.py --sf 0.1 --reset --summaries`):
    python benchmark.py                 # writes benchmark.md (repo root) and docs/benchmark.json
"""
import argparse
import json
import statistics
import time
from dataclasses import dataclass, field
from pathlib import Path

from neo4j import Driver

from config import get_driver
from queries import QUERIES, default_params
from schema import create_schema, drop_index

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"

# ---------------------------------------------------------------- model B: PARTSUPP as a node
Q1_FORCED_SHIPDATE = QUERIES["Q1"].replace(
    "MATCH (l:LineItem)\n", "MATCH (l:LineItem)\nUSING INDEX l:LineItem(shipdate)\n"
)
Q2_MODEL_B = QUERIES["Q2"].replace(
    "MATCH (p)-[ps:SUPPLIED_BY]->(s:Supplier)",
    "MATCH (p)<-[:PS_OF_PART]-(ps:PartSupp)-[:PS_FROM_SUPPLIER]->(s:Supplier)",
)
Q4_MODEL_B = QUERIES["Q4"].replace(
    "-[:FROM_SUPPLIER]->(:Supplier)",
    "-[:OF_PARTSUPP]->(:PartSupp)-[:PS_FROM_SUPPLIER]->(:Supplier)",
)
assert Q1_FORCED_SHIPDATE != QUERIES["Q1"] and Q2_MODEL_B != QUERIES["Q2"] and Q4_MODEL_B != QUERIES["Q4"]

BUILD_MODEL_B = [
    """MATCH (p:Part)-[e:SUPPLIED_BY]->(s:Supplier)
       CALL (p, e, s) {
         CREATE (ps:PartSupp {availqty: e.availqty, supplycost: e.supplycost, comment: e.comment})
         CREATE (ps)-[:PS_OF_PART]->(p)
         CREATE (ps)-[:PS_FROM_SUPPLIER]->(s)
       } IN TRANSACTIONS OF 10000 ROWS""",
    """MATCH (l:LineItem)
       CALL (l) {
         MATCH (l)-[:OF_PART]->(p:Part)<-[:PS_OF_PART]-(ps:PartSupp)-[:PS_FROM_SUPPLIER]->(s:Supplier)
         WHERE (l)-[:FROM_SUPPLIER]->(s)
         CREATE (l)-[:OF_PARTSUPP]->(ps)
       } IN TRANSACTIONS OF 10000 ROWS""",
]
DROP_MODEL_B = "MATCH (ps:PartSupp) CALL (ps) { DETACH DELETE ps } IN TRANSACTIONS OF 10000 ROWS"

TEXT_TYPE = "TEXT INDEX FOR (p:Part) ON (p.type)"
SHIPDATE = "RANGE INDEX FOR (l:LineItem) ON (l.shipdate)"
ORDERDATE = "RANGE INDEX FOR (o:Order) ON (o.orderdate)"


@dataclass
class Experiment:
    query: str            # Q1..Q4 (for parameters and grouping)
    variant: str          # human-readable description
    cypher: str
    drop: list[str] = field(default_factory=list)            # base indexes removed for this run
    create: dict[str, str] = field(default_factory=dict)     # extra indexes created for this run
    model_b: bool = False


EXPERIMENTS = [
    Experiment("Q1", "base: label scan, no index on shipdate", QUERIES["Q1"]),
    Experiment("Q1", "forced RANGE index on shipdate", Q1_FORCED_SHIPDATE,
               create={"lineitem_shipdate": SHIPDATE}),
    Experiment("Q1", "ShipDaySummary pre-aggregation (D6)", QUERIES["Q1_SUMMARY"]),

    Experiment("Q2", "base: RANGE index on size", QUERIES["Q2"]),
    Experiment("Q2", "no index", QUERIES["Q2"], drop=["part_size"]),
    Experiment("Q2", "size + TEXT index on type", QUERIES["Q2"], create={"part_type_text": TEXT_TYPE}),
    Experiment("Q2", "only TEXT index on type", QUERIES["Q2"], drop=["part_size"],
               create={"part_type_text": TEXT_TYPE}),
    Experiment("Q2", "model B: PARTSUPP as node", Q2_MODEL_B, model_b=True),

    Experiment("Q3", "base: mktsegment index", QUERIES["Q3"]),
    Experiment("Q3", "+ orderdate index", QUERIES["Q3"], create={"order_orderdate": ORDERDATE}),
    Experiment("Q3", "no index", QUERIES["Q3"], drop=["customer_mktsegment"]),
    Experiment("Q3", "only orderdate index", QUERIES["Q3"], drop=["customer_mktsegment"],
               create={"order_orderdate": ORDERDATE}),

    Experiment("Q4", "base: no index (entry through Region)", QUERIES["Q4"]),
    Experiment("Q4", "+ orderdate index", QUERIES["Q4"], create={"order_orderdate": ORDERDATE}),
    Experiment("Q4", "model B: PARTSUPP as node", Q4_MODEL_B, model_b=True),
]


def _run_auto_commit(driver: Driver, cypher: str) -> None:
    with driver.session() as session:  # CALL ... IN TRANSACTIONS needs an implicit transaction
        session.run(cypher).consume()


def _profile_totals(plan: dict) -> tuple[int, int, int]:
    """Total db hits, page-cache hits and misses over the whole PROFILE tree."""
    hits = plan.get("dbHits", 0)
    pc_hits = plan.get("pageCacheHits", 0)
    pc_miss = plan.get("pageCacheMisses", 0)
    for child in plan.get("children", []):
        h, p, m = _profile_totals(child)
        hits, pc_hits, pc_miss = hits + h, pc_hits + p, pc_miss + m
    return hits, pc_hits, pc_miss


def _plan_leaves(plan: dict) -> list[str]:
    """The operators that produce the first rows (leaves), e.g. 'NodeIndexSeek(p:Part(size))'."""
    if not plan.get("children"):
        op = plan["operatorType"].split("@")[0]
        details = plan.get("args", {}).get("Details", "")
        return [f"{op} {details}".strip()]
    return [leaf for child in plan["children"] for leaf in _plan_leaves(child)]


def run_experiment(driver: Driver, exp: Experiment, warmup: int, runs: int) -> dict:
    for name in exp.drop:
        drop_index(driver, name)
    for name, body in exp.create.items():
        kind, rest = body.split(" INDEX ", 1)
        driver.execute_query(f"CREATE {kind} INDEX {name} IF NOT EXISTS {rest}")
    driver.execute_query("CALL db.awaitIndexes(600)")
    driver.execute_query("CALL db.clearQueryCaches()")

    params = default_params()[exp.query]
    try:
        for _ in range(warmup):
            driver.execute_query(exp.cypher, params)
        times, rows = [], 0
        for _ in range(runs):
            t0 = time.perf_counter()
            rows = len(driver.execute_query(exp.cypher, params).records)
            times.append((time.perf_counter() - t0) * 1000)
        profile = driver.execute_query("PROFILE " + exp.cypher, params).summary.profile
        db_hits, pc_hits, pc_miss = _profile_totals(profile)
        return {
            "query": exp.query, "variant": exp.variant, "rows": rows,
            "median_ms": round(statistics.median(times), 1),
            "min_ms": round(min(times), 1), "max_ms": round(max(times), 1),
            "db_hits": db_hits, "page_cache_hits": pc_hits, "page_cache_misses": pc_miss,
            "plan_leaves": _plan_leaves(profile),
        }
    finally:
        for name in exp.create:
            drop_index(driver, name)
        create_schema(driver)  # restores any dropped base index (idempotent)


def database_stats(driver: Driver) -> dict:
    q = lambda s: driver.execute_query(s).records[0]["n"]
    return {
        "nodes": q("MATCH (n) RETURN count(n) AS n"),
        "relationships": q("MATCH ()-[r]->() RETURN count(r) AS n"),
        "lineitems": q("MATCH (l:LineItem) RETURN count(l) AS n"),
    }


def write_report(results: list[dict], stats: dict, model_b_build_s: float, args) -> None:
    DOCS.mkdir(exist_ok=True)
    (DOCS / "benchmark.json").write_text(
        json.dumps({"stats": stats, "model_b_build_s": model_b_build_s, "results": results}, indent=2),
        encoding="utf-8",
    )
    lines = [
        "# Iteració 5 — Resultats del benchmark",
        "",
        f"Generat per `src/benchmark.py`. Base de dades: {stats['nodes']:,} nodes, "
        f"{stats['relationships']:,} relacions ({stats['lineitems']:,} LineItem). "
        f"Paràmetres de validació TPC-H (`default_params()`). Temps: mediana de {args.runs} execucions "
        f"després de {args.warmup} d'escalfament (memòria cau calenta), inclou el viatge pel driver.",
        "",
    ]
    for query in ["Q1", "Q2", "Q3", "Q4"]:
        rs = [r for r in results if r["query"] == query]
        base = rs[0]
        lines += [f"## {query}", "",
                  "| Variant | Files | Mediana (ms) | db hits | vs base (db hits) | Operadors inicials |",
                  "|---|---:|---:|---:|---:|---|"]
        for r in rs:
            ratio = r["db_hits"] / base["db_hits"] if base["db_hits"] else float("nan")
            leaves = "<br>".join(f"`{l}`" for l in r["plan_leaves"])
            lines.append(f"| {r['variant']} | {r['rows']} | {r['median_ms']:,} | {r['db_hits']:,} | "
                         f"{ratio:.2f}× | {leaves} |")
        lines.append("")
    lines += [f"Construcció del model B (PARTSUPP com a node) sobre les dades carregades: {model_b_build_s:.1f} s.", ""]
    (ROOT / "benchmark.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--warmup", type=int, default=2)
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()

    results = []
    with get_driver() as driver:
        create_schema(driver)
        stats = database_stats(driver)
        print(f"Database: {stats}")
        for exp in [e for e in EXPERIMENTS if not e.model_b]:
            r = run_experiment(driver, exp, args.warmup, args.runs)
            results.append(r)
            print(f"  {r['query']} {r['variant']:<42} {r['median_ms']:>9.1f} ms {r['db_hits']:>12,} db hits")

        print("Building model B (PARTSUPP as node)...")
        t0 = time.perf_counter()
        for stmt in BUILD_MODEL_B:
            _run_auto_commit(driver, stmt)
        model_b_build_s = time.perf_counter() - t0
        try:
            for exp in [e for e in EXPERIMENTS if e.model_b]:
                r = run_experiment(driver, exp, args.warmup, args.runs)
                results.append(r)
                print(f"  {r['query']} {r['variant']:<42} {r['median_ms']:>9.1f} ms {r['db_hits']:>12,} db hits")
        finally:
            _run_auto_commit(driver, DROP_MODEL_B)

    order = {e.variant + e.query: i for i, e in enumerate(EXPERIMENTS)}
    results.sort(key=lambda r: order[r["variant"] + r["query"]])
    write_report(results, stats, model_b_build_s, args)
    print(f"Report written to {ROOT / 'benchmark.md'}")


if __name__ == "__main__":
    main()

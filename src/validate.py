"""Validates the Cypher queries against the original SQL of the lab statement, run on SQLite.

The same generator (same SF and seed) is loaded into an in-memory SQLite database in relational form.
Each query runs on both systems with the same parameters and the results are compared row by row,
in order, with a float tolerance (sums are accumulated in a different order).

Usage (from src/, after `python load.py --sf X --seed Y --summaries` with the same SF and seed):
    python validate.py --sf 0.01 --runs 10
"""
import argparse
import math
import random
import sqlite3
from datetime import date

from config import get_driver
from generate import TpchGenerator
from queries import QUERIES, default_params, random_params

SQL_SCHEMA = """
CREATE TABLE region   (r_regionkey INT PRIMARY KEY, r_name TEXT, r_comment TEXT);
CREATE TABLE nation   (n_nationkey INT PRIMARY KEY, n_name TEXT, n_regionkey INT, n_comment TEXT);
CREATE TABLE supplier (s_suppkey INT PRIMARY KEY, s_name TEXT, s_address TEXT, s_nationkey INT,
                       s_phone TEXT, s_acctbal REAL, s_comment TEXT);
CREATE TABLE customer (c_custkey INT PRIMARY KEY, c_name TEXT, c_address TEXT, c_nationkey INT,
                       c_phone TEXT, c_acctbal REAL, c_mktsegment TEXT, c_comment TEXT);
CREATE TABLE part     (p_partkey INT PRIMARY KEY, p_name TEXT, p_mfgr TEXT, p_brand TEXT, p_type TEXT,
                       p_size INT, p_container TEXT, p_retailprice REAL, p_comment TEXT);
CREATE TABLE partsupp (ps_partkey INT, ps_suppkey INT, ps_availqty INT, ps_supplycost REAL,
                       ps_comment TEXT, PRIMARY KEY (ps_partkey, ps_suppkey));
CREATE TABLE orders   (o_orderkey INT PRIMARY KEY, o_custkey INT, o_orderstatus TEXT, o_totalprice REAL,
                       o_orderdate TEXT, o_orderpriority TEXT, o_clerk TEXT, o_shippriority INT,
                       o_comment TEXT);
CREATE TABLE lineitem (l_orderkey INT, l_partkey INT, l_suppkey INT, l_linenumber INT, l_quantity REAL,
                       l_extendedprice REAL, l_discount REAL, l_tax REAL, l_returnflag TEXT,
                       l_linestatus TEXT, l_shipdate TEXT, l_commitdate TEXT, l_receiptdate TEXT,
                       l_shipinstruct TEXT, l_shipmode TEXT, l_comment TEXT,
                       PRIMARY KEY (l_orderkey, l_linenumber));
"""

# The SQL of the lab statement. SQLite has no date type: ISO strings compare correctly, and
# "date + interval '1' year" is passed in already computed (:date_end).
SQL = {
    "Q1": """
        SELECT l_returnflag, l_linestatus, sum(l_quantity) AS sum_qty,
               sum(l_extendedprice) AS sum_base_price,
               sum(l_extendedprice*(1-l_discount)) AS sum_disc_price,
               sum(l_extendedprice*(1-l_discount)*(1+l_tax)) AS sum_charge,
               avg(l_quantity) AS avg_qty, avg(l_extendedprice) AS avg_price,
               avg(l_discount) AS avg_disc, count(*) AS count_order
        FROM lineitem WHERE l_shipdate <= :date
        GROUP BY l_returnflag, l_linestatus ORDER BY l_returnflag, l_linestatus""",
    "Q2": """
        SELECT s_acctbal, s_name, n_name, p_partkey, p_mfgr, s_address, s_phone, s_comment
        FROM part, supplier, partsupp, nation, region
        WHERE p_partkey = ps_partkey AND s_suppkey = ps_suppkey
          AND p_size = :size AND p_type LIKE '%' || :type
          AND s_nationkey = n_nationkey AND n_regionkey = r_regionkey AND r_name = :region
          AND ps_supplycost = (
              SELECT min(ps_supplycost) FROM partsupp, supplier, nation, region
              WHERE p_partkey = ps_partkey AND s_suppkey = ps_suppkey
                AND s_nationkey = n_nationkey AND n_regionkey = r_regionkey AND r_name = :region)
        ORDER BY s_acctbal DESC, n_name, s_name, p_partkey""",
    "Q3": """
        SELECT l_orderkey, sum(l_extendedprice*(1-l_discount)) AS revenue, o_orderdate, o_shippriority
        FROM customer, orders, lineitem
        WHERE c_mktsegment = :segment AND c_custkey = o_custkey AND l_orderkey = o_orderkey
          AND o_orderdate < :date1 AND l_shipdate > :date2
        GROUP BY l_orderkey, o_orderdate, o_shippriority
        ORDER BY revenue DESC, o_orderdate""",
    "Q4": """
        SELECT n_name, sum(l_extendedprice * (1 - l_discount)) AS revenue
        FROM customer, orders, lineitem, supplier, nation, region
        WHERE c_custkey = o_custkey AND l_orderkey = o_orderkey AND l_suppkey = s_suppkey
          AND c_nationkey = s_nationkey AND s_nationkey = n_nationkey AND n_regionkey = r_regionkey
          AND r_name = :region AND o_orderdate >= :date AND o_orderdate < :date_end
        GROUP BY n_name ORDER BY revenue DESC""",
}
SQL["Q1_SUMMARY"] = SQL["Q1"]


def _insert(db: sqlite3.Connection, table: str, prefix: str, rows: list[dict]) -> None:
    if not rows:
        return
    cols = [c for c in rows[0] if c != "lines"]
    sql = (f"INSERT INTO {table} ({', '.join(prefix + c for c in cols)}) "
           f"VALUES ({', '.join('?' * len(cols))})")
    db.executemany(sql, [[_sql_value(r[c]) for c in cols] for r in rows])


def _sql_value(v):
    return v.isoformat() if isinstance(v, date) else v


def build_sqlite(gen: TpchGenerator) -> sqlite3.Connection:
    db = sqlite3.connect(":memory:")
    db.executescript(SQL_SCHEMA)
    _insert(db, "region", "r_", gen.regions())
    _insert(db, "nation", "n_", gen.nations())
    _insert(db, "supplier", "s_", gen.suppliers())
    _insert(db, "customer", "c_", gen.customers())
    _insert(db, "part", "p_", gen.parts())
    _insert(db, "partsupp", "ps_", gen.partsupps())
    for batch in gen.orders():
        _insert(db, "orders", "o_", batch)
        _insert(db, "lineitem", "l_", [line for o in batch for line in o["lines"]])
    db.commit()
    return db


def _sql_params(name: str, params: dict) -> dict:
    p = {k: _sql_value(v) for k, v in params.items()}
    if name == "Q4":
        d = params["date"]
        p["date_end"] = d.replace(year=d.year + 1).isoformat()
    return p


def _same(a, b) -> bool:
    if isinstance(a, float) or isinstance(b, float):
        return math.isclose(a, b, rel_tol=1e-9, abs_tol=1e-6)
    return a == b


def _normalise(v):
    return v.to_native().isoformat() if hasattr(v, "to_native") else v


def compare(name: str, neo_rows: list[list], sql_rows: list[tuple]) -> str | None:
    """Returns None if equal, otherwise a description of the first difference."""
    if len(neo_rows) != len(sql_rows):
        return f"row count differs: Neo4j {len(neo_rows)} vs SQL {len(sql_rows)}"
    for i, (a, b) in enumerate(zip(neo_rows, sql_rows)):
        a = [_normalise(v) for v in a]
        if len(a) != len(b) or not all(_same(x, y) for x, y in zip(a, b)):
            return f"row {i} differs:\n    Neo4j {a}\n    SQL   {list(b)}"
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--sf", type=float, default=0.01)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--runs", type=int, default=10, help="random parameter sets besides the default")
    args = parser.parse_args()

    print(f"Building SQLite copy (SF={args.sf}, seed {args.seed})...")
    db = build_sqlite(TpchGenerator(sf=args.sf, seed=args.seed))

    rng = random.Random(0)
    param_sets = [default_params()] + [random_params(rng) for _ in range(args.runs)]
    failures = 0
    with get_driver() as driver:
        for name, cypher in QUERIES.items():
            row_counts = []
            for params in param_sets:
                p = params[name]
                neo = [list(r.values()) for r in driver.execute_query(cypher, p).records]
                sql = db.execute(SQL[name], _sql_params(name, p)).fetchall()
                diff = compare(name, neo, sql)
                row_counts.append(len(sql))
                if diff:
                    failures += 1
                    print(f"  FAIL {name} {p}: {diff}")
            print(f"  {name:<11} checked {len(param_sets)} parameter sets, rows per run: {row_counts}")
    print("ALL QUERIES MATCH THE SQL" if failures == 0 else f"{failures} MISMATCHES")
    raise SystemExit(1 if failures else 0)


if __name__ == "__main__":
    main()

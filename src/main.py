"""CBDE Lab 6 — TPC-H as a graph in Neo4j: creates the schema, inserts sample data and runs Q1-Q4.

Usage (from src/):
    python main.py                               # reset, load SF=0.01 and run the 4 queries
    python main.py --skip-load                   # only run the queries on the current database
    python main.py --skip-load --q2-region ASIA --q2-size 20 --q3-segment MACHINERY
Parameters default to the TPC-H validation values (spec section 2.4).
"""
import argparse
import time
from datetime import date

from config import get_driver
from generate import TpchGenerator
from load import build_summaries, load_all, print_counts
from queries import QUERIES, default_params
from schema import create_schema, reset_database


def _fmt(v) -> str:
    if isinstance(v, float):
        return f"{v:,.2f}"
    if hasattr(v, "to_native"):
        return v.to_native().isoformat()
    return str(v)


def print_table(keys: list[str], rows: list[list], max_rows: int) -> None:
    cells = [[_fmt(v) for v in r] for r in rows[:max_rows]]
    widths = [min(30, max([len(k)] + [len(c[i]) for c in cells])) for i, k in enumerate(keys)]
    print("  " + " | ".join(k.ljust(w) for k, w in zip(keys, widths)))
    print("  " + "-+-".join("-" * w for w in widths))
    for c in cells:
        print("  " + " | ".join(v[:w].ljust(w) for v, w in zip(c, widths)))
    if len(rows) > max_rows:
        print(f"  ... ({len(rows) - max_rows} more rows)")


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--sf", type=float, default=0.01, help="scale factor of the sample data")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--skip-load", action="store_true", help="do not reset/load, query current data")
    p.add_argument("--max-rows", type=int, default=10, help="rows printed per query")
    d = default_params()
    p.add_argument("--q1-date", type=date.fromisoformat, default=d["Q1"]["date"])
    p.add_argument("--q2-size", type=int, default=d["Q2"]["size"])
    p.add_argument("--q2-type", default=d["Q2"]["type"])
    p.add_argument("--q2-region", default=d["Q2"]["region"])
    p.add_argument("--q3-segment", default=d["Q3"]["segment"])
    p.add_argument("--q3-date1", type=date.fromisoformat, default=d["Q3"]["date1"])
    p.add_argument("--q3-date2", type=date.fromisoformat, default=d["Q3"]["date2"])
    p.add_argument("--q4-region", default=d["Q4"]["region"])
    p.add_argument("--q4-date", type=date.fromisoformat, default=d["Q4"]["date"])
    return p.parse_args()


def main() -> None:
    args = parse_args()
    params = {
        "Q1": {"date": args.q1_date},
        "Q1_SUMMARY": {"date": args.q1_date},
        "Q2": {"size": args.q2_size, "type": args.q2_type, "region": args.q2_region},
        "Q3": {"segment": args.q3_segment, "date1": args.q3_date1, "date2": args.q3_date2},
        "Q4": {"region": args.q4_region, "date": args.q4_date},
    }

    with get_driver() as driver:
        if not args.skip_load:
            print(f"== Creating schema and loading sample data (SF={args.sf}, seed {args.seed})")
            reset_database(driver)
            create_schema(driver)
            load_all(driver, TpchGenerator(sf=args.sf, seed=args.seed))
            build_summaries(driver)
            print_counts(driver)

        for name, cypher in QUERIES.items():
            if name == "Q1_SUMMARY" and not driver.execute_query(
                "MATCH (d:ShipDaySummary) RETURN count(d) > 0 AS ok"
            ).records[0]["ok"]:
                continue
            t0 = time.perf_counter()
            result = driver.execute_query(cypher, params[name])
            ms = (time.perf_counter() - t0) * 1000
            print(f"\n== {name} {params[name]}  ->  {len(result.records)} rows in {ms:.0f} ms")
            print_table(result.keys, [list(r.values()) for r in result.records], args.max_rows)


if __name__ == "__main__":
    main()

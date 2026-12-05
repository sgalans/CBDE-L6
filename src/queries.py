"""The 4 workload queries in Cypher, adapted to the graph model of docs/disseny.md.

Every query is parameterised (never string-concatenated). Output column names match the SQL ones.
`default_params()` gives the TPC-H validation parameters; `random_params()` draws them from the
ranges of the TPC-H specification (section 2.4), used to validate against SQLite.
"""
import random
from datetime import date, timedelta

from generate import REGIONS, SEGMENTS, TYPE_S3

# Q1 — Pricing summary report. Full scan of LineItem: the predicate keeps ~97 % of the rows, so no
# index on shipdate (D4). Grouping keys are the non-aggregated columns of RETURN.
Q1 = """
MATCH (l:LineItem)
WHERE l.shipdate <= $date
RETURN l.returnflag AS l_returnflag,
       l.linestatus AS l_linestatus,
       sum(l.quantity) AS sum_qty,
       sum(l.extendedprice) AS sum_base_price,
       sum(l.extendedprice * (1 - l.discount))
         AS sum_disc_price,
       sum(l.extendedprice * (1 - l.discount) * (1 + l.tax))
         AS sum_charge,
       avg(l.quantity) AS avg_qty,
       avg(l.extendedprice) AS avg_price,
       avg(l.discount) AS avg_disc,
       count(*) AS count_order
ORDER BY l_returnflag, l_linestatus
"""

# Q1 over the optional pre-aggregated ShipDaySummary nodes (D6): ~2,500 days x 4 groups instead of
# every LineItem. Averages are derived exactly as sum / count.
Q1_SUMMARY = """
MATCH (d:ShipDaySummary)
WHERE d.shipdate <= $date
WITH d.returnflag AS l_returnflag,
     d.linestatus AS l_linestatus,
     sum(d.sumQty) AS sum_qty,
     sum(d.sumBasePrice) AS sum_base_price,
     sum(d.sumDiscPrice) AS sum_disc_price,
     sum(d.sumCharge) AS sum_charge,
     sum(d.sumDisc) AS sum_disc,
     sum(d.count) AS count_order
RETURN l_returnflag, l_linestatus, sum_qty, sum_base_price,
       sum_disc_price, sum_charge,
       sum_qty / count_order AS avg_qty,
       sum_base_price / count_order AS avg_price,
       sum_disc / count_order AS avg_disc,
       count_order
ORDER BY l_returnflag, l_linestatus
"""

# Q2 — Minimum cost supplier. Starts from the RANGE index on Part.size (~2 %), filters the type suffix,
# and follows the PARTSUPP edges (D1) to the supplier, its nation and region. The correlated subquery
# of the SQL becomes a single pass: group the offers per part, keep those at the minimum cost.
Q2 = """
MATCH (p:Part)
WHERE p.size = $size AND p.type ENDS WITH $type
MATCH (p)-[ps:SUPPLIED_BY]->(s:Supplier)
      -[:IN_NATION]->(n:Nation)
      -[:IN_REGION]->(:Region {name: $region})
WITH p, min(ps.supplycost) AS min_cost,
     collect({cost: ps.supplycost, s: s, n: n}) AS offers
UNWIND offers AS offer
WITH p, offer WHERE offer.cost = min_cost
WITH p, offer.s AS s, offer.n AS n
RETURN s.acctbal AS s_acctbal, s.name AS s_name,
       n.name AS n_name, p.partkey AS p_partkey,
       p.mfgr AS p_mfgr, s.address AS s_address,
       s.phone AS s_phone, s.comment AS s_comment
ORDER BY s_acctbal DESC, n_name, s_name, p_partkey
"""

# Q3 — Shipping priority. Starts from the RANGE index on Customer.mktsegment (~20 %), filters orders
# by date while traversing, then the lineitems. Grouping by the order node is the same as grouping by
# (orderkey, orderdate, shippriority), since those are functionally dependent on the order.
Q3 = """
MATCH (c:Customer {mktsegment: $segment})
      -[:PLACED]->(o:Order)
WHERE o.orderdate < $date1
MATCH (o)-[:CONTAINS]->(l:LineItem)
WHERE l.shipdate > $date2
WITH o, sum(l.extendedprice * (1 - l.discount)) AS revenue
RETURN o.orderkey AS l_orderkey, revenue,
       o.orderdate AS o_orderdate,
       o.shippriority AS o_shippriority
ORDER BY revenue DESC, o_orderdate
"""

# Q4 — Local supplier volume (TPC-H Q5). Enters through the region (5 nations). The join condition
# c_nationkey = s_nationkey becomes the SAME node n at both ends of the pattern (D3).
Q4 = """
MATCH (:Region {name: $region})<-[:IN_REGION]-(n:Nation)
      <-[:IN_NATION]-(:Customer)-[:PLACED]->(o:Order)
WHERE o.orderdate >= $date
  AND o.orderdate < $date + duration('P1Y')
MATCH (o)-[:CONTAINS]->(l:LineItem)
      -[:FROM_SUPPLIER]->(:Supplier)-[:IN_NATION]->(n)
RETURN n.name AS n_name,
       sum(l.extendedprice * (1 - l.discount)) AS revenue
ORDER BY revenue DESC
"""

QUERIES = {"Q1": Q1, "Q1_SUMMARY": Q1_SUMMARY, "Q2": Q2, "Q3": Q3, "Q4": Q4}


def default_params() -> dict[str, dict]:
    """TPC-H validation parameters (spec section 2.4)."""
    return {
        "Q1": {"date": date(1998, 12, 1) - timedelta(days=90)},
        "Q1_SUMMARY": {"date": date(1998, 12, 1) - timedelta(days=90)},
        "Q2": {"size": 15, "type": "BRASS", "region": "EUROPE"},
        "Q3": {"segment": "BUILDING", "date1": date(1995, 3, 15), "date2": date(1995, 3, 15)},
        "Q4": {"region": "ASIA", "date": date(1994, 1, 1)},
    }


def random_params(rng: random.Random) -> dict[str, dict]:
    """Parameters drawn from the TPC-H substitution ranges (spec section 2.4)."""
    q1_date = date(1998, 12, 1) - timedelta(days=rng.randint(60, 120))
    q3_date = date(1995, 3, rng.randint(1, 31))
    return {
        "Q1": {"date": q1_date},
        "Q1_SUMMARY": {"date": q1_date},
        "Q2": {"size": rng.randint(1, 50), "type": rng.choice(TYPE_S3), "region": rng.choice(REGIONS)},
        "Q3": {"segment": rng.choice(SEGMENTS), "date1": q3_date, "date2": q3_date},
        "Q4": {"region": rng.choice(REGIONS), "date": date(rng.randint(1993, 1997), 1, 1)},
    }

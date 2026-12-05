# Graph Databases: Neo4j — CBDE Lab 6

## 1. Objectives

As Yogi Berra said, "In theory there's no difference between theory and practice. But in practice, there is". This statement is especially true for NOSQL databases.

This is a hands-on lab to get familiar with Graph Databases. Given a database schema and a query workload, you are supposed to:

- Decide how to design the database.
- Query the database created in order to answer each of the queries.

Try not to think relational-wise and also grasp the subtle details. That is, get familiar with the pros and cons of such systems so that in the future you can decide when to use them.

## 2. Lab organization

- **Session 1**: the lecturer will be present at the lab to solve doubts and help prepare the final deliverables.
- **Session 2 (date)**: you must upload the deliverables specified in this document.

### 2.1 Tools

This lab requires **Neo4j**, installed on your own laptop.

### 2.2 Setting up the environment

- Set Neo4j up on your laptop. Basic manual: https://neo4j.com/docs/desktop-manual/current/
- Decide what API you want to use: https://neo4j.com/docs/getting-started/languages-guides/
- Get familiar with the basics: create a project, include Neo4j in it, insert some nodes and edges.

The training is up to you (full list of official manuals: https://neo4j.com/docs/). Expect a couple of hours to set up the environment and learn the basics.

## 3. Session statement

Consider the **TPC-H benchmark** (http://www.tpc.org/tpch/); its schema is in the Appendix. You must **design this database in Neo4j (model it as a graph) so that the performance of the queries below is optimal**. You may want to consider indexes.

### Deliverables

1. **A PDF explanation document (3 pages long)**, including:
   - The chosen structure for your Neo4j database (nodes, edges, and node/edge properties).
   - A clear, **quantitative** justification of your design decisions in terms of query performance, maintainability, non-redundancy, etc. (as discussed in the theory lecture). Justify the creation of nodes/edges to speed up the queries, and of indexes (if any).
   - The definition in **Cypher** (https://neo4j.com/docs/cypher-manual/current/) of the 4 queries below, according to your design.
2. **A program (Java, Python, etc.)** with your solution, containing:
   - Some inserts of sample nodes and edges matching the structure described in the document.
   - Your code to implement and execute the queries.

### Query workload (in SQL; adapt it to Neo4j)

#### Query 1

```sql
SELECT l_returnflag, l_linestatus,
       sum(l_quantity) as sum_qty,
       sum(l_extendedprice) as sum_base_price,
       sum(l_extendedprice*(1-l_discount)) as sum_disc_price,
       sum(l_extendedprice*(1-l_discount)*(1+l_tax)) as sum_charge,
       avg(l_quantity) as avg_qty,
       avg(l_extendedprice) as avg_price,
       avg(l_discount) as avg_disc,
       count(*) as count_order
FROM lineitem
WHERE l_shipdate <= '[date]'
GROUP BY l_returnflag, l_linestatus
ORDER BY l_returnflag, l_linestatus;
```

`[date]` is a constant that may vary between executions.

#### Query 2

```sql
SELECT s_acctbal, s_name, n_name, p_partkey, p_mfgr, s_address, s_phone, s_comment
FROM part, supplier, partsupp, nation, region
WHERE p_partkey = ps_partkey AND s_suppkey = ps_suppkey
  AND p_size = [SIZE] AND p_type like '%[TYPE]'
  AND s_nationkey = n_nationkey AND n_regionkey = r_regionkey
  AND r_name = '[REGION]'
  AND ps_supplycost = (
      SELECT min(ps_supplycost)
      FROM partsupp, supplier, nation, region
      WHERE p_partkey = ps_partkey AND s_suppkey = ps_suppkey
        AND s_nationkey = n_nationkey AND n_regionkey = r_regionkey
        AND r_name = '[REGION]')
ORDER BY s_acctbal desc, n_name, s_name, p_partkey;
```

`[SIZE]`, `[TYPE]` and `[REGION]` are constants that may vary between executions.

#### Query 3

```sql
SELECT l_orderkey, sum(l_extendedprice*(1-l_discount)) as revenue,
       o_orderdate, o_shippriority
FROM customer, orders, lineitem
WHERE c_mktsegment = '[SEGMENT]' AND c_custkey = o_custkey
  AND l_orderkey = o_orderkey
  AND o_orderdate < '[DATE1]' AND l_shipdate > '[DATE2]'
GROUP BY l_orderkey, o_orderdate, o_shippriority
ORDER BY revenue desc, o_orderdate;
```

`[SEGMENT]`, `[DATE1]` and `[DATE2]` are constants that may vary between executions.

#### Query 4

```sql
SELECT n_name, sum(l_extendedprice * (1 - l_discount)) as revenue
FROM customer, orders, lineitem, supplier, nation, region
WHERE c_custkey = o_custkey AND l_orderkey = o_orderkey
  AND l_suppkey = s_suppkey AND c_nationkey = s_nationkey
  AND s_nationkey = n_nationkey AND n_regionkey = r_regionkey
  AND r_name = '[REGION]'
  AND o_orderdate >= date '[DATE]'
  AND o_orderdate < date '[DATE]' + interval '1' year
GROUP BY n_name
ORDER BY revenue desc;
```

`[DATE]` and `[REGION]` are constants that may vary between executions.

## 4. Submission

Upload to the Moodle activity **BEFORE the deadline** a **.zip** file containing:

- The **PDF** with the graph database design, its justification and the Cypher queries. **It must contain the names of the team members.**
- The **code** implementing the creation of a sample graph and the queries.

Failing to send these files in time will invalidate the whole session.

## 5. Appendix — TPC-H schema

> For information only (to understand each attribute and table). Ignore extra info about insertion rules, etc.

### 1.2 Entities, relationships and cardinalities (Figure 2: The TPC-H Schema)

Eight base tables. Arrows in the original figure point in the direction of the one-to-many relationships. SF = Scale Factor.

| Table (prefix) | Cardinality | Columns |
|---|---|---|
| PART (P_) | SF × 200,000 | PARTKEY, NAME, MFGR, BRAND, TYPE, SIZE, CONTAINER, RETAILPRICE, COMMENT |
| SUPPLIER (S_) | SF × 10,000 | SUPPKEY, NAME, ADDRESS, NATIONKEY, PHONE, ACCTBAL, COMMENT |
| PARTSUPP (PS_) | SF × 800,000 | PARTKEY, SUPPKEY, AVAILQTY, SUPPLYCOST, COMMENT |
| CUSTOMER (C_) | SF × 150,000 | CUSTKEY, NAME, ADDRESS, NATIONKEY, PHONE, ACCTBAL, MKTSEGMENT, COMMENT |
| ORDERS (O_) | SF × 1,500,000 | ORDERKEY, CUSTKEY, ORDERSTATUS, TOTALPRICE, ORDERDATE, ORDERPRIORITY, CLERK, SHIPPRIORITY, COMMENT |
| LINEITEM (L_) | SF × 6,000,000 (approx.) | ORDERKEY, PARTKEY, SUPPKEY, LINENUMBER, QUANTITY, EXTENDEDPRICE, DISCOUNT, TAX, RETURNFLAG, LINESTATUS, SHIPDATE, COMMITDATE, RECEIPTDATE, SHIPINSTRUCT, SHIPMODE, COMMENT |
| NATION (N_) | 25 | NATIONKEY, NAME, REGIONKEY, COMMENT |
| REGION (R_) | 5 | REGIONKEY, NAME, COMMENT |

**Relationships (one-to-many, from the figure):**

- REGION → NATION (`N_REGIONKEY`)
- NATION → SUPPLIER (`S_NATIONKEY`)
- NATION → CUSTOMER (`C_NATIONKEY`)
- PART → PARTSUPP (`PS_PARTKEY`)
- SUPPLIER → PARTSUPP (`PS_SUPPKEY`)
- CUSTOMER → ORDERS (`O_CUSTKEY`)
- ORDERS → LINEITEM (`L_ORDERKEY`)
- PARTSUPP → LINEITEM (`L_PARTKEY`, `L_SUPPKEY`)

### 1.3 Datatype definitions

- **Identifier**: holds any key value generated for that column; at least 2,147,483,647 unique values. (Usually an integer; for SF > 300 may need 8-byte integer, decimal or string.)
- **Integer**: exact integer values in at least the range -2,147,483,646 to 2,147,483,647.
- **Decimal**: range -9,999,999,999.99 to +9,999,999,999.99 in increments of 0.01.
- **Big Decimal**: Decimal, large enough for aggregated values in temporary tables.
- **Fixed text, size N**: string of fixed length N (shorter strings padded with spaces).
- **Variable text, size N**: string of variable length up to N.
- **Date**: external representation `YYYY-MM-DD`; must cover at least 14 consecutive years.

The chosen implementation datatype must be applied consistently to all instances of a datatype definition, except identifier columns.

### 1.4 Table layouts

PK/FK annotations are informative only.

#### PART — SF × 200,000 rows

| Column | Datatype | Comment |
|---|---|---|
| P_PARTKEY | identifier | **PK** |
| P_NAME | variable text, 55 | |
| P_MFGR | fixed text, 25 | |
| P_BRAND | fixed text, 10 | |
| P_TYPE | variable text, 25 | |
| P_SIZE | integer | |
| P_CONTAINER | fixed text, 10 | |
| P_RETAILPRICE | decimal | |
| P_COMMENT | variable text, 23 | |

#### SUPPLIER — SF × 10,000 rows

| Column | Datatype | Comment |
|---|---|---|
| S_SUPPKEY | identifier | **PK** |
| S_NAME | fixed text, 25 | |
| S_ADDRESS | variable text, 40 | |
| S_NATIONKEY | identifier | FK → N_NATIONKEY |
| S_PHONE | fixed text, 15 | |
| S_ACCTBAL | decimal | |
| S_COMMENT | variable text, 101 | |

#### PARTSUPP — SF × 800,000 rows

| Column | Datatype | Comment |
|---|---|---|
| PS_PARTKEY | identifier | **PK** (part 1), FK → P_PARTKEY |
| PS_SUPPKEY | identifier | **PK** (part 2), FK → S_SUPPKEY |
| PS_AVAILQTY | integer | |
| PS_SUPPLYCOST | decimal | |
| PS_COMMENT | variable text, 199 | |

#### CUSTOMER — SF × 150,000 rows

| Column | Datatype | Comment |
|---|---|---|
| C_CUSTKEY | identifier | **PK** |
| C_NAME | variable text, 25 | |
| C_ADDRESS | variable text, 40 | |
| C_NATIONKEY | identifier | FK → N_NATIONKEY |
| C_PHONE | fixed text, 15 | |
| C_ACCTBAL | decimal | |
| C_MKTSEGMENT | fixed text, 10 | |
| C_COMMENT | variable text, 117 | |

#### ORDERS — SF × 1,500,000 rows (sparsely populated)

| Column | Datatype | Comment |
|---|---|---|
| O_ORDERKEY | identifier | **PK** |
| O_CUSTKEY | identifier | FK → C_CUSTKEY |
| O_ORDERSTATUS | fixed text, 1 | |
| O_TOTALPRICE | decimal | |
| O_ORDERDATE | date | |
| O_ORDERPRIORITY | fixed text, 15 | |
| O_CLERK | fixed text, 15 | |
| O_SHIPPRIORITY | integer | |
| O_COMMENT | variable text, 79 | |

> Orders are not present for all customers: one-third of the customers have no orders. Orders are assigned at random to two-thirds of the customers, to exercise how the DBMS handles "dead data" in joins.

#### LINEITEM — ≈ SF × 6,000,000 rows

| Column | Datatype | Comment |
|---|---|---|
| L_ORDERKEY | identifier | **PK** (part 1), FK → O_ORDERKEY |
| L_PARTKEY | identifier | FK → P_PARTKEY; first part of compound FK → (PS_PARTKEY, PS_SUPPKEY) |
| L_SUPPKEY | identifier | FK → S_SUPPKEY; second part of compound FK → (PS_PARTKEY, PS_SUPPKEY) |
| L_LINENUMBER | integer | **PK** (part 2) |
| L_QUANTITY | decimal | |
| L_EXTENDEDPRICE | decimal | |
| L_DISCOUNT | decimal | |
| L_TAX | decimal | |
| L_RETURNFLAG | fixed text, 1 | |
| L_LINESTATUS | fixed text, 1 | |
| L_SHIPDATE | date | |
| L_COMMITDATE | date | |
| L_RECEIPTDATE | date | |
| L_SHIPINSTRUCT | fixed text, 25 | |
| L_SHIPMODE | fixed text, 10 | |
| L_COMMENT | variable text, 44 | |

#### NATION — 25 rows

| Column | Datatype | Comment |
|---|---|---|
| N_NATIONKEY | identifier | **PK** |
| N_NAME | fixed text, 25 | |
| N_REGIONKEY | identifier | FK → R_REGIONKEY |
| N_COMMENT | variable text, 152 | |

#### REGION — 5 rows

| Column | Datatype | Comment |
|---|---|---|
| R_REGIONKEY | identifier | **PK** |
| R_NAME | fixed text, 25 | |
| R_COMMENT | variable text, 152 | |

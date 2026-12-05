# Iteració 5 — Resultats del benchmark

Generat per `src/benchmark.py`. Base de dades: 790,255 nodes, 2,047,258 relacions (600,411 LineItem). Paràmetres de validació TPC-H (`default_params()`). Temps: mediana de 5 execucions després de 2 d'escalfament (memòria cau calenta), inclou el viatge pel driver.

## Q1

| Variant | Files | Mediana (ms) | db hits | vs base (db hits) | Operadors inicials |
|---|---:|---:|---:|---:|---|
| base: label scan, no index on shipdate | 4 | 1,973.0 | 4,752,067 | 1.00× | `NodeByLabelScan l:LineItem` |
| forced RANGE index on shipdate | 4 | 2,072.9 | 4,143,119 | 0.87× | `NodeIndexSeekByRange RANGE INDEX l:LineItem(shipdate) WHERE shipdate <= $date` |
| ShipDaySummary pre-aggregation (D6) | 4 | 16.7 | 37,421 | 0.01× | `NodeByLabelScan d:ShipDaySummary` |

## Q2

| Variant | Files | Mediana (ms) | db hits | vs base (db hits) | Operadors inicials |
|---|---:|---:|---:|---:|---|
| base: RANGE index on size | 39 | 7.8 | 5,035 | 1.00× | `NodeByLabelScan anon_2:Region`<br>`NodeIndexSeek RANGE INDEX p:Part(size) WHERE size = $size` |
| no index | 39 | 19.9 | 40,509 | 8.05× | `NodeByLabelScan anon_2:Region` |
| size + TEXT index on type | 39 | 12.5 | 14,117 | 2.80× | `NodeIndexEndsWithScan TEXT INDEX p:Part(type) WHERE type ENDS WITH $type` |
| only TEXT index on type | 39 | 13.2 | 14,117 | 2.80× | `NodeIndexEndsWithScan TEXT INDEX p:Part(type) WHERE type ENDS WITH $type` |
| model B: PARTSUPP as node | 39 | 8.0 | 8,527 | 1.69× | `NodeByLabelScan anon_4:Region`<br>`NodeIndexSeek RANGE INDEX p:Part(size) WHERE size = $size` |

## Q3

| Variant | Files | Mediana (ms) | db hits | vs base (db hits) | Operadors inicials |
|---|---:|---:|---:|---:|---|
| base: mktsegment index | 1103 | 139.7 | 239,361 | 1.00× | `NodeIndexSeek RANGE INDEX c:Customer(mktsegment) WHERE mktsegment = $segment` |
| + orderdate index | 1103 | 279.1 | 752,997 | 3.15× | `NodeIndexSeekByRange RANGE INDEX o:Order(orderdate) WHERE orderdate < $date1, cache[o.orderdate]` |
| no index | 1103 | 144.8 | 266,348 | 1.11× | `NodeByLabelScan c:Customer` |
| only orderdate index | 1103 | 254.6 | 752,997 | 3.15× | `NodeIndexSeekByRange RANGE INDEX o:Order(orderdate) WHERE orderdate < $date1, cache[o.orderdate]` |

## Q4

| Variant | Files | Mediana (ms) | db hits | vs base (db hits) | Operadors inicials |
|---|---:|---:|---:|---:|---|
| base: no index (entry through Region) | 5 | 73.9 | 227,130 | 1.00× | `NodeByLabelScan anon_7:Supplier`<br>`NodeByLabelScan anon_0:Region` |
| + orderdate index | 5 | 70.0 | 325,993 | 1.44× | `NodeByLabelScan anon_0:Region`<br>`NodeIndexSeekByRange RANGE INDEX o:Order(orderdate) WHERE orderdate >= $date AND orderdate < $date + RuntimeConstant(duration($autostring_0))` |
| model B: PARTSUPP as node | 5 | 123.4 | 480,249 | 2.11× | `NodeByLabelScan anon_9:Supplier`<br>`NodeByLabelScan anon_0:Region` |

Construcció del model B (PARTSUPP com a node) sobre les dades carregades: 32.7 s.

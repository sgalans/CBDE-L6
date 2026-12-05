# Iteració 1 — Disseny del model de graf (TPC-H a Neo4j)

> Esborrany de treball: és la base de les seccions "estructura" i "justificació" del PDF.
> Totes les xifres són per a **SF = 1**. Les de cost són estimacions analítiques que s'han de
> confirmar amb `PROFILE` a la iteració 5.

## 1. Dades de partida

### 1.1 Cardinalitats (SF = 1)

| Taula | Files | Graus rellevants |
|---|---|---|
| REGION | 5 | 5 nacions per regió |
| NATION | 25 | ~400 proveïdors i ~6.000 clients per nació |
| SUPPLIER | 10.000 | ~80 parts i ~600 línies per proveïdor |
| PART | 200.000 | exactament 4 proveïdors per part |
| PARTSUPP | 800.000 | — |
| CUSTOMER | 150.000 | 2/3 tenen comandes, ~15 comandes cadascun |
| ORDERS | 1.500.000 | 1–7 línies per comanda (mitjana 4) |
| LINEITEM | ~6.000.000 | — |

### 1.2 Regles de generació TPC-H que determinen la selectivitat (§4.2.3)

- `o_orderdate` és uniforme a [1992-01-01, 1998-08-02], uns 2.405 dies (~6,6 anys).
- `l_shipdate = o_orderdate + U[1,121]` dies.
- `l_returnflag ∈ {R, A}` si `l_receiptdate ≤ 1995-06-17`, i `N` altrament. `l_linestatus = O` si `l_shipdate > 1995-06-17`, i `F` altrament. Q1 només troba 4 grups.
- `p_type` = 3 síl·labes (6×5×5 = 150 tipus). La 3a síl·laba ∈ {TIN, NICKEL, BRASS, STEEL, COPPER}.
- `p_size` és uniforme a [1,50]. `c_mktsegment` té 5 valors uniformes.

### 1.3 Paràmetres de les queries (§2.4) i selectivitat

| Query | Paràmetres | Predicat | Selectivitat |
|---|---|---|---|
| Q1 | `date = 1998-12-01 − U[60,120] dies` | `l_shipdate ≤ date` | **~97 %** de LineItem |
| Q2 | `SIZE ∈ [1,50]`, `TYPE` ∈ 5 metalls, `REGION` ∈ 5 | size ∧ type | 1/50 · 1/5 = **0,4 %** de Part (~800) |
| Q3 | `SEGMENT` ∈ 5, `DATE ∈ [1995-03-01, 1995-03-31]` | segment, `o_orderdate < D`, `l_shipdate > D` | 20 % clients, ~48 % comandes, el resultat són ~11.600 comandes |
| Q4 | `DATE` = 1 de gener de 1993..1997, `REGION` ∈ 5 | 1 any d'`o_orderdate`, regió | 15 % comandes · 20 % clients ≈ **3 %** de les comandes |

## 2. Model proposat

```mermaid
graph LR
  R[Region]
  N[Nation]
  S[Supplier]
  C[Customer]
  P[Part]
  O[Order]
  L[LineItem]
  N -- IN_REGION --> R
  S -- IN_NATION --> N
  C -- IN_NATION --> N
  C -- PLACED --> O
  O -- CONTAINS --> L
  L -- FROM_SUPPLIER --> S
  L -- OF_PART --> P
  P -- "SUPPLIED_BY {supplycost, availqty, comment}" --> S
```

| Element | Propietats |
|---|---|
| `(:Region)` | `regionkey`, `name`, `comment` |
| `(:Nation)` | `nationkey`, `name`, `comment` |
| `(:Supplier)` | `suppkey`, `name`, `address`, `phone`, `acctbal`, `comment` |
| `(:Customer)` | `custkey`, `name`, `address`, `phone`, `acctbal`, `mktsegment`, `comment` |
| `(:Part)` | `partkey`, `name`, `mfgr`, `brand`, `type`, `size`, `container`, `retailprice`, `comment` |
| `(:Order)` | `orderkey`, `orderstatus`, `totalprice`, `orderdate`, `orderpriority`, `clerk`, `shippriority`, `comment` |
| `(:LineItem)` | `linenumber`, `quantity`, `extendedprice`, `discount`, `tax`, `returnflag`, `linestatus`, `shipdate`, `commitdate`, `receiptdate`, `shipinstruct`, `shipmode`, `comment` |
| `[:SUPPLIED_BY]` (Part→Supplier) | `availqty`, `supplycost`, `comment` (és PARTSUPP) |
| `[:IN_REGION]`, `[:IN_NATION]`, `[:PLACED]`, `[:CONTAINS]`, `[:FROM_SUPPLIER]`, `[:OF_PART]` | cap |

Convencions:
- **Cap clau forana com a propietat.** Cada FK es converteix en una aresta. Les claus primàries simples es guarden perquè són l'identificador extern i serveixen per carregar i mantenir dades.
- LineItem no guarda `orderkey`: la seva identitat és (comanda pare, `linenumber`).
- Les dates es guarden amb el tipus `date` de Cypher, que es pot comparar i indexar per rang.
- Els decimals es guarden com a `float`, perquè Neo4j no té tipus decimal. Pot haver-hi errors d'arrodoniment de l'ordre de 10⁻⁹ en les sumes, cosa acceptable.

## 3. Decisions i justificació quantitativa

### D1. PARTSUPP com a **aresta** amb propietats (i no com a node)

PARTSUPP és una relació N:M entre Part i Supplier amb atributs propis: és exactament el cas que el *property graph* resol amb una aresta amb propietats.

| | A) Aresta (proposta) | B) Node `PartSupp` |
|---|---|---|
| Nodes | 7,86 M | 8,66 M (+0,8 M) |
| Relacions | 20,46 M | 15,26 M |
| Mida del magatzem de relacions (34 B/rel) | ~696 MB | ~519 MB (+12 MB de nodes) |
| Q2: salts part → proveïdor | 1 | 2 (part→ps→proveïdor) |
| Q4: salts línia → proveïdor | 1 (`FROM_SUPPLIER`) | 2 (línia→ps→proveïdor) |
| Inserció d'una línia | 3 relacions | 2 relacions |

- Amb B, la Q4 fa un salt extra per a cada línia candidata (~180.000 a SF=1, §3/D5). Amb A, la Q2 també s'estalvia ~3.200 salts.
- A costa ~+31 % de magatzem de relacions. Això ve sobretot de `OF_PART`, que cap query no fa servir però que cal per no perdre `l_partkey`.
- **Triem A** perquè l'enunciat prioritza el rendiment de les queries. A la iteració 5 mesurarem A contra B a la Q4 per posar la xifra real al PDF.
- Integritat: amb A no es pot garantir que la parella (part, proveïdor) d'una línia existeixi a PARTSUPP. Amb B tampoc es pot garantir de manera declarativa a Neo4j Community. Ho controla el carregador.

### D2. LineItem com a **node** (i no com a aresta)

Una línia referencia tres entitats: Order, Part i Supplier. Seria una **hiperaresta**, i el model de Neo4j no les admet (teoria, transparència 5). Per això es reïfica en un node.

L'alternativa `(Order)-[:LINE {…}]->(Supplier)` s'estalviaria 6 M nodes i la Q4 faria un salt menys. A canvi, hauria de guardar `l_partkey` com a propietat, és a dir, una FK sense aresta. Es descarta per coherència del model.

### D3. Region i Nation com a **nodes** (i no desnormalitzats)

- Són els **punts d'entrada naturals** de Q2 i Q4: 1 regió → 5 nacions → els seus clients i proveïdors. Amb el nom guardat a cada client i proveïdor caldria repetir-lo 160.000 vegades i filtrar-los tots.
- A la Q4, la condició `c_nationkey = s_nationkey` es converteix en el **mateix node `n`** al patró. És una comparació d'identitat, sense *join*.
- Nation és un node dens (~6.400 relacions). Neo4j agrupa les relacions dels nodes densos (>50) per tipus i direcció, de manera que expandir `IN_NATION` entrant no recorre les altres.

### D4. Índexs i *constraints*

| Índex / constraint | Ús | Justificació |
|---|---|---|
| UNIQUE `Region.regionkey`, `Nation.nationkey`, `Supplier.suppkey`, `Customer.custkey`, `Part.partkey`, `Order.orderkey` | Càrrega i manteniment (`MATCH` per clau) | Integritat de les PK. Sense ells, cada inserció d'una aresta faria un *label scan* (p. ex. 1,5 M comandes per cada línia inserida). |
| RANGE `Part.size` | Q2 | Selectivitat del 2 %: llegeix 4.000 de 200.000 parts (50× menys). Després el filtre `ENDS WITH` deixa ~800. |
| RANGE `Customer.mktsegment` | Q3 | Selectivitat del 20 %: 30.000 de 150.000 clients. |
| ~~RANGE `Order.orderdate`~~ | — | **Descartat després de mesurar (§4)**: el planificador hi entra per la Q3 (`< D`, ~48 %) i fa 3,15× db hits i 2× temps; a la Q4 fa 1,44× db hits sense guanyar temps. |
| `Region.name` | Q2/Q4 | **No cal**: un *label scan* de 5 nodes. |
| `LineItem.shipdate` | Q1 | **No**: la selectivitat del 97 % fa que un índex sigui pitjor que un recorregut seqüencial, perquè hi afegeix accessos aleatoris. A la Q3 el filtre es fa després d'arribar a la línia des de la comanda. |

Sobre el `p_type LIKE '%TYPE'` de la Q2:
- Un índex RANGE no serveix per a `ENDS WITH`.
- Opcions: (a) un índex TEXT sobre `type`, que sí admet `ENDS WITH`; (b) una propietat derivada `material` amb la 3a síl·laba, que és redundant.
- Com que `size` ja deixa només 4.000 parts, la millora màxima seria de 4.000 a 800 lectures. **No ho fem**: no val la redundància. L'índex TEXT també es descarta després de mesurar-lo (§4): quan existeix, el planificador el prefereix al de `size` i fa 2,8× db hits.

### D5. Estimació del treball de cada query (punt de partida → expansions)

- **Q1**: `MATCH (l:LineItem) WHERE l.shipdate <= $date` amb agregació per (`returnflag`, `linestatus`). Llegeix 6 M nodes i n'agrega ~5,8 M. És intrínsecament un recorregut complet (veure D6).
- **Q2**: índex `size` (4.000) → filtre de tipus (800) → 3.200 arestes `SUPPLIED_BY` → proveïdor → nació → regió (filtre de l'1/5, ~640 ofertes) → `min(supplycost)` per part. **Una sola passada**: agrupem per part i ens quedem amb les ofertes de cost mínim, en lloc de la subquery correlacionada de l'SQL.
- **Q3**: índex `mktsegment` (30.000 clients) → ~300.000 comandes → filtre `orderdate < D1` (~145.000) → ~580.000 línies → filtre `shipdate > D2` (~30.000) → agregació per comanda (~11.600 files).
- **Q4**: regió → 5 nacions → ~30.000 clients → ~300.000 comandes → filtre d'1 any (~45.000) → ~180.000 línies → proveïdor → `(:Nation)` igual a `n` (~7.000 línies, 1/25) → 5 files.

```cypher
// Esbós de la Q4 per validar el model (la versió definitiva es fa a la iteració 4)
MATCH (:Region {name: $region})<-[:IN_REGION]-(n:Nation)<-[:IN_NATION]-(c:Customer)-[:PLACED]->(o:Order)
WHERE o.orderdate >= $date AND o.orderdate < $date + duration('P1Y')
MATCH (o)-[:CONTAINS]->(l:LineItem)-[:FROM_SUPPLIER]->(:Supplier)-[:IN_NATION]->(n)
RETURN n.name AS n_name, sum(l.extendedprice * (1 - l.discount)) AS revenue
ORDER BY revenue DESC
```

### D6. (Oberta) Pre-agregació per a la Q1

Amb el model base, la Q1 sempre llegeix ~6 M línies. L'enunciat demana justificar els "nodes/arestes creats per accelerar les queries", i aquí és on hi ha més marge.

- **Proposta**: nodes `(:ShipDaySummary {shipdate, returnflag, linestatus, sumQty, sumBasePrice, sumDiscPrice, sumCharge, sumDisc, count})`, un per combinació (dia, grup).
  - Seria ≤ 4 grups × ~2.526 dies ≈ **10.000 nodes**.
  - La Q1 suma els resums amb `shipdate ≤ $date` i calcula les mitjanes com a suma/count. El resultat és exacte i fa **~600× menys lectures**.
- **Cost**: dades derivades (redundància controlada). Cada inserció, modificació o esborrat de línia actualitza un resum en O(1), però el resum del dia és un punt calent de concurrència.
- **Recomanació**: implementar-ho com a **estructura opcional** i comparar Q1 amb i sense a la iteració 5. Així al PDF hi ha un exemple concret i amb xifres del compromís entre rendiment i redundància.

## 4. Resultats mesurats (iteració 5, SF = 0,1)

Dades: 790.255 nodes i 2.047.258 relacions (600.411 LineItem). Paràmetres de validació TPC-H.
Temps = mediana de 5 execucions amb la memòria cau calenta. Taules completes i operadors del pla a `docs/benchmark.md`.

| Decisió | Comparació | db hits | Temps |
|---|---|---|---|
| D6 Pre-agregació Q1 | `ShipDaySummary` vs recorregut de LineItem | 37.421 vs 4.752.067 (**127× menys**) | 16,7 vs 1.973 ms (**118× més ràpid**) |
| D4 Sense índex a `shipdate` | índex forçat amb `USING INDEX` vs recorregut | 0,87× | 2.073 vs 1.973 ms (+5 %; +11 % en una altra execució) |
| D4 Índex `Part.size` | amb vs sense (Q2) | 5.035 vs 40.509 (**8× menys**) | 7,8 vs 19,9 ms (2,5×) |
| D4 Índex TEXT `Part.type` | afegit al de `size` (Q2) | **2,8× més**: el planificador el tria | 12,5 vs 7,8 ms |
| D4 Índex `Customer.mktsegment` | amb vs sense (Q3) | 239.361 vs 266.348 (−10 %) | 139,7 vs 144,8 ms (−4 %) |
| D4 Índex `Order.orderdate` | afegit (Q3) | **3,15× més** | 279 vs 140 ms (**2×**) |
| D4 Índex `Order.orderdate` | afegit (Q4) | 1,44× més | 70,0 vs 73,9 ms (soroll: ±3 % en 8 jocs de paràmetres) |
| D1 PARTSUPP aresta vs node | model B / model A (Q4) | 480.249 vs 227.130 (**2,1×**) | 123,4 vs 73,9 ms (**1,67×**) |
| D1 PARTSUPP aresta vs node | model B / model A (Q2) | 8.527 vs 5.035 (1,7×) | 8,0 vs 7,8 ms |

Conclusions:
- **D1 es confirma**: amb el salt extra línia → PartSupp → proveïdor, la Q4 fa el doble de db hits i triga un 67 % més.
  Pel que fa a l'espai, un model B pur tindria ~25 % menys relacions (−520.000 a SF 0,1, perquè 2 arestes per línia passen a ser 1) i 80.000 nodes més.
  Transformar el model A en el B costa ~30 s a SF 0,1.
- **D6 és la millora més gran del treball**: dos ordres de magnitud a la Q1, a canvi de 3.814 nodes derivats (0,6 % del nombre de LineItem).
- **El planificador s'equivoca** amb índexs poc selectius o de selectivitat difícil d'estimar (rang `< D` sobre el 48 %, `ENDS WITH`). Crear un índex té un cost de manteniment, però també pot fer **empitjorar** les queries. Per això l'esquema final només té `Part.size` i `Customer.mktsegment`, a més de les PK.
- **`mktsegment` aporta poc** (−10 %): la feina de la Q3 està en les ~150.000 comandes i ~600.000 línies que es recorren, no en trobar els clients. Es manté perquè és barat (una taula que gairebé no canvia).
- **Q4**: el planificador fa un *hash join* entre el costat de la regió (clients → comandes → línies) i el costat del proveïdor (1.000 proveïdors → nació). El patró amb `n` compartit permet tots dos plans.

## 5. Alternatives descartades (per citar al PDF)

- **Nodes de temps (`Day`/`Year`)**: no redueixen el treball de la Q1 (que segueix tocant el 97 %), i a la Q3/Q4 un índex de rang fa el mateix sense 1,5 M arestes extra.
- **Segment de mercat com a node** (5 nodes, ~30.000 arestes cadascun): equival a l'índex `mktsegment`, però amb 150.000 arestes més.
- **Region desnormalitzada a Supplier/Customer**: estalvia 2 salts a ~640 ofertes de la Q2, que és negligible, i repeteix el nom 160.000 vegades.
- **Propietat `material` derivada de `p_type`**: veure D4.

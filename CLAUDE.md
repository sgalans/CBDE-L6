# CLAUDE.md — CBDE Lab 6: Graph Databases (Neo4j + TPC-H)

## Context
Pràctica de l'assignatura CBDE (UPC). Cal modelar l'esquema **TPC-H** com a graf a **Neo4j** perquè 4 queries
(TPC-H Q1, Q2, Q3, Q5 adaptades) siguin òptimes, i justificar-ho quantitativament.

- Enunciat: `CBDE lab 6.md` (original: `CBDE lab 6.pdf`)
- Teoria: `11-GraphDatabases.md` (original: `11-GraphDatabases.pdf`)
- La carpeta es diu `CBDE-L5` però el remot és `sgalans/CBDE-L6`: és el Lab 6.
- Idioma de treball amb l'usuari: **català**. El codi i els identificadors, en anglès. El PDF, en català.
- Equip (ha de sortir al PDF): **Anna Campderrós Gallardo** i **Sergi Galán Soler**.

## Lliurables (zip a Moodle)
1. **PDF de ~3 pàgines** amb noms de l'equip: estructura del graf (nodes, arestes, propietats), justificació
   **quantitativa** de cada decisió (rendiment, mantenibilitat, no-redundància), índexs, i les 4 queries en Cypher.
2. **Programa** (Python) que: crea esquema (constraints/índexs), insereix dades de mostra coherents amb el
   disseny, i executa les 4 queries amb paràmetres.

## Stack i entorn (iteració 0 feta)
- Python 3.12 en venv `.venv/` (`requirements.txt`: `neo4j` 6.x, `python-dotenv`).
- Neo4j **5.26 Community** amb Docker: `docker compose up -d` (contenidor `cbde-neo4j`, volum `neo4j-data`).
  Bolt `bolt://localhost:7687`, Browser `http://localhost:7474`.
- Credencials a `.env` (no versionat; plantilla a `.env.example`), llegides per `src/config.py` (`get_driver()`).
- Executar scripts des de `src/` amb `../.venv/Scripts/python <script>.py`. Smoke test: `check_connection.py`.
- Community edition: no hi ha índexs/constraints d'existència ni `NODE KEY` (Enterprise); sí `UNIQUE`, RANGE, TEXT.
- Sintaxi Cypher de Neo4j 5 (`CREATE CONSTRAINT ... FOR ... REQUIRE`, `CREATE INDEX ... FOR ... ON`).
  No usar la sintaxi antiga `ON ... ASSERT` de les transparències.

## Estructura prevista
```
src/
  config.py        # connexió (env vars)
  schema.py        # constraints + índexs (fet: --reset, --show, --text-index)
  generate.py      # fet: generador TPC-H determinista (regles §4.2.3), forma relacional amb FKs
  load.py          # fet: --sf, --seed, --reset, --summaries; UNWIND per lots, Order+LineItem junts
  queries.py       # fet: Q1, Q1_SUMMARY, Q2, Q3, Q4 + default_params() / random_params() (rangs TPC-H §2.4)
  main.py          # fet: lliurable; reset -> schema -> load -> queries (--skip-load, --qN-* per paràmetres)
  validate.py      # fet: mateixes dades a SQLite, SQL original de l'enunciat, compara fila a fila
  benchmark.py     # fet: experiments D1/D4/D6 → benchmark.md + .json (PROFILE db hits, mediana de temps)
docs/              # disseny.md, benchmark.md/.json, report/build_report.py → CBDE-Entrega-Lab6.pdf
```

## Model de graf (iteració 1 feta — detall i justificació a `docs/disseny.md`)
- Nodes: `Region`, `Nation`, `Supplier`, `Customer`, `Part`, `Order`, `LineItem`.
- Arestes: `(Nation)-[:IN_REGION]->(Region)`, `(Supplier|Customer)-[:IN_NATION]->(Nation)`,
  `(Customer)-[:PLACED]->(Order)`, `(Order)-[:CONTAINS]->(LineItem)`, `(LineItem)-[:FROM_SUPPLIER]->(Supplier)`,
  `(LineItem)-[:OF_PART]->(Part)`, `(Part)-[:SUPPLIED_BY {supplycost, availqty, comment}]->(Supplier)` (= PARTSUPP).
- Propietats en minúscula sense prefix (`shipdate`, `mktsegment`...). Cap FK com a propietat (són arestes);
  LineItem no té `orderkey` (identitat = comanda pare + `linenumber`). Dates com a `date`, decimals com a `float`.
- Índexs finals: UNIQUE a les PK simples; RANGE a `Part.size` i `Customer.mktsegment`. Res més.
  Descartats després de mesurar: `Order.orderdate` (Q3 3,15× db hits), TEXT `Part.type` (el planificador el
  prefereix i fa 2,8× db hits), `LineItem.shipdate` (Q1 ~97 %). `Region.name` no cal (5 nodes).
- Composite UNIQUE sí funciona a Community (usat per `ShipDaySummary(shipdate, returnflag, linestatus)`).
- Mesurat (iteració 5, SF 0,1, `docs/disseny.md` §4): model B (PARTSUPP com a node) fa la Q4 2,1× db hits i 1,67× temps;
  `ShipDaySummary` fa la Q1 127× menys db hits i 118× més ràpida.

## Selectivitats TPC-H a tenir presents (SF=1)
- Q1: `l_shipdate <= '1998-12-01' - 60..120 dies` → ~95–98% de LineItem; un índex sobre `shipdate` gairebé no ajuda.
- Q2: `p_size` 50 valors (~2%), `p_type` sufix 5 valors; 5 regions → 1/5 dels suppliers.
- Q3: `c_mktsegment` 5 valors (~20%); dates al voltant de 1995-03-15.
- Q4: 1 any d'`o_orderdate` sobre ~7 anys (~15%); condició `c_nationkey = s_nationkey` = mateix node `Nation`.
- Cardinalitats: LineItem 6M, Order 1.5M, PartSupp 800K, Part 200K, Customer 150K, Supplier 10K, Nation 25, Region 5.

## Dades (iteració 3 feta)
- `python load.py --sf 0.01 --reset --summaries` → 60.271 LineItem, 15.000 Order, 3.779 ShipDaySummary (~15 s).
- Velocitat de càrrega ~5.000 LineItem/s → SF 0.1 ≈ 2 min, SF 1 ≈ 20 min (pensar-hi per a la iteració 5).
- Integritat comprovada: cap PARTSUPP duplicat, tota línia té la seva parella (part, proveïdor) a `SUPPLIED_BY`,
  1/3 dels clients sense comandes, 4 grups a la Q1.
- `generate.py` retorna files relacionals (amb FKs) perquè la iteració 4 pugui carregar el mateix a SQLite.

## Queries (iteració 4 feta)
- `python validate.py --sf 0.01 --runs 10`: totes 5 coincideixen amb l'SQL (11 jocs de paràmetres cadascuna);
  comprovat que el validador detecta queries trencades. Cal haver carregat abans la mateixa SF/seed amb --summaries.
- Q2: subquery correlacionada → una passada (`min` + `collect` per part, `UNWIND`, filtre al mínim).
- Q3: s'agrupa pel node `o` (orderkey, orderdate, shippriority en depenen funcionalment).
- Q4: `c_nationkey = s_nationkey` = mateixa variable `n` als dos extrems del patró.
- Els temps de `main.py` inclouen planificació en fred: no són vàlids per al PDF (iteració 5 amb warm-up).

## Benchmark (iteració 5 feta)
- Les dades del contenidor les sobreescriu `main.py` (SF 0,01). Per tornar a mesurar: `load.py --sf 0.1 --reset --summaries`.
- `python benchmark.py` (~3 min) regenera `benchmark.md`/`.json`; construeix i esborra el model B temporalment.
- La mida dels fitxers del store no és fiable (preassignació per blocs, registres esborrats): calcular l'espai per recompte.

## Manteniment i PDF (iteració 6 feta)
- `src/maintenance.py`: `add_lineitem` / `remove_lineitem` actualitzen el `ShipDaySummary` (MERGE, ±delta) en la mateixa
  transacció; un resum buit s'esborra; rebutja parelles (part, proveïdor) que no són PARTSUPP. Demo: `python maintenance.py`.
- PDF: `.venv/Scripts/python docs/report/build_report.py` (Chrome headless). Agafa el Cypher de `queries.py` i les xifres de
  `docs/benchmark.json`: si canvia una query o es repeteix el benchmark, regenerar el PDF. Ha de quedar en ≤ 3 pàgines.
- Les queries de `queries.py` tenen línies ≤ 62 caràcters perquè hi càpiguen a 2 columnes del PDF.

## Lliurament (iteració 7 feta)
- Moodle demana un sol zip (el puja un sol membre) amb només: el PDF de 3 pàgines i el codi de la solució.
- Zip mínim (el fa l'usuari): `CBDE-Entrega-Lab6.pdf` + `src/` main, config, schema, generate, load, queries,
  maintenance (.py). Es crea des de l'arrel amb PowerShell (no Git Bash: el seu `tar` és GNU i falla amb `-a`):
  `tar -a -cf CBDE-Entrega-Lab6.zip CBDE-Entrega-Lab6.pdf src/main.py src/config.py src/schema.py src/generate.py src/load.py src/queries.py src/maintenance.py`
- La secció 5 del PDF només esmenta els fitxers del zip: si s'hi afegeix o es treu un fitxer, actualitzar-la i regenerar.
- README en català per al corrector (no va al zip mínim; esmenta `CBDE-Entrega-Lab6.pdf` i `benchmark.md` a l'arrel).
- L'usuari ha decidit **versionar el zip** (ha tret `*.zip` del `.gitignore`). Tenir-ho en compte:
  - És una còpia del que ja hi ha: només conté fitxers del repo i es pot regenerar sempre amb la mateixa ordre.
  - Es pot quedar desfasat: si canvia el PDF o el codi i no es regenera el zip, el repo té dues versions diferents
    i no queda clar quina és la bona. **Després de tocar el PDF o qualsevol fitxer del zip, regenerar-lo.**
  - Git no veu què hi ha dins: és binari, no en mostra les diferències i cada versió ocupa tot el seu espai a l'historial.
- Provat des d'una còpia neta (venv nou, sense .env): main.py, validate.py, maintenance.py, check_connection.py OK.
- `reset_database` esborra primer relacions i després nodes per lots: el DETACH DELETE per lots exhauria la memòria
  de transacció a SF 0,1 (els 1.000 Supplier cauen en un lot amb ~680.000 relacions).

## Convencions
- Queries sempre parametritzades (`$date`, `$region`...), mai concatenant strings.
- Inserció per lots amb `UNWIND $rows AS r` i `MERGE`/`CREATE` sobre claus amb constraint d'unicitat.
- Generador determinista (seed fix) amb distribucions semblants a TPC-H perquè les queries retornin files.
- Validar resultats: es poden carregar les mateixes dades a SQLite i comparar amb les queries SQL originals.
- Per a la justificació, usar `PROFILE` (db hits, files) i temps mesurats; posar xifres reals al PDF.
- Commits només quan l'usuari ho demani.

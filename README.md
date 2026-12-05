# CBDE Lab 6 — TPC-H as a graph in Neo4j

## Setup
```bash
cp .env.example .env                 # credentials (Docker uses the same values)
docker compose up -d                 # Neo4j 5 at bolt://localhost:7687, browser at http://localhost:7474
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # Windows (Linux/macOS: .venv/bin/python)
cd src && ../.venv/Scripts/python check_connection.py     # smoke test
```

Stop with `docker compose down` (data persists in the `neo4j-data` volume; add `-v` to wipe it).

## Load sample data
```bash
cd src
../.venv/Scripts/python schema.py --show                        # constraints and indexes
../.venv/Scripts/python load.py --sf 0.01 --reset --summaries   # TPC-H SF=0.01 (~60K lineitems, ~15 s)
```

## Run the queries
```bash
cd src
../.venv/Scripts/python main.py                     # reset + load SF=0.01 + run Q1-Q4 (the deliverable)
../.venv/Scripts/python main.py --skip-load --q2-region ASIA --q4-date 1995-01-01   # custom parameters
../.venv/Scripts/python validate.py --sf 0.01       # compare every query with the original SQL on SQLite
```

## Measurements and report
```bash
cd src
../.venv/Scripts/python load.py --sf 0.1 --reset --summaries   # ~2 min
../.venv/Scripts/python benchmark.py                           # docs/benchmark.md + .json
../.venv/Scripts/python maintenance.py                         # summary maintenance demo
cd .. && .venv/Scripts/python docs/report/build_report.py      # docs/CBDE-Lab6-Campderros-Galan.pdf
```

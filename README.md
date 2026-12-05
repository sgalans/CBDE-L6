# CBDE — Pràctica 6: TPC-H com a graf a Neo4j

Anna Campderrós Gallardo · Sergi Galán Soler

El disseny, la justificació i les consultes en Cypher són a `CBDE-Lab6-Campderros-Galan.pdf`.
Aquest codi crea l'esquema del graf, hi insereix dades de mostra i executa les 4 consultes.

## Requisits
- Docker (per a Neo4j 5) i Python 3.10 o superior.

## Posada en marxa
```bash
docker compose up -d                  # Neo4j 5 a bolt://localhost:7687 (navegador: http://localhost:7474)
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt     # Windows; a Linux/macOS: .venv/bin/python
```
Usuari `neo4j`, contrasenya `cbde-lab6`. Per a un altre servidor, copieu `.env.example` a `.env` i editeu-lo.
Neo4j triga uns segons a arrencar: `python check_connection.py` (des de `src/`) comprova la connexió.

## Execució (des de `src/`)
```bash
python main.py                                    # esborra la BD, crea l'esquema, carrega SF=0.01 i executa Q1-Q4
python main.py --skip-load                        # només les consultes, sobre les dades actuals
python main.py --skip-load --q2-region ASIA --q2-size 20 --q4-date 1995-01-01    # altres paràmetres
python main.py --help                             # tots els paràmetres (per defecte, els de validació de TPC-H)
```
(Amb el venv: `../.venv/Scripts/python main.py`.)

## Fitxers
| Fitxer | Contingut |
|---|---|
| `src/main.py` | Programa principal: esquema → dades de mostra → consultes |
| `src/schema.py` | Constraints `UNIQUE` i índexs (justificació a la secció D4 del PDF) |
| `src/generate.py` | Generador determinista de dades amb les distribucions de TPC-H |
| `src/load.py` | Inserció per lots (`UNWIND`); les claus foranes es converteixen en arestes |
| `src/queries.py` | Les consultes en Cypher (Q1, Q1 sobre resums, Q2, Q3, Q4) |
| `src/maintenance.py` | Manteniment incremental dels resums `ShipDaySummary` (D5) |
| `src/validate.py` | Compara cada consulta amb l'SQL original executat a SQLite sobre les mateixes dades |
| `src/benchmark.py` | Reprodueix les mesures del PDF (`python load.py --sf 0.1 --reset --summaries` abans) |
| `src/config.py`, `src/check_connection.py` | Connexió i prova de connexió |
| `benchmark.md` | Resultats complets del benchmark, amb els operadors inicials de cada pla |

## Altres ordres (des de `src/`)
```bash
python validate.py --sf 0.01          # totes les consultes == SQL original (cal haver carregat la mateixa SF)
python maintenance.py                 # inserir/esborrar una línia i comprovar que els resums segueixen exactes
python load.py --sf 0.1 --reset --summaries && python benchmark.py   # mesures del PDF (~5 min en total)
```

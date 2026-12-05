"""Builds the lab report (HTML -> PDF with headless Chrome/Edge).

The Cypher queries are read from src/queries.py and the measurements from docs/benchmark.json, so the
report always matches the delivered code and the last benchmark run.

Usage (from the repo root):  .venv/Scripts/python docs/report/build_report.py
"""
import html
import json
import math
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from queries import QUERIES  # noqa: E402

OUT_HTML = ROOT / "docs" / "report" / "informe.html"
OUT_PDF = ROOT / "CBDE-Entrega-Lab6.pdf"
BROWSERS = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]

bench = json.loads((ROOT / "docs" / "benchmark.json").read_text(encoding="utf-8"))
R = {(r["query"], r["variant"]): r for r in bench["results"]}
STATS = bench["stats"]


def r(query: str, prefix: str) -> dict:
    return next(v for (q, name), v in R.items() if q == query and name.startswith(prefix))


def n(x: float, dec: int = 0) -> str:
    """Catalan number format: 1.234.567,8"""
    s = f"{x:,.{dec}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def ratio(a: float, b: float, dec: int = 1) -> str:
    return n(a / b, dec) + "×"


# ------------------------------------------------------------------ diagram (inline SVG)
NODES = {
    "Region": (70, 40), "Nation": (215, 40), "Supplier": (365, 40), "Part": (660, 40),
    "Customer": (215, 150), "Order": (440, 150), "LineItem": (660, 150),
}
RX, RY = 54, 19
EDGES = [  # (from, to, label, label dx, label dy)
    ("Nation", "Region", "IN_REGION", 0, -9),
    ("Supplier", "Nation", "IN_NATION", 0, -9),
    ("Customer", "Nation", "IN_NATION", 36, 0),
    ("Part", "Supplier", "SUPPLIED_BY", 0, -6),
    ("Customer", "Order", "PLACED", 0, -6),
    ("Order", "LineItem", "CONTAINS", 0, -6),
    ("LineItem", "Supplier", "FROM_SUPPLIER", 30, 14),
    ("LineItem", "Part", "OF_PART", 30, 0),
]


def _border(cx: float, cy: float, dx: float, dy: float) -> tuple[float, float]:
    t = 1 / math.sqrt((dx / RX) ** 2 + (dy / RY) ** 2)
    return cx + dx * t, cy + dy * t


def diagram() -> str:
    parts = ['<svg viewBox="0 0 730 200" xmlns="http://www.w3.org/2000/svg" class="diagram">',
             '<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
             'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="#333"/></marker></defs>']
    for a, b, label, ldx, ldy in EDGES:
        (x1, y1), (x2, y2) = NODES[a], NODES[b]
        sx, sy = _border(x1, y1, x2 - x1, y2 - y1)
        ex, ey = _border(x2, y2, x1 - x2, y1 - y2)
        parts.append(f'<line x1="{sx:.1f}" y1="{sy:.1f}" x2="{ex:.1f}" y2="{ey:.1f}" stroke="#333" '
                     f'stroke-width="1.2" marker-end="url(#a)"/>')
        parts.append(f'<text x="{(sx + ex) / 2 + ldx:.1f}" y="{(sy + ey) / 2 + ldy:.1f}" '
                     f'class="el">{html.escape(label)}</text>')
    for name, (x, y) in NODES.items():
        parts.append(f'<ellipse cx="{x}" cy="{y}" rx="{RX}" ry="{RY}" class="node"/>'
                     f'<text x="{x}" y="{y + 4}" class="nl">{name}</text>')
    # Properties of the PARTSUPP edge, under its line.
    parts.append('<text x="512" y="54" class="el">{supplycost, availqty, comment}</text>')
    # Derived pre-aggregation (D5), not connected: identified by its composite key.
    parts.append('<ellipse cx="70" cy="150" rx="54" ry="19" class="node derived"/>'
                 '<text x="70" y="147" class="nl small">ShipDay</text>'
                 '<text x="70" y="158" class="nl small">Summary</text>'
                 '<text x="70" y="184" class="el">derivat (Q1),</text>'
                 '<text x="70" y="196" class="el">sense arestes</text>')
    parts.append("</svg>")
    return "".join(parts)


def cypher(title: str, name: str) -> str:
    """A query with its heading, kept together in the same column."""
    return f'<div class="q"><h3>{title}</h3><pre>{html.escape(QUERIES[name].strip())}</pre></div>'



# ------------------------------------------------------------------ measurements used in the text
q1, q1i, q1s = r("Q1", "base"), r("Q1", "forced"), r("Q1", "ShipDay")
q2, q2n, q2t, q2b = r("Q2", "base"), r("Q2", "no index"), r("Q2", "size + TEXT"), r("Q2", "model B")
q3, q3o, q3n = r("Q3", "base"), r("Q3", "+ orderdate"), r("Q3", "no index")
q4, q4o, q4b = r("Q4", "base"), r("Q4", "+ orderdate"), r("Q4", "model B")


def row(desc: str, a: dict, b: dict, verdict: str) -> str:
    return (f"<tr><td>{desc}</td><td>{n(a['db_hits'])} / {n(b['db_hits'])}</td>"
            f"<td>{ratio(b['db_hits'], a['db_hits'], 2)}</td>"
            f"<td>{n(a['median_ms'], 1)} / {n(b['median_ms'], 1)}</td>"
            f"<td>{ratio(b['median_ms'], a['median_ms'], 2)}</td><td>{verdict}</td></tr>")


BENCH_TABLE = "".join([
    row("Q1: resums <i>vs</i> recorregut de LineItem", q1s, q1, "Resums (D5)"),
    row("Q1: recorregut <i>vs</i> índex <code>shipdate</code> forçat", q1, q1i, "Sense índex"),
    row("Q2: índex <code>size</code> <i>vs</i> cap índex", q2, q2n, "Índex"),
    row("Q2: <code>size</code> <i>vs</i> + TEXT <code>type</code>", q2, q2t, "Sense TEXT"),
    row("Q2: PARTSUPP aresta <i>vs</i> node", q2, q2b, "Aresta (D1)"),
    row("Q3: <code>mktsegment</code> <i>vs</i> cap índex", q3, q3n, "Índex"),
    row("Q3: base <i>vs</i> + índex <code>orderdate</code>", q3, q3o, "Sense índex"),
    row("Q4: base <i>vs</i> + índex <code>orderdate</code>", q4, q4o, "Sense índex"),
    row("Q4: PARTSUPP aresta <i>vs</i> node", q4, q4b, "Aresta (D1)"),
])

CSS = """
@page { size: A4; margin: 13mm 14mm 13mm 14mm; }
body { text-rendering: geometricPrecision; font-family: "Segoe UI", Calibri, Arial, sans-serif; font-size: 8.7pt; line-height: 1.32; color: #111; }
h1 { font-size: 14pt; margin: 0; }
.sub { margin: 1px 0 0; font-size: 9.5pt; }
.authors { margin: 2px 0 6px; font-weight: 600; }
h2 { break-after: avoid; font-size: 10.5pt; margin: 8px 0 3px; border-bottom: 1px solid #999; padding-bottom: 1px; }
h3 { break-after: avoid; font-size: 9pt; margin: 6px 0 2px; }
p { margin: 2px 0 4px; text-align: justify; }
ul { margin: 2px 0 4px; padding-left: 16px; } li { margin: 1px 0; text-align: justify; }
code { font-family: Consolas, "Courier New", monospace; font-size: 8pt; }
pre { font-family: Consolas, "Courier New", monospace; font-size: 7.4pt; line-height: 1.22; margin: 2px 0 5px;
      background: #f5f5f5; border-left: 3px solid #999; padding: 3px 5px; white-space: pre; }
table { border-collapse: collapse; width: 100%; margin: 3px 0 5px; font-size: 8pt; }
th, td { border: 1px solid #bbb; padding: 1.5px 4px; vertical-align: top; text-align: left; }
th { background: #eee; } td:nth-child(n+2):not(:last-child) { white-space: nowrap; }
.diagram { width: 100%; height: auto; margin: 2px 0; }
.node { fill: #e8f0fb; stroke: #1f4e8c; stroke-width: 1.3; } .derived { fill: #fff6e0; stroke: #b07800; stroke-dasharray: 4 3; }
.nl { font: 600 11.5px "Segoe UI", Arial, sans-serif; text-anchor: middle; } .small { font-size: 10px; }
.el { font: 9.5px Consolas, monospace; text-anchor: middle; fill: #333; }
.cols { column-count: 2; column-gap: 14px; } .q { break-inside: avoid; } .q h3 { margin-top: 3px; }
.note { font-size: 7.8pt; color: #333; }
"""

BODY = f"""
<h1>CBDE — Pràctica 6: bases de dades en graf (Neo4j)</h1>
<div class="sub">Disseny del benchmark TPC-H com a graf, justificació quantitativa i consultes en Cypher</div>
<div class="authors">Anna Campderrós Gallardo · Sergi Galán Soler</div>

<h2>1. Estructura de la base de dades</h2>
{diagram()}
<table>
<tr><th>Element</th><th>Propietats</th></tr>
<tr><td><code>Region</code> · <code>Nation</code></td><td><code>regionkey, name, comment</code> · <code>nationkey, name, comment</code></td></tr>
<tr><td><code>Supplier</code></td><td><code>suppkey, name, address, phone, acctbal, comment</code></td></tr>
<tr><td><code>Customer</code></td><td><code>custkey, name, address, phone, acctbal, mktsegment, comment</code></td></tr>
<tr><td><code>Part</code></td><td><code>partkey, name, mfgr, brand, type, size, container, retailprice, comment</code></td></tr>
<tr><td><code>Order</code></td><td><code>orderkey, orderstatus, totalprice, orderdate, orderpriority, clerk, shippriority, comment</code></td></tr>
<tr><td><code>LineItem</code></td><td><code>linenumber, quantity, extendedprice, discount, tax, returnflag, linestatus, shipdate, commitdate, receiptdate, shipinstruct, shipmode, comment</code></td></tr>
<tr><td><code>[:SUPPLIED_BY]</code> (Part→Supplier)</td><td><code>supplycost, availqty, comment</code> (és la taula PARTSUPP)</td></tr>
<tr><td><code>ShipDaySummary</code> (derivat)</td><td><code>shipdate, returnflag, linestatus, sumQty, sumBasePrice, sumDiscPrice, sumCharge, sumDisc, count</code></td></tr>
</table>
<p>Cada clau forana de l'esquema relacional és una aresta i <b>no es guarda com a propietat</b>. Les claus primàries sí que es guarden:
són l'identificador extern i, amb una <i>constraint</i> <code>UNIQUE</code>, permeten carregar i mantenir les dades per cerca indexada.
<code>LineItem</code> no té clau pròpia: la seva identitat és (comanda pare, <code>linenumber</code>). Les dates són del tipus <code>date</code>
de Cypher i els decimals, <code>float</code>. L'única dada redundant és <code>ShipDaySummary</code>, una pre-agregació controlada (D5).</p>

<h2>2. Justificació del disseny</h2>
<p>Les decisions es van prendre amb les cardinalitats de TPC-H a SF&nbsp;1 (6&nbsp;M línies, 1,5&nbsp;M comandes, 800.000 PARTSUPP) i la
selectivitat dels paràmetres de l'especificació (§2.4). Després es van <b>mesurar</b> a Neo4j 5.26 Community amb dades generades
seguint les regles de TPC-H a SF&nbsp;0,1 ({n(STATS['nodes'])} nodes, {n(STATS['relationships'])} relacions,
{n(STATS['lineitems'])} línies): <i>db hits</i> de <code>PROFILE</code> i mediana de 5 execucions amb la memòria cau calenta.
Les 4 consultes s'han validat fila a fila contra l'SQL original executat a SQLite sobre les mateixes dades.</p>

<h3>D1. PARTSUPP com a aresta amb propietats, no com a node</h3>
<p>És una relació N:M amb atributs propis: el cas exacte que el <i>property graph</i> resol amb una aresta. La línia de comanda
s'enllaça directament amb el proveïdor (<code>FROM_SUPPLIER</code>) i amb la peça (<code>OF_PART</code>, perquè no es perdi
<code>l_partkey</code>). Amb PARTSUPP com a node, la Q4 hauria de fer un salt extra (línia → PartSupp → proveïdor) per a cada línia
candidata: mesurat, <b>{ratio(q4b['db_hits'], q4['db_hits'])} db hits i {ratio(q4b['median_ms'], q4['median_ms'], 2)} de temps</b>
(Q2: {ratio(q2b['db_hits'], q2['db_hits'])} db hits). El cost és d'espai: a SF&nbsp;1, 20,5&nbsp;M relacions en lloc de 15,3&nbsp;M
(~+170&nbsp;MB a 34&nbsp;B per registre) i una relació més per cada línia inserida. Prioritzem el rendiment de les consultes.</p>

<h3>D2. LineItem com a node · D3. Region i Nation com a nodes</h3>
<p>Una línia referencia tres entitats (comanda, peça, proveïdor): seria una <b>hiperaresta</b>, que el model de Neo4j no admet, i per
això es reïfica en un node. Region i Nation són petites (5 i 25), però són el <b>punt d'entrada</b> de la Q2 i la Q4:
1 regió → 5 nacions → els seus clients i proveïdors. Si es desnormalitzessin, el nom es repetiria a 160.000 nodes que caldria filtrar.
A la Q4, la condició <code>c_nationkey = s_nationkey</code> es converteix en la <b>mateixa variable <code>n</code></b> als dos extrems
del patró: una comparació d'identitat, sense <i>join</i>. Nation és un node dens (~6.400 relacions a SF&nbsp;1), però Neo4j agrupa
per tipus i direcció les relacions dels nodes densos, i per això expandir <code>IN_NATION</code> no recorre les altres.</p>

<h3>D4. Índexs: només els que es paguen</h3>
<ul>
<li><b>UNIQUE a les claus primàries</b> (6): necessaris per carregar i mantenir les dades. Sense ells, cada aresta creada faria un
<i>label scan</i>; a més, garanteixen la integritat de les claus.</li>
<li><b><code>Part.size</code></b> (Q2, selectivitat del 2&nbsp;%): {ratio(q2n['db_hits'], q2['db_hits'])} menys db hits i
{ratio(q2n['median_ms'], q2['median_ms'])} més ràpida. <b><code>Customer.mktsegment</code></b> (Q3, 20&nbsp;%): només
−{n(100 * (1 - q3['db_hits'] / q3n['db_hits']))}&nbsp;% db hits, perquè la feina està a recórrer comandes i línies; es manté perquè
Customer gairebé no canvia.</li>
<li><b>Descartats després de mesurar.</b> <code>Order.orderdate</code>: el planificador comença la Q3 per <code>orderdate &lt; D</code>,
que deixa passar el ~48&nbsp;% de les comandes, i fa {ratio(q3o['db_hits'], q3['db_hits'], 2)} db hits i
{ratio(q3o['median_ms'], q3['median_ms'])} de temps; a la Q4 fa {ratio(q4o['db_hits'], q4['db_hits'], 2)} db hits sense
guanyar temps (±3&nbsp;% amb 8 jocs de paràmetres). Índex TEXT a <code>Part.type</code> (admet el <code>ENDS WITH</code> del
<code>LIKE '%TYPE'</code>): el planificador el prefereix al de <code>size</code> i fa {ratio(q2t['db_hits'], q2['db_hits'])} db hits.
<code>LineItem.shipdate</code>: la Q1 n'agafa el ~97&nbsp;%, i amb l'índex forçat és un
{n(100 * (q1i['median_ms'] / q1['median_ms'] - 1))}&nbsp;% més lenta que el recorregut seqüencial.
<code>Region.name</code>: 5 nodes, no cal. Un índex té cost de manteniment i, si filtra poc, pot fer <b>empitjorar</b> les consultes.</li>
</ul>

<h3>D5. Pre-agregació per a la Q1 (<code>ShipDaySummary</code>)</h3>
<p>La Q1 llegeix el ~97&nbsp;% de les línies: cap índex ni cap camí del graf la pot accelerar. Hi afegim un node derivat per cada
(<code>shipdate</code>, <code>returnflag</code>, <code>linestatus</code>) amb les sumes i el recompte, i les mitjanes es calculen
exactament com a suma/recompte. Hi ha 3.814 nodes (0,6&nbsp;% de les línies a SF&nbsp;0,1) i
<b>la seva mida no depèn de l'escala</b> (≤ 4 grups × ~2.500 dies), de manera que el guany creix amb SF. Mesurat:
<b>{ratio(q1['db_hits'], q1s['db_hits'], 0)} menys db hits i {ratio(q1['median_ms'], q1s['median_ms'], 0)} més ràpida</b>
({n(q1['median_ms'])} → {n(q1s['median_ms'], 1)}&nbsp;ms). El preu és redundància controlada: inserir o esborrar una línia actualitza
<b>un sol</b> resum en O(1), dins la mateixa transacció (<code>MERGE</code> per la clau composta <code>UNIQUE</code>; implementat a
<code>maintenance.py</code>). Les escriptures concurrents del mateix dia competeixen pel mateix node.</p>

<table>
<tr><th>Experiment (SF 0,1): triat <i>vs</i> alternativa</th><th>db hits</th><th>Ràtio</th><th>Temps (ms)</th><th>Ràtio</th><th>Decisió</th></tr>
{BENCH_TABLE}
</table>
<p class="note"><b>Alternatives descartades:</b> nodes de temps (<code>Day</code>/<code>Year</code>), que no redueixen la Q1 i a la Q3
equivalen a un índex amb 1,5&nbsp;M arestes més; el segment de mercat com a node (5 nodes densos, 150.000 arestes, equivalent a l'índex);
una propietat <code>material</code> derivada de <code>p_type</code> (redundant, i com a molt passaria de 4.000 a 800 lectures).</p>

<h2>3. Consultes en Cypher</h2>
<p>Totes tenen paràmetres (<code>$date</code>, <code>$region</code>…) i les columnes retornades tenen els mateixos noms que a l'SQL.
La subconsulta correlacionada de la Q2 es resol en <b>una sola passada</b>: per cada peça s'agrupen les ofertes de la regió, es calcula
el mínim i es filtren les ofertes amb aquest cost. A la Q3 s'agrupa pel node comanda, perquè <code>orderdate</code> i
<code>shippriority</code> en depenen funcionalment.</p>
<div class="cols">
{cypher("Q1", "Q1")}
{cypher("Q1 sobre els resums (D5)", "Q1_SUMMARY")}
{cypher("Q2", "Q2")}
{cypher("Q3", "Q3")}
{cypher("Q4", "Q4")}
</div>

<h2>4. Conclusions: punts forts i febles del model en graf</h2>
<ul>
<li><b>On el graf brilla:</b> les consultes que segueixen relacions des d'un punt d'entrada petit. A la Q2 i la Q4 els <i>joins</i>
de l'SQL es converteixen en recorreguts d'arestes amb cost proporcional a les arestes tocades (<i>index-free adjacency</i>), i la
condició de mateixa nació de la Q4 és simplement compartir un node. La Q2 s'escriu sense subconsulta.</li>
<li><b>On no aporta res:</b> la Q1 és una agregació sobre gairebé tota una taula, sense cap relació. En un graf, recórrer
6&nbsp;M nodes i llegir-ne les propietats és més car que en un magatzem per columnes. L'única manera d'accelerar-la ha estat
desnormalitzar (D5), que és una tècnica del món relacional (vistes materialitzades), no del graf.</li>
<li><b>El disseny depèn de la càrrega de consultes:</b> PARTSUPP com a aresta i les arestes directes línia → proveïdor estan pensades
per a aquestes 4 consultes. Una altra càrrega (p. ex. consultes sobre PARTSUPP com a entitat) faria preferible el node.
Neo4j Community tampoc no garanteix la integritat referencial de les arestes ni l'existència de propietats: aquesta feina recau
en l'aplicació (el carregador i <code>maintenance.py</code>).</li>
<li><b>L'optimitzador no sempre encerta:</b> amb índexs poc selectius tria plans pitjors (D4). Cal mesurar amb <code>PROFILE</code>
i no crear índexs "per si de cas".</li>
</ul>

<h2>5. Programa</h2>
<p class="note">Python 3.12 i el driver oficial <code>neo4j</code> (amb <code>python-dotenv</code>), sobre Neo4j 5. Des de <code>src/</code>,
<code>python main.py</code> crea l'esquema (<code>schema.py</code>), genera i insereix dades de mostra amb distribucions de TPC-H
(<code>generate.py</code>, <code>load.py</code>, per lots amb <code>UNWIND</code>) i executa les consultes de <code>queries.py</code>
amb paràmetres que es poden canviar per línia d'ordres (<code>python main.py --help</code>). La connexió es configura a
<code>config.py</code> o amb les variables <code>NEO4J_URI</code>, <code>NEO4J_USER</code> i <code>NEO4J_PASSWORD</code>.
<code>python maintenance.py</code> mostra el manteniment dels resums (D5).</p>
"""


def main() -> None:
    OUT_HTML.write_text(
        f'<!DOCTYPE html><html lang="ca"><head><meta charset="utf-8"><title>CBDE Lab 6</title>'
        f"<style>{CSS}</style></head><body>{BODY}</body></html>", encoding="utf-8")
    browser = next((b for b in BROWSERS if Path(b).exists()), None) or shutil.which("chrome")
    if not browser:
        raise SystemExit(f"No Chrome/Edge found; open {OUT_HTML} and print it to PDF.")
    subprocess.run([browser, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={OUT_PDF}", OUT_HTML.as_uri()], check=True, capture_output=True)
    pages = OUT_PDF.read_bytes().count(b"/Type /Page") - OUT_PDF.read_bytes().count(b"/Type /Pages")
    print(f"{OUT_PDF.relative_to(ROOT)}: {pages} pages")


if __name__ == "__main__":
    main()

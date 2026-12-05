"""Deterministic TPC-H-like data generator (relational form, with foreign keys).

Follows the value distributions of the TPC-H specification (section 4.2.3) closely enough for the
selectivities of Q1-Q4 to be realistic, but is NOT dbgen: text fields are simplified.
The output is relational (rows with FK columns) so that the same data can be loaded into Neo4j
(load.py) and into SQLite to validate query results.

Small tables are returned as lists. ORDERS + LINEITEM (the large ones) are streamed in batches,
so the scale factor is limited by Neo4j, not by Python memory.
"""
import random
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterator

START_DATE = date(1992, 1, 1)
END_DATE = date(1998, 12, 31)
CURRENT_DATE = date(1995, 6, 17)  # decides returnflag / linestatus
ORDER_DATE_MAX = END_DATE - timedelta(days=151)

# Fixed TPC-H data: regions and nations (key, name, regionkey).
REGIONS = ["AFRICA", "AMERICA", "ASIA", "EUROPE", "MIDDLE EAST"]
NATIONS = [
    ("ALGERIA", 0), ("ARGENTINA", 1), ("BRAZIL", 1), ("CANADA", 1), ("EGYPT", 4),
    ("ETHIOPIA", 0), ("FRANCE", 3), ("GERMANY", 3), ("INDIA", 2), ("INDONESIA", 2),
    ("IRAN", 4), ("IRAQ", 4), ("JAPAN", 2), ("JORDAN", 4), ("KENYA", 0),
    ("MOROCCO", 0), ("MOZAMBIQUE", 0), ("PERU", 1), ("CHINA", 2), ("ROMANIA", 3),
    ("SAUDI ARABIA", 4), ("VIETNAM", 2), ("RUSSIA", 3), ("UNITED KINGDOM", 3), ("UNITED STATES", 1),
]

TYPE_S1 = ["STANDARD", "SMALL", "MEDIUM", "LARGE", "ECONOMY", "PROMO"]
TYPE_S2 = ["ANODIZED", "BURNISHED", "PLATED", "POLISHED", "BRUSHED"]
TYPE_S3 = ["TIN", "NICKEL", "BRASS", "STEEL", "COPPER"]
CONTAINER_S1 = ["SM", "LG", "MED", "JUMBO", "WRAP"]
CONTAINER_S2 = ["CASE", "BOX", "BAG", "JAR", "PKG", "PACK", "CAN", "DRUM"]
SEGMENTS = ["AUTOMOBILE", "BUILDING", "FURNITURE", "MACHINERY", "HOUSEHOLD"]
PRIORITIES = ["1-URGENT", "2-HIGH", "3-MEDIUM", "4-NOT SPECIFIED", "5-LOW"]
SHIP_INSTRUCT = ["DELIVER IN PERSON", "COLLECT COD", "NONE", "TAKE BACK RETURN"]
SHIP_MODES = ["REG AIR", "AIR", "RAIL", "SHIP", "TRUCK", "MAIL", "FOB"]
COLORS = [
    "almond", "antique", "aquamarine", "azure", "beige", "bisque", "black", "blanched", "blue",
    "blush", "brown", "burlywood", "burnished", "chartreuse", "chiffon", "chocolate", "coral",
    "cornflower", "cream", "cyan", "dark", "deep", "dim", "dodger", "drab", "firebrick", "floral",
    "forest", "frosted", "gainsboro", "ghost", "goldenrod", "green", "grey", "honeydew", "hot",
    "indian", "ivory", "khaki", "lace", "lavender", "lawn", "lemon", "light", "lime", "linen",
    "magenta", "maroon", "medium", "metallic", "midnight", "mint", "misty", "moccasin", "navajo",
    "navy", "olive", "orange", "orchid", "pale", "papaya", "peach", "peru", "pink", "plum",
    "powder", "puff", "purple", "red", "rose", "rosy", "royal", "saddle", "salmon", "sandy",
    "seashell", "sienna", "sky", "slate", "smoke", "snow", "spring", "steel", "tan", "thistle",
    "tomato", "turquoise", "violet", "wheat", "white", "yellow",
]
WORDS = [
    "furiously", "quickly", "carefully", "blithely", "slyly", "final", "pending", "regular",
    "express", "ironic", "special", "bold", "even", "silent", "unusual", "deposits", "requests",
    "accounts", "packages", "theodolites", "instructions", "pinto", "beans", "foxes", "ideas",
    "dependencies", "asymptotes", "sleep", "wake", "haggle", "nag", "use", "boost", "affix",
]


@dataclass
class Sizes:
    suppliers: int
    parts: int
    customers: int
    orders: int

    @classmethod
    def from_sf(cls, sf: float) -> "Sizes":
        return cls(
            suppliers=max(4, round(10_000 * sf)),
            parts=max(1, round(200_000 * sf)),
            customers=max(3, round(150_000 * sf)),
            orders=max(1, round(1_500_000 * sf)),
        )


def _text(rng: random.Random, max_len: int) -> str:
    words, length = [], 0
    target = rng.randint(max_len // 3, max_len)
    while True:
        w = rng.choice(WORDS)
        if length + len(w) + 1 > target:
            break
        words.append(w)
        length += len(w) + 1
    return " ".join(words) or rng.choice(WORDS)[:max_len]


def _address(rng: random.Random) -> str:
    chars = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 ,"
    return "".join(rng.choice(chars) for _ in range(rng.randint(10, 40))).strip() or "x"


def _phone(rng: random.Random, nationkey: int) -> str:
    return f"{nationkey + 10}-{rng.randint(100, 999)}-{rng.randint(100, 999)}-{rng.randint(1000, 9999)}"


def _money(rng: random.Random, lo: float, hi: float) -> float:
    return rng.randint(round(lo * 100), round(hi * 100)) / 100


def retail_price(partkey: int) -> float:
    return (90_000 + ((partkey // 10) % 20_001) + 100 * (partkey % 1000)) / 100


def part_suppliers(partkey: int, n_suppliers: int) -> list[int]:
    """The 4 suppliers of a part (TPC-H formula): deterministic, spread over all suppliers."""
    s = n_suppliers
    return [(partkey + i * (s // 4 + (partkey - 1) // s)) % s + 1 for i in range(4)]


def order_key(i: int) -> int:
    """TPC-H orderkeys are sparse: only the first 8 of every 32 keys are used."""
    return ((i - 1) // 8) * 32 + (i - 1) % 8 + 1


class TpchGenerator:
    def __init__(self, sf: float = 0.01, seed: int = 42):
        self.sf = sf
        self.seed = seed
        self.sizes = Sizes.from_sf(sf)

    def _rng(self, table: str) -> random.Random:
        # One independent stream per table: each table is reproducible on its own.
        return random.Random(f"{self.seed}:{table}")

    def regions(self) -> list[dict]:
        rng = self._rng("region")
        return [{"regionkey": k, "name": n, "comment": _text(rng, 152)} for k, n in enumerate(REGIONS)]

    def nations(self) -> list[dict]:
        rng = self._rng("nation")
        return [
            {"nationkey": k, "name": n, "regionkey": r, "comment": _text(rng, 152)}
            for k, (n, r) in enumerate(NATIONS)
        ]

    def suppliers(self) -> list[dict]:
        rng = self._rng("supplier")
        rows = []
        for k in range(1, self.sizes.suppliers + 1):
            nk = rng.randint(0, 24)
            rows.append({
                "suppkey": k, "name": f"Supplier#{k:09d}", "address": _address(rng),
                "nationkey": nk, "phone": _phone(rng, nk), "acctbal": _money(rng, -999.99, 9999.99),
                "comment": _text(rng, 101),
            })
        return rows

    def customers(self) -> list[dict]:
        rng = self._rng("customer")
        rows = []
        for k in range(1, self.sizes.customers + 1):
            nk = rng.randint(0, 24)
            rows.append({
                "custkey": k, "name": f"Customer#{k:09d}", "address": _address(rng),
                "nationkey": nk, "phone": _phone(rng, nk), "acctbal": _money(rng, -999.99, 9999.99),
                "mktsegment": rng.choice(SEGMENTS), "comment": _text(rng, 117),
            })
        return rows

    def parts(self) -> list[dict]:
        rng = self._rng("part")
        rows = []
        for k in range(1, self.sizes.parts + 1):
            m = rng.randint(1, 5)
            rows.append({
                "partkey": k, "name": " ".join(rng.sample(COLORS, 5)), "mfgr": f"Manufacturer#{m}",
                "brand": f"Brand#{m}{rng.randint(1, 5)}",
                "type": f"{rng.choice(TYPE_S1)} {rng.choice(TYPE_S2)} {rng.choice(TYPE_S3)}",
                "size": rng.randint(1, 50),
                "container": f"{rng.choice(CONTAINER_S1)} {rng.choice(CONTAINER_S2)}",
                "retailprice": retail_price(k), "comment": _text(rng, 23),
            })
        return rows

    def partsupps(self) -> list[dict]:
        rng = self._rng("partsupp")
        return [
            {"partkey": p, "suppkey": s, "availqty": rng.randint(1, 9999),
             "supplycost": _money(rng, 1.00, 1000.00), "comment": _text(rng, 199)}
            for p in range(1, self.sizes.parts + 1)
            for s in part_suppliers(p, self.sizes.suppliers)
        ]

    def orders(self, batch_size: int = 2000) -> Iterator[list[dict]]:
        """Yields batches of orders; each order carries its lineitems under the key 'lines'."""
        rng = self._rng("orders")
        n_cust, n_parts, n_supp = self.sizes.customers, self.sizes.parts, self.sizes.suppliers
        n_clerks = max(1, round(1000 * self.sf))
        span = (ORDER_DATE_MAX - START_DATE).days
        batch = []
        for i in range(1, self.sizes.orders + 1):
            # One third of the customers (custkey multiple of 3) never place orders.
            custkey = rng.randint(1, n_cust)
            while custkey % 3 == 0:
                custkey = rng.randint(1, n_cust)
            orderdate = START_DATE + timedelta(days=rng.randint(0, span))
            okey = order_key(i)
            lines, total = [], 0.0
            for ln in range(1, rng.randint(1, 7) + 1):
                partkey = rng.randint(1, n_parts)
                suppkey = part_suppliers(partkey, n_supp)[rng.randint(0, 3)]
                qty = rng.randint(1, 50)
                price = round(qty * retail_price(partkey), 2)
                disc = rng.randint(0, 10) / 100
                tax = rng.randint(0, 8) / 100
                shipdate = orderdate + timedelta(days=rng.randint(1, 121))
                receiptdate = shipdate + timedelta(days=rng.randint(1, 30))
                lines.append({
                    "orderkey": okey, "partkey": partkey, "suppkey": suppkey, "linenumber": ln,
                    "quantity": float(qty), "extendedprice": price, "discount": disc, "tax": tax,
                    "returnflag": rng.choice("RA") if receiptdate <= CURRENT_DATE else "N",
                    "linestatus": "O" if shipdate > CURRENT_DATE else "F",
                    "shipdate": shipdate,
                    "commitdate": orderdate + timedelta(days=rng.randint(30, 90)),
                    "receiptdate": receiptdate,
                    "shipinstruct": rng.choice(SHIP_INSTRUCT), "shipmode": rng.choice(SHIP_MODES),
                    "comment": _text(rng, 44),
                })
                total += price * (1 + tax) * (1 - disc)
            statuses = {l["linestatus"] for l in lines}
            batch.append({
                "orderkey": okey, "custkey": custkey,
                "orderstatus": statuses.pop() if len(statuses) == 1 else "P",
                "totalprice": round(total, 2), "orderdate": orderdate,
                "orderpriority": rng.choice(PRIORITIES), "clerk": f"Clerk#{rng.randint(1, n_clerks):09d}",
                "shippriority": 0, "comment": _text(rng, 79), "lines": lines,
            })
            if len(batch) == batch_size:
                yield batch
                batch = []
        if batch:
            yield batch

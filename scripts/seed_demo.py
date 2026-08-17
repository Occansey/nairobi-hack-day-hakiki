"""Seed two real-shaped collection centres in the Nairobi milkshed and tea belt.

Not a toy fixture: 17 mornings of deliveries at volumes a Kiambu smallholder with
two or three cows actually produces, and a KTDA-style tea buying centre next to it,
because the same clerk's-book problem is the same in both.

    python3 scripts/seed_demo.py          # rebuilds app/risiti.db from scratch
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from risiti import ledger  # noqa: E402

DAYS = [f"2026-08-{d:02d}" for d in range(1, 18)]  # 1st to the 17th, month to date

COOPS = [
    # (id, name, commodity, unit, KES cents per unit)
    ("githunguri", "Kiambu Ridge Dairy", "milk", "L", 5000),
    ("kagwe", "Kagwe Tea Buying Centre", "green leaf", "kg", 2200),
]

CLERKS = [
    ("+254722100100", "githunguri", "Peter Kamau"),
    ("+254722100200", "kagwe", "Alice Njeri"),
]

# id, coop, name, phone, typical daily yield in tenths of a unit
FARMERS = [
    ("F-0142", "githunguri", "Jane Wanjiru",    "+254712000142", 125),
    ("F-0143", "githunguri", "Samuel Kariuki",  "+254712000143", 84),
    ("F-0144", "githunguri", "Grace Mumbi",     "+254712000144", 210),
    ("F-0145", "githunguri", "Joseph Ndung'u",  "+254712000145", 61),
    ("F-0146", "githunguri", "Esther Nyokabi",  "+254712000146", 158),
    ("F-0147", "githunguri", "Daniel Mwangi",   "+254712000147", 96),
    ("F-0148", "githunguri", "Lucy Wairimu",    "+254712000148", 143),
    ("F-0149", "githunguri", "Peter Gitau",     "+254712000149", 72),
    ("F-0301", "kagwe",      "Mary Wangari",    "+254713000301", 320),
    ("F-0302", "kagwe",      "Simon Kinyanjui", "+254713000302", 455),
    ("F-0303", "kagwe",      "Hannah Nduta",    "+254713000303", 180),
]


def main() -> None:
    db = ledger.DB_PATH
    if db.exists():
        db.unlink()
    con = ledger.connect()

    con.executemany("INSERT INTO coop VALUES (?,?,?,?,?)", COOPS)
    con.executemany("INSERT INTO clerk (phone, coop_id, name) VALUES (?,?,?)", CLERKS)
    con.executemany(
        "INSERT INTO farmer (id, coop_id, name, phone) VALUES (?,?,?,?)",
        [(f[0], f[1], f[2], f[3]) for f in FARMERS],
    )
    con.commit()

    clerk_of = {c[1]: c[0] for c in CLERKS}
    rng = random.Random(2026)
    n = 0
    for day in DAYS:
        for fid, coop_id, _name, _phone, base in FARMERS:
            # Yield wanders: feed, weather, a dry cow. Some mornings nobody delivers.
            if rng.random() < 0.06:
                continue
            qty = max(5, int(base * rng.uniform(0.78, 1.18)))
            hour = 6 + rng.randrange(0, 3)
            ledger.record_delivery(
                con,
                farmer_id=fid,
                qty_tenths=qty,
                clerk_phone=clerk_of[coop_id],
                day=day,
                at=f"{day}T{hour:02d}:{rng.randrange(0, 60):02d}:00",
            )
            n += 1

    report = ledger.audit(con)
    print(f"seeded {n} deliveries across {len(DAYS)} mornings and {len(COOPS)} centres")
    print(f"  farmers: {len(FARMERS)}   receipts minted: {report['receipts_checked']}")
    print(f"  chain head: {report['head'][:16]}...   clean: {report['clean']}")
    for cid, name, commodity, unit, price in COOPS:
        dl, cents = 0, 0
        for f in [f for f in FARMERS if f[1] == cid]:
            a, b = ledger.month_total(con, f[0], "2026-08")
            dl += a
            cents += b
        print(f"  {name}: {ledger.fmt_qty(dl)} {unit} of {commodity}"
              f" = KES {ledger.fmt_kes(cents)} owed to farmers")
    print(f"\ndb at {db}")


if __name__ == "__main__":
    main()

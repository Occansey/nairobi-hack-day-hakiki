"""The ledger: an append-only chain of delivery entries, plus the receipts minted from it.

Two stores, deliberately separate:

  entries   -- the co-op's book. Hash-chained, so an edit is detectable.
  receipts  -- what was actually delivered to a farmer's handset. Append-only.
               This table stands in for the SMS inbox on 900 phones. In production
               it is not the security boundary; the phones are. See README.

Amounts are integers throughout. Quantity is stored in tenths of a unit (0.1 L of
milk, 0.1 kg of green leaf -- the resolution a collection-centre scale is read to)
and money as cents of KES. Floats never enter a hash.
"""

from __future__ import annotations

import hashlib
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[2] / "app" / "risiti.db"
GENESIS = "0" * 64

SCHEMA = """
CREATE TABLE IF NOT EXISTS coop (
    id          TEXT PRIMARY KEY,
    name        TEXT NOT NULL,
    commodity   TEXT NOT NULL,        -- milk, green leaf, cherry
    unit        TEXT NOT NULL,        -- L, kg
    price_cents INTEGER NOT NULL      -- paid to farmer per unit, KES cents
);

CREATE TABLE IF NOT EXISTS farmer (
    id       TEXT PRIMARY KEY,        -- F-0142, the number called out at the scale
    coop_id  TEXT NOT NULL REFERENCES coop(id),
    name     TEXT NOT NULL,
    phone    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clerk (
    phone   TEXT PRIMARY KEY,
    coop_id TEXT NOT NULL REFERENCES coop(id),
    name    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS entries (
    seq         INTEGER PRIMARY KEY,  -- position in the chain, 1-based
    coop_id     TEXT NOT NULL,
    farmer_id   TEXT NOT NULL,
    qty_tenths  INTEGER NOT NULL,     -- tenths of a unit (litres, kg)
    price_cents INTEGER NOT NULL,     -- per unit, frozen at record time
    day         TEXT NOT NULL,        -- YYYY-MM-DD, the collection date
    recorded_by TEXT NOT NULL,        -- clerk phone
    recorded_at TEXT NOT NULL,        -- ISO 8601
    prev_hash   TEXT NOT NULL,
    hash        TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS receipts (
    code        TEXT PRIMARY KEY,     -- short code the farmer reads back over USSD
    seq         INTEGER NOT NULL,
    farmer_id   TEXT NOT NULL,
    phone       TEXT NOT NULL,
    entry_hash  TEXT NOT NULL,        -- full hash as it stood when sent
    body        TEXT NOT NULL,        -- the SMS text, verbatim
    sent_at     TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS outbox (
    id      INTEGER PRIMARY KEY AUTOINCREMENT,
    phone   TEXT NOT NULL,
    body    TEXT NOT NULL,
    queued_at TEXT NOT NULL,
    status  TEXT NOT NULL DEFAULT 'queued'
);

CREATE INDEX IF NOT EXISTS idx_entries_farmer ON entries(farmer_id, day);
CREATE INDEX IF NOT EXISTS idx_receipts_farmer ON receipts(farmer_id);
"""


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    p = Path(path) if path else DB_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


# ---------------------------------------------------------------- the chain


def entry_hash(
    seq: int,
    coop_id: str,
    farmer_id: str,
    qty_tenths: int,
    price_cents: int,
    day: str,
    recorded_by: str,
    recorded_at: str,
    prev_hash: str,
) -> str:
    """Canonical hash of one entry. Field order and separator are part of the contract."""
    payload = "|".join(
        [
            str(seq),
            coop_id,
            farmer_id,
            str(qty_tenths),
            str(price_cents),
            day,
            recorded_by,
            recorded_at,
            prev_hash,
        ]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def rehash(row: sqlite3.Row, prev_hash: str | None = None) -> str:
    return entry_hash(
        row["seq"],
        row["coop_id"],
        row["farmer_id"],
        row["qty_tenths"],
        row["price_cents"],
        row["day"],
        row["recorded_by"],
        row["recorded_at"],
        prev_hash if prev_hash is not None else row["prev_hash"],
    )


def head(con: sqlite3.Connection) -> tuple[int, str]:
    row = con.execute("SELECT seq, hash FROM entries ORDER BY seq DESC LIMIT 1").fetchone()
    return (row["seq"], row["hash"]) if row else (0, GENESIS)


def amount_cents(qty_tenths: int, price_cents: int) -> int:
    """Payable for a delivery. Integer, rounded half-up at the cent."""
    return (qty_tenths * price_cents + 5) // 10


def fmt_qty(qty_tenths: int) -> str:
    return f"{qty_tenths // 10}.{qty_tenths % 10}"


def fmt_kes(cents: int) -> str:
    return f"{cents // 100:,}.{cents % 100:02d}"


# ---------------------------------------------------------------- recording


@dataclass
class Recorded:
    seq: int
    code: str
    hash: str
    qty_tenths: int
    month_qty_tenths: int
    month_cents: int
    farmer: sqlite3.Row
    sms: str


def record_delivery(
    con: sqlite3.Connection,
    *,
    farmer_id: str,
    qty_tenths: int,
    clerk_phone: str,
    day: str | None = None,
    at: str | None = None,
) -> Recorded:
    """Append one delivery and mint its receipt. The two happen together or not at all."""
    if qty_tenths <= 0:
        raise ValueError("quantity must be positive")
    if qty_tenths > 2000:
        raise ValueError("200 from one smallholder in one morning is a typo, not a delivery")

    farmer = con.execute("SELECT * FROM farmer WHERE id = ?", (farmer_id,)).fetchone()
    if farmer is None:
        raise KeyError(f"no such farmer: {farmer_id}")
    clerk = con.execute("SELECT * FROM clerk WHERE phone = ?", (clerk_phone,)).fetchone()
    if clerk is None:
        raise PermissionError(f"{clerk_phone} is not a registered clerk")
    if clerk["coop_id"] != farmer["coop_id"]:
        raise PermissionError("clerk cannot record for another co-op's farmer")

    coop = con.execute("SELECT * FROM coop WHERE id = ?", (farmer["coop_id"],)).fetchone()
    recorded_at = at or time.strftime("%Y-%m-%dT%H:%M:%S")
    day = day or recorded_at[:10]

    prev_seq, prev_hash = head(con)
    seq = prev_seq + 1
    h = entry_hash(
        seq,
        coop["id"],
        farmer_id,
        qty_tenths,
        coop["price_cents"],
        day,
        clerk_phone,
        recorded_at,
        prev_hash,
    )
    con.execute(
        "INSERT INTO entries (seq, coop_id, farmer_id, qty_tenths, price_cents, day,"
        " recorded_by, recorded_at, prev_hash, hash) VALUES (?,?,?,?,?,?,?,?,?,?)",
        (seq, coop["id"], farmer_id, qty_tenths, coop["price_cents"], day, clerk_phone,
         recorded_at, prev_hash, h),
    )

    code = h[:6].upper()
    u = coop["unit"]
    m_dl, m_cents = month_total(con, farmer_id, day[:7])
    sms = (
        f"{coop['name']}\n"
        f"{day} {recorded_at[11:16]}\n"
        f"{farmer_id} {farmer['name']}\n"
        f"DELIVERED {fmt_qty(qty_tenths)} {u} @ KES {fmt_kes(coop['price_cents'])}/{u}\n"
        f"= KES {fmt_kes(amount_cents(qty_tenths, coop['price_cents']))}\n"
        f"Month to date: {fmt_qty(m_dl)} {u} = KES {fmt_kes(m_cents)}\n"
        f"Receipt {code}. Keep this SMS."
    )
    con.execute(
        "INSERT INTO receipts (code, seq, farmer_id, phone, entry_hash, body, sent_at)"
        " VALUES (?,?,?,?,?,?,?)",
        (code, seq, farmer_id, farmer["phone"], h, sms, recorded_at),
    )
    con.execute(
        "INSERT INTO outbox (phone, body, queued_at, status) VALUES (?,?,?,'queued')",
        (farmer["phone"], sms, recorded_at),
    )
    con.commit()

    return Recorded(seq, code, h, qty_tenths, m_dl, m_cents, farmer, sms)


# ---------------------------------------------------------------- reading


def month_total(con: sqlite3.Connection, farmer_id: str, month: str) -> tuple[int, int]:
    """(decilitres, cents) for a farmer in a YYYY-MM month, from the book as it stands."""
    rows = con.execute(
        "SELECT qty_tenths, price_cents FROM entries WHERE farmer_id = ? AND day LIKE ?",
        (farmer_id, f"{month}-%"),
    ).fetchall()
    dl = sum(r["qty_tenths"] for r in rows)
    cents = sum(amount_cents(r["qty_tenths"], r["price_cents"]) for r in rows)
    return dl, cents


def receipts_total(con: sqlite3.Connection, farmer_id: str, month: str) -> tuple[int, int]:
    """The same month, computed only from receipts the farmer holds.

    This is the number that matters. It is derived from the SMSes on the handset,
    not from the co-op's book, so it does not move when the book moves.
    """
    rows = con.execute(
        "SELECT r.code, e.qty_tenths, e.price_cents, e.day FROM receipts r"
        " JOIN entries e ON e.seq = r.seq WHERE r.farmer_id = ?",
        (farmer_id,),
    ).fetchall()
    # Parse litres back out of the receipt body so a rewritten entry cannot lie to us.
    held = con.execute(
        "SELECT body, sent_at FROM receipts WHERE farmer_id = ? AND sent_at LIKE ?",
        (farmer_id, f"{month}-%"),
    ).fetchall()
    dl = 0
    cents = 0
    for r in held:
        for line in r["body"].splitlines():
            if line.startswith("DELIVERED "):
                litres = line.split()[1]
                whole, _, frac = litres.partition(".")
                dl += int(whole) * 10 + int(frac or 0)
            elif line.startswith("= KES "):
                amt = line[6:].replace(",", "")
                shillings, _, c = amt.partition(".")
                cents += int(shillings) * 100 + int(c or 0)
    del rows
    return dl, cents


def statement(con: sqlite3.Connection, farmer_id: str, month: str) -> list[sqlite3.Row]:
    return con.execute(
        "SELECT e.*, r.code FROM entries e LEFT JOIN receipts r ON r.seq = e.seq"
        " WHERE e.farmer_id = ? AND e.day LIKE ? ORDER BY e.seq",
        (farmer_id, f"{month}-%"),
    ).fetchall()


def day_total(con: sqlite3.Connection, coop_id: str, day: str) -> tuple[int, int]:
    rows = con.execute(
        "SELECT qty_tenths FROM entries WHERE coop_id = ? AND day = ?", (coop_id, day)
    ).fetchall()
    return sum(r["qty_tenths"] for r in rows), len(rows)


# ---------------------------------------------------------------- the verifier


def verify_receipt(con: sqlite3.Connection, code: str) -> dict:
    """Check one receipt code — the thing a farmer can do from a feature phone.

    Three outcomes:
      ok        the book still says what the SMS says
      ALTERED   the entry exists but no longer hashes to this code
      MISSING   the code is not in the book at all
    """
    code = code.strip().upper()
    held = con.execute("SELECT * FROM receipts WHERE code = ?", (code,)).fetchone()
    entry = con.execute("SELECT * FROM entries WHERE hash LIKE ?", (code.lower() + "%",)).fetchone()

    if held is None and entry is None:
        return {"code": code, "status": "MISSING", "detail": "no such receipt"}
    if held is None:
        return {"code": code, "status": "ok", "detail": "entry present, no receipt on file"}

    by_seq = con.execute("SELECT * FROM entries WHERE seq = ?", (held["seq"],)).fetchone()
    if by_seq is None:
        return {
            "code": code,
            "status": "MISSING",
            "detail": f"entry #{held['seq']} was deleted from the book",
            "held": dict(held),
        }
    if by_seq["hash"] != held["entry_hash"]:
        return {
            "code": code,
            "status": "ALTERED",
            "detail": (
                f"entry #{held['seq']} now reads {fmt_qty(by_seq['qty_tenths'])}; "
                f"the receipt in hand says otherwise"
            ),
            "held": dict(held),
            "book": dict(by_seq),
        }
    return {"code": code, "status": "ok", "detail": "book matches receipt", "held": dict(held),
            "book": dict(by_seq)}


def audit(con: sqlite3.Connection) -> dict:
    """Re-derive the whole chain from the stored fields. Never trusts a stored hash.

    Reports every break, not just the first: a clerk who edits one row and a clerk
    who edits fifty are different problems.
    """
    rows = con.execute("SELECT * FROM entries ORDER BY seq").fetchall()
    breaks: list[dict] = []
    prev = GENESIS
    for i, row in enumerate(rows, start=1):
        if row["seq"] != i:
            breaks.append({"seq": row["seq"], "kind": "gap",
                           "detail": f"expected #{i} in sequence, found #{row['seq']}"})
        if row["prev_hash"] != prev:
            breaks.append({"seq": row["seq"], "kind": "unlinked",
                           "detail": "does not point at the previous entry"})
        recomputed = rehash(row)
        if recomputed != row["hash"]:
            breaks.append({
                "seq": row["seq"], "kind": "rewritten",
                "detail": (f"stored hash {row['hash'][:6].upper()} but the fields hash to "
                           f"{recomputed[:6].upper()}"),
                "farmer_id": row["farmer_id"], "qty_tenths": row["qty_tenths"], "day": row["day"],
            })
        prev = row["hash"]

    # Independent of the chain: does every receipt in a farmer's hand still verify?
    orphans = []
    for r in con.execute("SELECT * FROM receipts ORDER BY seq").fetchall():
        v = verify_receipt(con, r["code"])
        if v["status"] != "ok":
            orphans.append({"code": r["code"], "farmer_id": r["farmer_id"],
                            "status": v["status"], "detail": v["detail"]})

    return {
        "entries": len(rows),
        "head": head(con)[1],
        "chain_intact": not breaks,
        "breaks": breaks,
        "receipts_checked": con.execute("SELECT COUNT(*) c FROM receipts").fetchone()["c"],
        "receipts_failing": orphans,
        "clean": not breaks and not orphans,
    }

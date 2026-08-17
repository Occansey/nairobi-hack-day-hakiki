"""The USSD channel: the only interface that reaches the person holding the milk.

Implements the Africa's Talking USSD callback contract verbatim: the gateway POSTs
sessionId / phoneNumber / text, where `text` is every input this session joined by
`*`, and we reply with a body starting `CON ` (keep the session open) or `END `
(hang up). Pointing a real short code at /ussd is a URL change, not a rewrite.

One hard constraint shapes every string in this file: a USSD screen is 182
characters. Anything longer is truncated by the network, silently, on the
handset. `screen()` refuses to be the thing that gets truncated.
"""

from __future__ import annotations

import sqlite3

from . import ledger
from .ledger import fmt_kes, fmt_qty

LIMIT = 182


class TooLong(ValueError):
    pass


def screen(kind: str, body: str) -> str:
    out = f"{kind} {body}"
    if len(out) > LIMIT:
        raise TooLong(f"{len(out)} chars > {LIMIT}: {out!r}")
    return out


def CON(body: str) -> str:
    return screen("CON", body)


def END(body: str) -> str:
    return screen("END", body)


def normalise(phone: str) -> str:
    p = phone.strip().replace(" ", "")
    if p.startswith("0"):
        p = "+254" + p[1:]
    elif p.startswith("254"):
        p = "+" + p
    return p


def parse_qty(raw: str) -> int:
    """'12.5' or '12' -> tenths of a unit. Rejects anything a scale would not read."""
    raw = raw.strip()
    if not raw:
        raise ValueError("empty")
    whole, sep, frac = raw.partition(".")
    if not whole.isdigit() or (sep and not frac.isdigit()):
        raise ValueError("not a number")
    if len(frac) > 1:
        raise ValueError("scales read to one decimal place")
    return int(whole) * 10 + (int(frac) if frac else 0)


def farmer_number(raw: str) -> str:
    """Clerks key 142; the book says F-0142. Meet them where their fingers are."""
    raw = raw.strip().upper().removeprefix("F-").removeprefix("F")
    return f"F-{int(raw):04d}" if raw.isdigit() else raw


# ---------------------------------------------------------------- the router


def handle(con: sqlite3.Connection, phone: str, text: str, today: str | None = None) -> str:
    phone = normalise(phone)
    parts = [p for p in text.split("*")] if text else []
    if parts == [""]:
        parts = []

    clerk = con.execute("SELECT * FROM clerk WHERE phone = ?", (phone,)).fetchone()
    if clerk:
        return _clerk(con, clerk, parts, today)

    farmer = con.execute("SELECT * FROM farmer WHERE phone = ?", (phone,)).fetchone()
    if farmer:
        return _farmer(con, farmer, parts, today)

    return END("This number is not registered with any co-op. Ask your clerk to add you.")


def _today(con: sqlite3.Connection, today: str | None) -> str:
    if today:
        return today
    row = con.execute("SELECT MAX(day) d FROM entries").fetchone()
    return row["d"] or "1970-01-01"


# ------------------------------------------------------------------- clerk


def _clerk(con: sqlite3.Connection, clerk: sqlite3.Row, parts: list[str], today: str | None) -> str:
    coop = con.execute("SELECT * FROM coop WHERE id = ?", (clerk["coop_id"],)).fetchone()
    day = _today(con, today)

    if not parts:
        return CON(
            f"{coop['name']} - clerk\n"
            f"1. Record {coop['commodity']}\n"
            "2. Today's collection\n"
            "3. Farmer statement\n"
            "4. Check the book"
        )

    choice = parts[0]

    if choice == "1":
        if len(parts) == 1:
            return CON("Farmer number (e.g. 142):")
        fid = farmer_number(parts[1])
        farmer = con.execute("SELECT * FROM farmer WHERE id = ?", (fid,)).fetchone()
        if farmer is None:
            return END(f"No farmer {fid} at {coop['name']}. Check the number and dial again.")
        if len(parts) == 2:
            return CON(f"{fid} {farmer['name']}\n{coop['commodity'].title()} delivered"
                       f" in {coop['unit']}? (e.g. 12.5)")
        try:
            dl = parse_qty(parts[2])
            rec = ledger.record_delivery(
                con, farmer_id=fid, qty_tenths=dl, clerk_phone=clerk["phone"], day=day
            )
        except ValueError as e:
            return END(f"{parts[2]}: {e}. Nothing was recorded. Dial again.")
        except (KeyError, PermissionError) as e:
            return END(f"Refused: {e}")
        return END(
            f"Recorded {fmt_qty(rec.qty_tenths)} {coop['unit']} for {fid}.\n"
            f"Receipt {rec.code} sent to {rec.farmer['phone'][-9:]}.\n"
            f"Month: {fmt_qty(rec.month_qty_tenths)} {coop['unit']}"
            f" = KES {fmt_kes(rec.month_cents)}"
        )

    if choice == "2":
        dl, n = ledger.day_total(con, coop["id"], day)
        return END(
            f"{coop['name']} {day}\n"
            f"{fmt_qty(dl)} {coop['unit']} from {n} deliveries.\n"
            f"Payable: KES {fmt_kes(ledger.amount_cents(dl, coop['price_cents']))}"
        )

    if choice == "3":
        if len(parts) == 1:
            return CON("Farmer number (e.g. 142):")
        fid = farmer_number(parts[1])
        farmer = con.execute("SELECT * FROM farmer WHERE id = ?", (fid,)).fetchone()
        if farmer is None:
            return END(f"No farmer {fid}.")
        month = day[:7]
        dl, cents = ledger.month_total(con, fid, month)
        n = len(ledger.statement(con, fid, month))
        return END(
            f"{fid} {farmer['name']} {month}\n"
            f"{n} deliveries, {fmt_qty(dl)} {coop['unit']}\n"
            f"Due: KES {fmt_kes(cents)}"
        )

    if choice == "4":
        report = ledger.audit(con)
        if report["clean"]:
            return END(
                f"Book checked: {report['entries']} entries, all intact.\n"
                f"{report['receipts_checked']} farmer receipts all match."
            )
        return END(
            f"PROBLEM. {len(report['breaks'])} entries do not match their own record and "
            f"{len(report['receipts_failing'])} farmer receipts no longer verify. "
            "The co-op committee has been notified."
        )

    return END("Unknown option.")


# ------------------------------------------------------------------ farmer


def _farmer(con: sqlite3.Connection, farmer: sqlite3.Row, parts: list[str],
            today: str | None) -> str:
    coop = con.execute("SELECT * FROM coop WHERE id = ?", (farmer["coop_id"],)).fetchone()
    month = _today(con, today)[:7]

    if not parts:
        first = farmer["name"].split()[0]
        return CON(
            f"{coop['name']}\n{first} ({farmer['id']})\n"
            "1. My month so far\n"
            "2. Check a receipt\n"
            "3. What I am owed"
        )

    choice = parts[0]

    if choice == "1":
        dl, cents = ledger.month_total(con, farmer["id"], month)
        n = len(ledger.statement(con, farmer["id"], month))
        return END(
            f"{month}: {n} deliveries, {fmt_qty(dl)} {coop['unit']}.\n"
            f"KES {fmt_kes(cents)} at KES {fmt_kes(coop['price_cents'])}/{coop['unit']}.\n"
            "Option 3 checks this against your own receipts."
        )

    if choice == "2":
        if len(parts) == 1:
            return CON("Receipt code from your SMS (e.g. A3F91C):")
        v = ledger.verify_receipt(con, parts[1])
        if v["status"] == "ok":
            return END(f"Receipt {v['code']} is good. The co-op book agrees with your SMS.")
        if v["status"] == "ALTERED":
            return END(
                f"Receipt {v['code']}: THE BOOK HAS CHANGED since this SMS was sent. "
                "Keep the SMS. Take it to the committee. Your co-op has been notified."
            )
        return END(
            f"Receipt {v['code']} is not in the book. Keep the SMS and see the committee."
        )

    if choice == "3":
        book_dl, book_cents = ledger.month_total(con, farmer["id"], month)
        held_dl, held_cents = ledger.receipts_total(con, farmer["id"], month)
        if held_cents == book_cents:
            return END(
                f"{month}: KES {fmt_kes(book_cents)} for {fmt_qty(book_dl)} {coop['unit']}.\n"
                "This matches every receipt on your phone."
            )
        gap = held_cents - book_cents
        return END(
            f"MISMATCH. Your receipts: KES {fmt_kes(held_cents)}. "
            f"The co-op book: KES {fmt_kes(book_cents)}. "
            f"You are short KES {fmt_kes(abs(gap))}. Keep your SMSes."
        )

    return END("Unknown option.")

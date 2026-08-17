"""The argument, run end to end: why the receipt in the pocket is the audit.

Three acts.

  Act 1  A clerk skims 1.5 L a morning off one farmer, editing the book directly --
         not through the app. The hash chain catches it.

  Act 2  A clerk who understands hash chains does the same thing and then rebuilds
         every hash after it, so the chain is internally perfect again. The chain
         audit now says CLEAN. The cryptography has been defeated.

  Act 3  The farmer dials *384*7# on a feature phone. Her own SMSes disagree with
         the co-op's book, and no amount of rehashing can reach into her handset to
         change them. This is the property Risiti actually rests on.

    python3 scripts/demo_tamper.py
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from risiti import ledger, ussd  # noqa: E402

VICTIM = "F-0142"          # Jane Wanjiru
VICTIM_PHONE = "+254712000142"
SKIM_TENTHS = 15           # 1.5 L a morning: below anyone's notice, KES 75 a day
MONTH = "2026-08"


def rule(title: str) -> None:
    print(f"\n\033[1m{title}\033[0m\n" + "-" * len(title))


def dial(con, phone: str, text: str) -> str:
    out = ussd.handle(con, phone, text)
    shown = "\n     ".join(out.splitlines())
    print(f"  *384*7# [{text or 'dial'}]\n     {shown}")
    return out


def main() -> None:
    src = ledger.DB_PATH
    if not src.exists():
        sys.exit("run scripts/seed_demo.py first")
    work = src.with_name("risiti-tampered.db")
    shutil.copy(src, work)
    con = ledger.connect(work)

    honest_dl, honest_cents = ledger.month_total(con, VICTIM, MONTH)
    rows = ledger.statement(con, VICTIM, MONTH)
    print(f"Jane Wanjiru ({VICTIM}), Kiambu Ridge Dairy, {MONTH}")
    print(f"  {len(rows)} deliveries, {ledger.fmt_qty(honest_dl)} L,"
          f" KES {ledger.fmt_kes(honest_cents)} owed")
    print(f"  {len(rows)} receipts on her handset, one per morning")

    # ---------------------------------------------------------------- Act 1
    rule("ACT 1 - the clerk edits the book")
    targets = [r["seq"] for r in rows][-10:]
    for seq in targets:
        con.execute(
            "UPDATE entries SET qty_tenths = qty_tenths - ? WHERE seq = ?", (SKIM_TENTHS, seq)
        )
    con.commit()
    skimmed_dl, skimmed_cents = ledger.month_total(con, VICTIM, MONTH)
    print(f"  10 mornings quietly reduced by {ledger.fmt_qty(SKIM_TENTHS)} L each.")
    print(f"  Book now says KES {ledger.fmt_kes(skimmed_cents)}"
          f" - Jane is short KES {ledger.fmt_kes(honest_cents - skimmed_cents)}.")
    print("  Across 30 farmers for a year that is roughly KES 270,000 that nobody notices.")

    report = ledger.audit(con)
    print(f"\n  audit(): chain_intact={report['chain_intact']}"
          f"  breaks={len(report['breaks'])}  receipts_failing={len(report['receipts_failing'])}")
    for b in report["breaks"][:2]:
        print(f"    #{b['seq']} {b['kind']}: {b['detail']}")
    assert not report["chain_intact"], "the chain should have caught a raw edit"
    print("  -> caught by the hash chain.")

    # ---------------------------------------------------------------- Act 2
    rule("ACT 2 - the clerk rebuilds the chain (cryptography defeated)")
    prev = ledger.GENESIS
    for row in con.execute("SELECT * FROM entries ORDER BY seq").fetchall():
        h = ledger.rehash(row, prev)
        con.execute("UPDATE entries SET prev_hash = ?, hash = ? WHERE seq = ?",
                    (prev, h, row["seq"]))
        prev = h
    con.commit()

    report = ledger.audit(con)
    print(f"  Every hash recomputed. audit(): chain_intact={report['chain_intact']}"
          f"  breaks={len(report['breaks'])}")
    assert report["chain_intact"], "a rehashed chain is internally consistent -- that is the point"
    print("  The book is now internally flawless. A hash chain held by the accused")
    print("  proves nothing: whoever can edit a row can re-link every row after it.")
    print(f"\n  But: receipts_failing={len(report['receipts_failing'])}")
    for o in report["receipts_failing"][:3]:
        print(f"    {o['code']} ({o['farmer_id']}) {o['status']}: {o['detail']}")
    assert report["receipts_failing"], "the receipts must still disagree"
    assert not report["clean"]

    # ---------------------------------------------------------------- Act 3
    rule("ACT 3 - Jane's feature phone, +254712000142")
    dial(con, VICTIM_PHONE, "")
    dial(con, VICTIM_PHONE, "3")
    stolen_code = report["receipts_failing"][0]["code"]
    dial(con, VICTIM_PHONE, "2")
    dial(con, VICTIM_PHONE, f"2*{stolen_code}")

    rule("AND THE CLERK'S OWN HANDSET")
    dial(con, "+254722100100", "4")

    held_dl, held_cents = ledger.receipts_total(con, VICTIM, MONTH)
    book_dl, book_cents = ledger.month_total(con, VICTIM, MONTH)
    rule("THE POINT")
    print(f"  co-op book:      {ledger.fmt_qty(book_dl):>8} L   KES {ledger.fmt_kes(book_cents)}")
    print(f"  Jane's receipts: {ledger.fmt_qty(held_dl):>8} L   KES {ledger.fmt_kes(held_cents)}")
    print(f"  difference:      {ledger.fmt_qty(held_dl - book_dl):>8} L   "
          f"KES {ledger.fmt_kes(held_cents - book_cents)}")
    assert held_cents == honest_cents, "receipts must still hold the honest figure"
    print("\n  The hash chain is a smoke alarm; it can be unplugged by the person in the room.")
    print("  The 173 SMSes already delivered cannot be. Risiti's guarantee is not")
    print("  cryptographic, it is distributional: the book is spread across the")
    print("  handsets of the people it is about.")
    print(f"\n  (tampered copy left at {work.name}; app/risiti.db untouched)")


if __name__ == "__main__":
    main()

"""Tests for the properties the pitch actually claims.

    python3 -m unittest discover tests -v
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from risiti import ledger, ussd  # noqa: E402

CLERK = "+254722100100"
FARMER = "+254712000142"


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.con = ledger.connect(Path(self.tmp.name) / "t.db")
        self.con.execute("INSERT INTO coop VALUES ('c','Kiambu Ridge Dairy','milk','L',5000)")
        self.con.execute("INSERT INTO clerk VALUES (?, 'c', 'Peter Kamau')", (CLERK,))
        self.con.execute("INSERT INTO farmer VALUES ('F-0142','c','Jane Wanjiru',?)", (FARMER,))
        self.con.execute("INSERT INTO farmer VALUES"
                         " ('F-0143','c','Samuel Kariuki','+254712000143')")
        self.con.commit()

    def tearDown(self) -> None:
        self.con.close()
        self.tmp.cleanup()

    def deliver(self, qty: int, day: str = "2026-08-01", fid: str = "F-0142"):
        return ledger.record_delivery(
            self.con, farmer_id=fid, qty_tenths=qty, clerk_phone=CLERK, day=day,
            at=f"{day}T06:30:00",
        )


class TestMoney(Base):
    def test_amount_is_exact_integer_arithmetic(self):
        # 12.5 L at KES 50.00/L is KES 625.00, to the cent, with no float anywhere.
        self.assertEqual(ledger.amount_cents(125, 5000), 62500)
        self.assertEqual(ledger.fmt_kes(ledger.amount_cents(125, 5000)), "625.00")

    def test_price_is_frozen_at_record_time(self):
        r = self.deliver(100)
        self.con.execute("UPDATE coop SET price_cents = 1 WHERE id = 'c'")
        self.con.commit()
        row = self.con.execute("SELECT price_cents FROM entries WHERE seq = ?", (r.seq,)).fetchone()
        self.assertEqual(row["price_cents"], 5000, "a price cut must not reprice past deliveries")


class TestChain(Base):
    def test_clean_chain_audits_clean(self):
        for d in range(1, 6):
            self.deliver(120, f"2026-08-{d:02d}")
        report = ledger.audit(self.con)
        self.assertTrue(report["clean"])
        self.assertEqual(report["entries"], 5)

    def test_raw_edit_breaks_the_chain(self):
        r = self.deliver(120)
        self.con.execute("UPDATE entries SET qty_tenths = 90 WHERE seq = ?", (r.seq,))
        self.con.commit()
        report = ledger.audit(self.con)
        self.assertFalse(report["chain_intact"])
        self.assertEqual(report["breaks"][0]["kind"], "rewritten")

    def test_a_rehashed_chain_looks_perfect_and_that_is_the_whole_point(self):
        """The claim Risiti rests on: the chain is defeatable, the receipts are not."""
        r = self.deliver(120)
        self.con.execute("UPDATE entries SET qty_tenths = 90 WHERE seq = ?", (r.seq,))
        prev = ledger.GENESIS
        for row in self.con.execute("SELECT * FROM entries ORDER BY seq").fetchall():
            h = ledger.rehash(row, prev)
            self.con.execute("UPDATE entries SET prev_hash=?, hash=? WHERE seq=?",
                             (prev, h, row["seq"]))
            prev = h
        self.con.commit()

        report = ledger.audit(self.con)
        self.assertTrue(report["chain_intact"], "a re-linked chain is internally consistent")
        self.assertEqual(report["breaks"], [])
        self.assertTrue(report["receipts_failing"], "the handset receipt must still disagree")
        self.assertFalse(report["clean"])
        self.assertEqual(ledger.verify_receipt(self.con, r.code)["status"], "ALTERED")

    def test_deleting_an_entry_is_caught_by_the_missing_receipt(self):
        r = self.deliver(120)
        self.deliver(80, "2026-08-02")
        self.con.execute("DELETE FROM entries WHERE seq = ?", (r.seq,))
        self.con.commit()
        self.assertEqual(ledger.verify_receipt(self.con, r.code)["status"], "MISSING")
        self.assertFalse(ledger.audit(self.con)["clean"])


class TestReceipts(Base):
    def test_receipt_total_survives_a_rewritten_book(self):
        for d in range(1, 11):
            self.deliver(120, f"2026-08-{d:02d}")
        honest = ledger.month_total(self.con, "F-0142", "2026-08")[1]
        self.con.execute("UPDATE entries SET qty_tenths = qty_tenths - 15")
        self.con.commit()
        self.assertLess(ledger.month_total(self.con, "F-0142", "2026-08")[1], honest)
        self.assertEqual(
            ledger.receipts_total(self.con, "F-0142", "2026-08")[1], honest,
            "the sum of SMSes in hand must not move when the book moves",
        )

    def test_every_delivery_mints_exactly_one_receipt(self):
        for d in range(1, 8):
            self.deliver(120, f"2026-08-{d:02d}")
        n_entries = self.con.execute("SELECT COUNT(*) c FROM entries").fetchone()["c"]
        n_receipts = self.con.execute("SELECT COUNT(*) c FROM receipts").fetchone()["c"]
        n_sms = self.con.execute("SELECT COUNT(*) c FROM outbox").fetchone()["c"]
        self.assertEqual((n_entries, n_receipts, n_sms), (7, 7, 7))

    def test_receipt_carries_the_numbers_a_farmer_needs_to_argue(self):
        r = self.deliver(125)
        for want in ["Kiambu Ridge Dairy", "F-0142", "DELIVERED 12.5 L", "625.00", r.code]:
            self.assertIn(want, r.sms)


class TestRefusals(Base):
    def test_unregistered_clerk_cannot_record(self):
        with self.assertRaises(PermissionError):
            ledger.record_delivery(self.con, farmer_id="F-0142", qty_tenths=100,
                                   clerk_phone="+254700000000")

    def test_unknown_farmer_is_refused(self):
        with self.assertRaises(KeyError):
            ledger.record_delivery(self.con, farmer_id="F-9999", qty_tenths=100,
                                   clerk_phone=CLERK)

    def test_absurd_quantity_is_refused(self):
        with self.assertRaises(ValueError):
            self.deliver(9000)

    def test_a_refused_delivery_leaves_no_trace(self):
        try:
            self.deliver(9000)
        except ValueError:
            pass
        self.assertEqual(self.con.execute("SELECT COUNT(*) c FROM entries").fetchone()["c"], 0)


class TestUSSD(Base):
    def test_every_screen_fits_182_characters(self):
        """USSD truncates silently. A screen that overflows is a lie on a handset."""
        for d in range(1, 6):
            self.deliver(150, f"2026-08-{d:02d}")
        r = self.deliver(120, "2026-08-06")
        flows = [
            (CLERK, ""), (CLERK, "1"), (CLERK, "1*142"), (CLERK, "1*142*10.5"),
            (CLERK, "2"), (CLERK, "3"), (CLERK, "3*142"), (CLERK, "4"), (CLERK, "9"),
            (FARMER, ""), (FARMER, "1"), (FARMER, "2"), (FARMER, f"2*{r.code}"),
            (FARMER, "2*ZZZZZZ"), (FARMER, "3"), ("+254799999999", ""),
        ]
        for phone, text in flows:
            out = ussd.handle(self.con, phone, text)  # raises TooLong on overflow
            self.assertLessEqual(len(out), ussd.LIMIT, f"{text!r}")
            self.assertRegex(out, r"^(CON|END) ")

    def test_screens_after_tampering_also_fit(self):
        r = self.deliver(120)
        self.con.execute("UPDATE entries SET qty_tenths = 40 WHERE seq = ?", (r.seq,))
        self.con.commit()
        for text in ["3", "1", f"2*{r.code}"]:
            self.assertLessEqual(len(ussd.handle(self.con, FARMER, text)), ussd.LIMIT)
        self.assertLessEqual(len(ussd.handle(self.con, CLERK, "4")), ussd.LIMIT)

    def test_clerk_can_key_the_short_farmer_number(self):
        out = ussd.handle(self.con, CLERK, "1*142*12.5")
        self.assertIn("F-0142", out)
        self.assertIn("12.5 L", out)

    def test_farmer_sees_a_mismatch_when_the_book_is_edited(self):
        for d in range(1, 6):
            self.deliver(120, f"2026-08-{d:02d}")
        self.assertIn("matches every receipt", ussd.handle(self.con, FARMER, "3"))
        self.con.execute("UPDATE entries SET qty_tenths = 90")
        self.con.commit()
        out = ussd.handle(self.con, FARMER, "3")
        self.assertIn("MISMATCH", out)
        self.assertIn("750.00", out)  # 5 mornings x 3.0 L skimmed x KES 50/L

    def test_a_phone_nobody_registered_is_turned_away(self):
        self.assertTrue(ussd.handle(self.con, "+254700111222", "").startswith("END"))

    def test_bad_quantity_records_nothing(self):
        out = ussd.handle(self.con, CLERK, "1*142*12.55")
        self.assertIn("Nothing was recorded", out)
        self.assertEqual(self.con.execute("SELECT COUNT(*) c FROM entries").fetchone()["c"], 0)

    def test_phone_normalisation(self):
        self.assertEqual(ussd.normalise("0712000142"), FARMER)
        self.assertEqual(ussd.normalise("254712000142"), FARMER)
        self.assertEqual(ussd.normalise(FARMER), FARMER)


if __name__ == "__main__":
    unittest.main()

"""Tests for the claims Hakiki makes about itself.

    python3 -m unittest discover tests -v
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hakiki import paper, store  # noqa: E402
from hakiki.catalogue import PACKAGES, SUBMISSION_WINDOW_DAYS, kes  # noqa: E402
from hakiki.model import REJECT, RETURN, TRIM, UNDERCLAIM, Claim  # noqa: E402
from hakiki.rules import REGISTRY, Ledger, adjudicate  # noqa: E402

L4 = dict(facility_name="Kariobangi Sub-County Hospital", facility_level=4,
          contracted=frozenset(PACKAGES))
L3 = dict(facility_name="Dandora Health Centre", facility_level=3,
          contracted=frozenset({"OP-GEN", "MAT-NORM"}))


def claim(**over) -> Claim:
    """A claim that passes every rule, so each test can break exactly one thing."""
    base = dict(
        claim_id="C-1", member_id="SHA-1", member_name="Test Patient",
        contribution_active=True, package="OP-GEN", icd10="J06.9",
        visit_date="2026-08-14", discharge_date="2026-08-14", submitted_date="2026-08-17",
        amount_claimed_cents=150_000, docs=frozenset({"invoice"}),
        clinician_reg="KMPDC-1", los_days=1,
    )
    base.update(L4)
    base.update(over)
    return Claim(**base)


def ids(verdict) -> set[str]:
    return {f.rule_id for f in verdict.findings}


class TestBaseline(unittest.TestCase):
    def test_a_correct_claim_raises_nothing(self):
        v = adjudicate(claim())
        self.assertEqual(v.findings, [], f"unexpected: {ids(v)}")
        self.assertEqual(v.decision, "CLEAN")
        self.assertTrue(v.clean)
        self.assertEqual(v.at_risk_cents, 0)

    def test_every_registered_rule_is_reachable(self):
        """A rule nothing can trigger is a rule that is not really there."""
        triggered: set[str] = set()
        for c in [
            claim(contribution_active=False),
            claim(package="MAT-CS", icd10="O82.1", **L3),
            claim(package="DIAL-HD", icd10="N18.5",
                  contracted=frozenset({"OP-GEN"}), preauth_ref="PA-1",
                  docs=frozenset({"session_log", "invoice"})),
            claim(package="SURG-MIN", docs=frozenset({"theatre_notes", "invoice"})),
            claim(docs=frozenset()),
            claim(package="MAT-NORM", icd10="J06.9",
                  docs=frozenset({"partograph", "discharge_summary", "invoice"})),
            claim(submitted_date="2026-12-31"),
            claim(clinician_reg=""),
            claim(amount_claimed_cents=500_000),
            claim(interventions=frozenset({"LAB-BASIC"})),
            claim(package="IP-MED", visit_date="2026-08-05", discharge_date="2026-08-12",
                  los_days=2, amount_claimed_cents=448_000,
                  docs=frozenset({"discharge_summary", "invoice"})),
        ]:
            triggered |= ids(adjudicate(c))
        # SHA-DUP-01 needs a populated ledger, so it is exercised separately below.
        expected = {rid for rid, _ in REGISTRY} - {"SHA-DUP-01"}
        self.assertEqual(triggered & expected, expected,
                         f"never triggered: {expected - triggered}")


class TestDownside(unittest.TestCase):
    def test_inactive_member_loses_the_whole_claim(self):
        v = adjudicate(claim(contribution_active=False))
        self.assertIn("SHA-MEM-01", ids(v))
        self.assertEqual(v.decision, "WOULD BE REJECTED")
        self.assertEqual(v.at_risk_cents, 150_000)

    def test_package_above_the_facility_level_is_refused(self):
        v = adjudicate(claim(package="MAT-CS", icd10="O82.1", preauth_ref="PA-1",
                             docs=frozenset({"theatre_notes", "discharge_summary",
                                             "invoice"}), **L3))
        self.assertIn("SHA-LVL-01", ids(v))

    def test_uncontracted_package_is_refused(self):
        v = adjudicate(claim(package="DIAL-HD", icd10="N18.5", preauth_ref="PA-1",
                             docs=frozenset({"session_log", "invoice"}),
                             contracted=frozenset({"OP-GEN"})))
        self.assertIn("SHA-CON-01", ids(v))

    def test_missing_preauth_is_refused_not_returned(self):
        v = adjudicate(claim(package="SURG-MIN",
                             docs=frozenset({"theatre_notes", "invoice"})))
        f = next(f for f in v.findings if f.rule_id == "SHA-PRE-01")
        self.assertEqual(f.kind, REJECT)

    def test_missing_documents_are_a_return_not_a_refusal(self):
        v = adjudicate(claim(docs=frozenset()))
        f = next(f for f in v.findings if f.rule_id == "SHA-DOC-01")
        self.assertEqual(f.kind, RETURN)
        self.assertEqual(v.decision, "WOULD BE RETURNED")
        self.assertIn("invoice", f.detail)

    def test_diagnosis_must_support_the_package(self):
        docs = frozenset({"partograph", "discharge_summary", "invoice"})
        self.assertIn("SHA-DX-01",
                      ids(adjudicate(claim(package="MAT-NORM", icd10="J06.9", docs=docs,
                                           amount_claimed_cents=1_000_000))))
        self.assertNotIn("SHA-DX-01",
                         ids(adjudicate(claim(package="MAT-NORM", icd10="O80.0", docs=docs,
                                              amount_claimed_cents=1_000_000))))

    def test_duplicate_needs_a_prior_submission(self):
        c = claim()
        ledger = Ledger()
        self.assertNotIn("SHA-DUP-01", ids(adjudicate(c, ledger)))
        ledger.add(c)
        self.assertIn("SHA-DUP-01", ids(adjudicate(c, ledger)))

    def test_a_different_day_is_not_a_duplicate(self):
        ledger = Ledger()
        ledger.add(claim())
        v = adjudicate(claim(visit_date="2026-08-15", discharge_date="2026-08-15"), ledger)
        self.assertNotIn("SHA-DUP-01", ids(v))

    def test_the_submission_window_boundary(self):
        on_time = claim(discharge_date="2026-01-01", submitted_date="2026-04-01")  # 90 days
        self.assertEqual(on_time.days_to_submit, SUBMISSION_WINDOW_DAYS)
        self.assertNotIn("SHA-WIN-01", ids(adjudicate(on_time)))
        late = claim(discharge_date="2026-01-01", submitted_date="2026-04-02")
        self.assertIn("SHA-WIN-01", ids(adjudicate(late)))

    def test_tariff_excess_is_trimmed_not_refused(self):
        v = adjudicate(claim(amount_claimed_cents=500_000))
        f = next(f for f in v.findings if f.rule_id == "SHA-TAR-01")
        self.assertEqual(f.kind, TRIM)
        self.assertEqual(f.money_cents, 500_000 - PACKAGES["OP-GEN"].tariff_cents)
        self.assertEqual(v.decision, "WOULD BE TRIMMED")
        self.assertTrue(v.clean, "a trim is payable in part, so it does not block")

    def test_per_diem_cap_scales_with_bed_days(self):
        rate = PACKAGES["IP-MED"].tariff_cents
        ok = claim(package="IP-MED", los_days=4, amount_claimed_cents=rate * 4,
                   visit_date="2026-08-08", discharge_date="2026-08-12",
                   docs=frozenset({"discharge_summary", "invoice"}))
        self.assertNotIn("SHA-TAR-01", ids(adjudicate(ok)))


class TestUpside(unittest.TestCase):
    def test_work_done_and_not_billed_is_flagged_as_money_left_behind(self):
        v = adjudicate(claim(interventions=frozenset({"LAB-BASIC"})))
        f = next(f for f in v.findings if f.rule_id == "SHA-UND-01")
        self.assertEqual(f.kind, UNDERCLAIM)
        self.assertEqual(v.foregone_cents, 60_000)
        self.assertTrue(v.clean, "an under-claim must never block a submission")
        self.assertEqual(v.decision, "CLEAN")

    def test_work_already_billed_is_not_flagged(self):
        v = adjudicate(claim(interventions=frozenset({"LAB-BASIC"}),
                             claimed_addons=frozenset({"LAB-BASIC"})))
        self.assertNotIn("SHA-UND-01", ids(v))

    def test_an_addon_not_payable_with_this_package_is_not_invented(self):
        """IMG-USS is payable with MAT-CS, not with an outpatient consult."""
        v = adjudicate(claim(interventions=frozenset({"IMG-USS"})))
        self.assertNotIn("SHA-UND-01", ids(v))

    def test_understated_bed_days_are_recovered(self):
        v = adjudicate(claim(package="IP-MED", visit_date="2026-08-05",
                             discharge_date="2026-08-12", los_days=4,
                             amount_claimed_cents=PACKAGES["IP-MED"].tariff_cents * 4,
                             docs=frozenset({"discharge_summary", "invoice"})))
        f = next(f for f in v.findings if f.rule_id == "SHA-UND-02")
        self.assertEqual(f.money_cents, 3 * PACKAGES["IP-MED"].tariff_cents)


class TestMoney(unittest.TestCase):
    def test_exposure_is_counted_once_per_claim_not_once_per_reason(self):
        """Three grounds for refusing one caesarean is not three caesareans."""
        v = adjudicate(claim(package="MAT-CS", icd10="O82.1",
                             amount_claimed_cents=3_000_000,
                             docs=frozenset(), contracted=frozenset({"OP-GEN"}),
                             facility_level=3))
        self.assertGreaterEqual(len(v.blocking), 3)
        self.assertEqual(v.at_risk_cents, 3_000_000)

    def test_at_risk_never_exceeds_the_amount_billed(self):
        for c in [claim(contribution_active=False, docs=frozenset(), clinician_reg=""),
                  claim(package="MAT-CS", icd10="J06.9", docs=frozenset(), **L3)]:
            v = adjudicate(c)
            self.assertLessEqual(v.at_risk_cents, c.amount_claimed_cents)

    def test_kes_formatting(self):
        # KSh 26.87bn, the SHA arrears figure, in cents.
        self.assertEqual(kes(2_687_000_000_000), "KES 26,870,000,000.00")
        self.assertEqual(kes(150_000), "KES 1,500.00")
        self.assertEqual(kes(-60_000), "-KES 600.00")

    def test_every_finding_answers_where_why_how_and_how_much(self):
        v = adjudicate(claim(contribution_active=False, docs=frozenset(),
                             interventions=frozenset({"LAB-BASIC"})))
        self.assertTrue(v.findings)
        for f in v.findings:
            self.assertTrue(f.field, f.rule_id)
            self.assertTrue(f.detail, f.rule_id)
            self.assertTrue(f.fix, f.rule_id)
            self.assertGreater(f.money_cents, 0, f.rule_id)
            self.assertIn(f.grounding, {"REPORTED", "MECHANISM", "ILLUSTRATIVE"}, f.rule_id)


class TestStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.con = store.connect(Path(self.tmp.name) / "t.db")

    def tearDown(self):
        self.con.close()
        self.tmp.cleanup()

    def _submit(self, c: Claim):
        v = adjudicate(c, store.ledger_from(self.con))
        store.submit(self.con, c, v, at="2026-08-17T09:00:00")
        return v

    def test_a_clean_claim_refused_with_no_reason_is_unexplained(self):
        self._submit(claim())
        store.remit(self.con, "C-1", store.REJECTED, reason_code=None, paid_cents=0,
                    at="2026-11-01")
        r = store.reconcile(self.con)[0]
        self.assertEqual(r["outcome"], store.UNEXPLAINED)

    def test_silence_is_treated_as_a_refusal_not_as_pending(self):
        self._submit(claim())
        store.remit(self.con, "C-1", store.SILENT, reason_code=None, paid_cents=0,
                    at="2026-11-01")
        self.assertEqual(store.reconcile(self.con)[0]["outcome"], store.UNEXPLAINED)

    def test_a_warned_claim_paid_in_full_is_recorded_as_a_false_alarm(self):
        self._submit(claim(docs=frozenset()))
        store.remit(self.con, "C-1", store.PAID, reason_code=None, paid_cents=150_000,
                    at="2026-11-01")
        self.assertEqual(store.reconcile(self.con)[0]["outcome"], store.FALSE_ALARM)
        self.assertEqual(store.scorecard(self.con)["false_alarms"], 1)

    def test_a_warning_that_was_ignored_is_distinguished_from_a_correct_warning(self):
        self._submit(claim(contribution_active=False))
        store.remit(self.con, "C-1", store.REJECTED, reason_code="MEMBER_STATUS",
                    paid_cents=0, at="2026-11-01")
        self.assertEqual(store.reconcile(self.con)[0]["outcome"], store.IGNORED)

    def test_partial_payment_is_a_shortfall(self):
        self._submit(claim())
        store.remit(self.con, "C-1", store.PAID, reason_code=None, paid_cents=100_000,
                    at="2026-11-01")
        self.assertEqual(store.reconcile(self.con)[0]["outcome"], store.SHORTFALL)

    def test_unsettled_claims_do_not_pollute_the_scorecard(self):
        self._submit(claim())
        self.assertEqual(store.reconcile(self.con)[0]["outcome"], store.PENDING)
        card = store.scorecard(self.con)
        self.assertEqual(card["settled"], 0)
        self.assertIsNone(card["precision"])

    def test_duplicate_detection_uses_what_was_really_submitted(self):
        self._submit(claim())
        v = adjudicate(claim(claim_id="C-2"), store.ledger_from(self.con))
        self.assertIn("SHA-DUP-01", ids(v))

    def test_the_appeal_packet_names_the_absence_of_a_reason(self):
        self._submit(claim())
        store.remit(self.con, "C-1", store.REJECTED, reason_code=None, paid_cents=0,
                    at="2026-11-01")
        text = store.appeal_packet(self.con, "C-1")
        self.assertIn("No reason code was provided", text)
        self.assertIn("KES 1,500.00", text)
        self.assertIn("invoice", text)                     # what was actually attached
        self.assertIn("SHA-MEM-01", text)                  # a condition it satisfied
        self.assertIn("2026-08-17T09:00:00", text)         # timestamped
        self.assertIn("12 conditions", text)

    def test_an_appeal_for_an_unknown_claim_is_refused(self):
        with self.assertRaises(KeyError):
            store.appeal_packet(self.con, "nope")


class TestPaper(unittest.TestCase):
    def test_the_sheet_pins_a_mark_to_the_field_it_condemns(self):
        v = adjudicate(claim(contribution_active=False))
        html = paper.sheet(v)
        self.assertIn("WOULD BE REJECTED", html)
        self.assertIn('class="val red"', html)      # the field is underlined in red
        self.assertIn('class="pin red">1<', html)   # and carries mark 1

    def test_an_underclaim_is_drawn_in_blue_and_the_stamp_stays_green(self):
        html = paper.sheet(adjudicate(claim(interventions=frozenset({"LAB-BASIC"}))))
        self.assertIn('class="pin blue">1<', html)
        self.assertIn('class="stamp green"', html)

    def test_patient_names_are_escaped(self):
        html = paper.sheet(adjudicate(claim(member_name="<script>alert(1)</script>")))
        self.assertNotIn("<script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_a_clean_sheet_still_says_why_that_matters(self):
        html = paper.sheet(adjudicate(claim()))
        self.assertIn("Nothing to mark.", html)
        self.assertIn("appealable", html)

    def test_the_page_is_self_contained(self):
        html = paper.page(paper.sheet(adjudicate(claim())), title="t", lede="l")
        self.assertIn("<style>", html)
        for token in ("http://", "https://", "<script"):
            self.assertNotIn(token, html)


if __name__ == "__main__":
    unittest.main()

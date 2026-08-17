"""One morning's claims from two Nairobi facilities, marked before submission.

Writes app/desk.html -- the marked-up forms, the scorecard, and the appeal letter for
the claim the payer refused without saying why.

    python3 scripts/demo_desk.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hakiki import paper, store  # noqa: E402
from hakiki.catalogue import kes  # noqa: E402
from hakiki.model import Claim  # noqa: E402
from hakiki.rules import Ledger, adjudicate, rule_count  # noqa: E402

KARIOBANGI = dict(
    facility_name="Kariobangi Sub-County Hospital", facility_level=4,
    contracted=frozenset({"OP-GEN", "MAT-NORM", "MAT-CS", "IP-MED", "SURG-MIN"}),
)
DANDORA = dict(
    facility_name="Dandora Health Centre", facility_level=3,
    contracted=frozenset({"OP-GEN", "MAT-NORM"}),
)


def claims() -> list[Claim]:
    return [
        # Complete on every count -- and still leaving money on the table.
        Claim("KSH-26-08-0411", "SHA-4471902", "Amina Hassan", True, **DANDORA,
              package="OP-GEN", icd10="J06.9", visit_date="2026-08-14",
              discharge_date="2026-08-14", submitted_date="2026-08-17",
              amount_claimed_cents=150_000,
              docs=frozenset({"invoice"}),
              interventions=frozenset({"LAB-BASIC"}), claimed_addons=frozenset(),
              clinician_reg="KMPDC-A9921"),

        # Caesarean attempted at a health centre, with no pre-authorisation.
        Claim("KSH-26-08-0412", "SHA-2288140", "Beatrice Otieno", True, **DANDORA,
              package="MAT-CS", icd10="O82.1", visit_date="2026-08-11",
              discharge_date="2026-08-14", submitted_date="2026-08-17",
              amount_claimed_cents=3_000_000,
              docs=frozenset({"theatre_notes", "discharge_summary", "invoice"}),
              interventions=frozenset({"LAB-BASIC", "IMG-USS"}),
              claimed_addons=frozenset({"LAB-BASIC", "IMG-USS"}),
              clinician_reg="KMPDC-B1104"),

        # The commonest failure in the country: a delivery claim without the partograph.
        Claim("KSH-26-08-0413", "SHA-9910233", "Faith Chebet", True, **KARIOBANGI,
              package="MAT-NORM", icd10="O80.0", visit_date="2026-08-12",
              discharge_date="2026-08-13", submitted_date="2026-08-17",
              amount_claimed_cents=1_000_000,
              docs=frozenset({"discharge_summary", "invoice"}),
              interventions=frozenset({"LAB-BASIC"}),
              claimed_addons=frozenset({"LAB-BASIC"}),
              clinician_reg="NCK-77120"),

        # Contribution lapsed. Clinically perfect, entirely unpayable.
        Claim("KSH-26-08-0414", "SHA-5512078", "Joseph Mutiso", False, **KARIOBANGI,
              package="IP-MED", icd10="A09", visit_date="2026-08-08",
              discharge_date="2026-08-12", submitted_date="2026-08-17",
              amount_claimed_cents=896_000, los_days=4,
              docs=frozenset({"discharge_summary", "invoice"}),
              interventions=frozenset({"LAB-BASIC"}),
              claimed_addons=frozenset({"LAB-BASIC"}),
              clinician_reg="KMPDC-C3390"),

        # Bed-days understated and the total over the cap -- both directions at once.
        Claim("KSH-26-08-0415", "SHA-7743019", "Rose Nyambura", True, **KARIOBANGI,
              package="IP-MED", icd10="J18.9", visit_date="2026-08-05",
              discharge_date="2026-08-12", submitted_date="2026-08-17",
              amount_claimed_cents=1_100_000, los_days=4,
              docs=frozenset({"discharge_summary", "invoice"}),
              interventions=frozenset({"LAB-BASIC", "IMG-XRAY"}),
              claimed_addons=frozenset({"LAB-BASIC"}),
              clinician_reg="KMPDC-D5512"),

        # Dialysis: contracted nowhere here, and no pre-authorisation either.
        Claim("KSH-26-08-0416", "SHA-3320991", "Peter Kimani", True, **KARIOBANGI,
              package="DIAL-HD", icd10="N18.5", visit_date="2026-08-15",
              discharge_date="2026-08-15", submitted_date="2026-08-17",
              amount_claimed_cents=1_065_000,
              docs=frozenset({"session_log", "invoice"}),
              clinician_reg="KMPDC-E7781"),

        # Found in a drawer in August. Discharged in March.
        Claim("KSH-26-08-0417", "SHA-6604412", "Mary Wanjala", True, **KARIOBANGI,
              package="MAT-NORM", icd10="O80.9", visit_date="2026-03-02",
              discharge_date="2026-03-04", submitted_date="2026-08-17",
              amount_claimed_cents=1_000_000,
              docs=frozenset({"partograph", "discharge_summary", "invoice"}),
              clinician_reg=""),

        # Complete, correct, and about to vanish into the black hole.
        Claim("KSH-26-08-0418", "SHA-1194320", "Grace Achieng", True, **KARIOBANGI,
              package="SURG-MIN", icd10="K35.8", visit_date="2026-08-09",
              discharge_date="2026-08-10", submitted_date="2026-08-17",
              amount_claimed_cents=1_500_000,
              docs=frozenset({"theatre_notes", "invoice"}),
              interventions=frozenset({"LAB-BASIC"}),
              claimed_addons=frozenset({"LAB-BASIC"}),
              preauth_ref="PA-2026-118843", clinician_reg="KMPDC-F2201"),
    ]


def main() -> None:
    db = store.DB_PATH
    if db.exists():
        db.unlink()
    con = store.connect()

    ledger = Ledger()
    verdicts = []
    for c in claims():
        v = adjudicate(c, ledger)
        ledger.add(c)
        verdicts.append(v)

    at_risk = sum(v.at_risk_cents for v in verdicts)
    foregone = sum(v.foregone_cents for v in verdicts)
    billed = sum(v.claim.amount_claimed_cents for v in verdicts)
    blocked = [v for v in verdicts if not v.clean]

    print(f"{len(verdicts)} claims, {kes(billed)} billed, checked against "
          f"{rule_count()} conditions each")
    print(f"  {len(blocked)} would not be paid as submitted")
    print(f"  {kes(at_risk)} at risk   {kes(foregone)} never asked for")
    for v in verdicts:
        n = len(v.findings)
        print(f"  {v.claim.claim_id}  {v.decision:<20} {n} mark(s)"
              f"  risk {kes(v.at_risk_cents):>16}"
              f"  left {kes(v.foregone_cents):>13}")

    # --- the payer answers, months later, and mostly does not explain itself -----
    for v in verdicts:
        store.submit(con, v.claim, v, at="2026-08-17T09:20:00")

    store.remit(con, "KSH-26-08-0411", store.PAID, reason_code=None,
                paid_cents=150_000, at="2026-10-30")
    # Passed every check. Refused with nothing attached. This is the documented case.
    store.remit(con, "KSH-26-08-0418", store.REJECTED, reason_code=None,
                paid_cents=0, at="2026-11-14")
    # Warned as REJECT, submitted anyway, refused as predicted.
    store.remit(con, "KSH-26-08-0414", store.REJECTED, reason_code="MEMBER_STATUS",
                paid_cents=0, at="2026-10-30")
    # Hakiki warned; the payer paid in full anyway. A false alarm, and it is counted.
    store.remit(con, "KSH-26-08-0413", store.PAID, reason_code=None,
                paid_cents=1_000_000, at="2026-11-02")

    card = store.scorecard(con)
    print(f"\nsettled {card['settled']}  precision "
          f"{card['precision']:.0%}  recall {card['recall']:.0%}"
          f"  false alarms {card['false_alarms']}")
    print(f"unexplained non-payment: {card['unexplained']} claim(s), "
          f"{kes(card['unexplained_cents'])}")

    unexplained = store.unexplained(con)
    letters = [store.appeal_packet(con, r["claim_id"]) for r in unexplained]
    for text in letters:
        print("\n" + "=" * 72)
        print(text)

    # --- the page ---------------------------------------------------------------
    sheets = "".join(paper.sheet(v, index=i) for i, v in enumerate(verdicts, 1))
    tally = "".join([
        paper.tally_box("claims marked", str(len(verdicts))),
        paper.tally_box("would not be paid", str(len(blocked)), "r"),
        paper.tally_box("at risk", kes(at_risk), "r"),
        paper.tally_box("never asked for", kes(foregone), "b"),
    ])
    caveat = (
        '<div class="caveat"><b>Prototype, and honest about it.</b> SHA publishes no '
        'machine-readable benefit catalogue or rejection codebook, so every tariff, '
        'document list and window in <code>catalogue.py</code> is tagged REPORTED, '
        'MECHANISM or ILLUSTRATIVE. The engine and the appeal record are the '
        'contribution; the numbers are placeholders of the right order of magnitude. '
        'These are not real patients.</div>'
    )
    lede = (
        "SHA owed county facilities KSh 26.87bn as of 31 March 2026, and rejects or "
        "returns roughly one claim in five by value &mdash; often with no reason attached. "
        "Hakiki marks the claim while the patient is still in the room, and keeps the "
        "record that makes a silent rejection appealable."
    )
    body = sheets
    if letters:
        body += '<h2 class="band">THE BLACK HOLE &mdash; refused, no reason given</h2>'
        body += "".join(paper.letter(t, title="APPEAL PACKET / GENERATED FROM THE "
                                              "SUBMISSION RECORD") for t in letters)

    out = Path(__file__).resolve().parents[1] / "app" / "desk.html"
    out.write_text(paper.page(body, title="Hakiki — the marked claim",
                              lede=lede, tally=tally, caveat=caveat))
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()

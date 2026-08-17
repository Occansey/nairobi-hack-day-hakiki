"""The submission record, and what it is for.

Hospital administrators describe SHA rejections as arriving with no feedback, no
dispute mechanism, and no reason code -- an information black hole. You cannot appeal
a decision that was never explained.

So Hakiki writes down, at the moment of submission, exactly which rules the claim
satisfied and which it did not. Months later, when a rejection arrives bare, the
facility is not arguing from memory. It is holding a timestamped record that says:
these seventeen conditions were verified on this date; no reason code was returned;
here is the specific question we are entitled to an answer to.

The record also grades Hakiki. Every warning it raised that the payer went on to pay
in full is a false alarm, counted and reported. A compliance tool that hides its own
false-alarm rate is asking a hospital to take its word for the thing it is selling.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict
from pathlib import Path

from .catalogue import kes
from .model import REJECT, RETURN, Claim, Finding, Verdict
from .rules import REGISTRY, Ledger, adjudicate

DB_PATH = Path(__file__).resolve().parents[2] / "app" / "hakiki.db"

PAID = "paid"
REJECTED = "rejected"
SILENT = "silent"        # nothing came back at all, which is its own documented failure

SCHEMA = """
CREATE TABLE IF NOT EXISTS submissions (
    claim_id       TEXT PRIMARY KEY,
    facility       TEXT NOT NULL,
    member_id      TEXT NOT NULL,
    package        TEXT NOT NULL,
    visit_date     TEXT NOT NULL,
    amount_cents   INTEGER NOT NULL,
    submitted_at   TEXT NOT NULL,
    predicted      TEXT NOT NULL,     -- the verdict string at submission
    rules_run      INTEGER NOT NULL,  -- how many conditions were verified
    rules_passed   TEXT NOT NULL,     -- json list of rule ids that raised nothing
    findings       TEXT NOT NULL,     -- json list of Finding
    claim          TEXT NOT NULL      -- json snapshot, so an appeal can quote it
);

CREATE TABLE IF NOT EXISTS remittances (
    claim_id     TEXT PRIMARY KEY REFERENCES submissions(claim_id),
    status       TEXT NOT NULL,       -- paid | rejected | silent
    reason_code  TEXT,                -- null is the whole problem
    paid_cents   INTEGER NOT NULL DEFAULT 0,
    received_at  TEXT NOT NULL
);
"""


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    p = Path(path) if path else DB_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(p)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con


def ledger_from(con: sqlite3.Connection) -> Ledger:
    rows = con.execute("SELECT member_id, package, visit_date FROM submissions").fetchall()
    return Ledger({(r["member_id"], r["package"], r["visit_date"]) for r in rows})


def submit(con: sqlite3.Connection, claim: Claim, verdict: Verdict, at: str) -> None:
    """Record a claim as sent, together with what Hakiki thought of it at the time."""
    raised = {f.rule_id for f in verdict.findings}
    passed = [rid for rid, _ in REGISTRY if rid not in raised]
    con.execute(
        "INSERT OR REPLACE INTO submissions (claim_id, facility, member_id, package,"
        " visit_date, amount_cents, submitted_at, predicted, rules_run, rules_passed,"
        " findings, claim) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            claim.claim_id, claim.facility_name, claim.member_id, claim.package,
            claim.visit_date, claim.amount_claimed_cents, at, verdict.decision,
            len(REGISTRY), json.dumps(passed),
            json.dumps([asdict(f) for f in verdict.findings]),
            json.dumps({k: (sorted(v) if isinstance(v, frozenset) else v)
                        for k, v in asdict(claim).items()}),
        ),
    )
    con.commit()


def remit(con: sqlite3.Connection, claim_id: str, status: str, *, reason_code: str | None,
          paid_cents: int, at: str) -> None:
    con.execute("INSERT OR REPLACE INTO remittances VALUES (?,?,?,?,?)",
                (claim_id, status, reason_code, paid_cents, at))
    con.commit()


# ------------------------------------------------------------- reconciliation

AGREED = "agreed"                # warned, and the payer refused. The tool was right.
UNEXPLAINED = "unexplained"      # passed every check, refused with no reason. Appealable.
FALSE_ALARM = "false_alarm"      # warned, and the payer paid in full. The tool was wrong.
SHORTFALL = "shortfall"          # paid, but less than claimed, with no explanation.
CLEAN_PAID = "clean_paid"        # passed, paid in full. The boring, correct case.
IGNORED = "ignored_warning"      # warned as REJECT, submitted anyway, refused.
PENDING = "pending"


def reconcile(con: sqlite3.Connection) -> list[dict]:
    """Compare what Hakiki predicted against what the payer actually did."""
    out = []
    rows = con.execute(
        "SELECT s.*, r.status, r.reason_code, r.paid_cents, r.received_at"
        " FROM submissions s LEFT JOIN remittances r ON r.claim_id = s.claim_id"
        " ORDER BY s.submitted_at, s.claim_id"
    ).fetchall()

    for r in rows:
        findings = json.loads(r["findings"])
        warned = [f for f in findings if f["kind"] in (REJECT, RETURN)]
        predicted_bad = bool(warned)
        status = r["status"]

        if status is None:
            outcome = PENDING
        elif status == PAID and r["paid_cents"] >= r["amount_cents"]:
            outcome = FALSE_ALARM if predicted_bad else CLEAN_PAID
        elif status == PAID:
            outcome = SHORTFALL
        else:  # rejected or silent
            if not predicted_bad:
                outcome = UNEXPLAINED
            elif any(f["kind"] == REJECT for f in warned):
                outcome = IGNORED
            else:
                outcome = AGREED

        out.append({
            "claim_id": r["claim_id"], "facility": r["facility"], "member_id": r["member_id"],
            "package": r["package"], "amount_cents": r["amount_cents"],
            "predicted": r["predicted"], "status": status or "-",
            "reason_code": r["reason_code"], "paid_cents": r["paid_cents"] or 0,
            "outcome": outcome, "rules_run": r["rules_run"],
            "rules_passed": json.loads(r["rules_passed"]),
            "warned": [f["rule_id"] for f in warned],
            "submitted_at": r["submitted_at"], "received_at": r["received_at"],
        })
    return out


def scorecard(con: sqlite3.Connection) -> dict:
    """Hakiki's own accuracy, including the number that makes it look worst."""
    rows = [r for r in reconcile(con) if r["outcome"] != PENDING]
    counts: dict[str, int] = {}
    money: dict[str, int] = {}
    for r in rows:
        counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
        money[r["outcome"]] = money.get(r["outcome"], 0) + r["amount_cents"]

    warned_and_refused = counts.get(AGREED, 0) + counts.get(IGNORED, 0)
    warned_total = warned_and_refused + counts.get(FALSE_ALARM, 0)
    refused_total = warned_and_refused + counts.get(UNEXPLAINED, 0)

    return {
        "settled": len(rows),
        "counts": counts,
        "money": money,
        # Of the claims Hakiki warned about, how many did the payer actually refuse?
        "precision": (warned_and_refused / warned_total) if warned_total else None,
        # Of the claims the payer refused, how many had Hakiki warned about?
        "recall": (warned_and_refused / refused_total) if refused_total else None,
        "false_alarms": counts.get(FALSE_ALARM, 0),
        "unexplained": counts.get(UNEXPLAINED, 0),
        "unexplained_cents": money.get(UNEXPLAINED, 0),
    }


# ------------------------------------------------------------- appeal packets


def appeal_packet(con: sqlite3.Connection, claim_id: str) -> str:
    """The letter a facility could not previously write.

    Deliberately not a form letter about being unhappy. It is a list of verified
    conditions, a statement of what was not returned, and one specific request.
    """
    row = con.execute(
        "SELECT s.*, r.status, r.reason_code, r.paid_cents, r.received_at"
        " FROM submissions s LEFT JOIN remittances r ON r.claim_id = s.claim_id"
        " WHERE s.claim_id = ?", (claim_id,)
    ).fetchone()
    if row is None:
        raise KeyError(claim_id)

    passed = json.loads(row["rules_passed"])
    findings: list[dict] = json.loads(row["findings"])
    claim = json.loads(row["claim"])
    reason = row["reason_code"]

    lines = [
        "APPEAL — UNEXPLAINED NON-PAYMENT",
        "",
        f"Facility        {row['facility']}",
        f"Claim           {row['claim_id']}",
        f"Member          {claim['member_name']} ({row['member_id']})",
        f"Package         {row['package']}    Encounter {row['visit_date']}",
        f"Amount claimed  {kes(row['amount_cents'])}",
        f"Submitted       {row['submitted_at']}",
        f"Outcome         {row['status'] or 'nothing received'}"
        + (f", paid {kes(row['paid_cents'] or 0)}" if row["status"] == PAID else ""),
        f"Reason returned {reason or 'NONE — no reason code was provided'}",
        "",
        "PRE-SUBMISSION VERIFICATION",
        f"At submission this claim was checked against {row['rules_run']} conditions "
        f"and satisfied {len(passed)} of them:",
        "  " + ", ".join(passed) if passed else "  (none)",
    ]

    if findings:
        lines += ["", "Conditions raised at submission and their disposition:"]
        for f in findings:
            lines.append(f"  {f['rule_id']} [{f['kind']}] {f['title']}")
    else:
        lines += ["", "No condition was raised. The claim was complete on submission."]

    lines += [
        "",
        "GROUNDS",
        "This claim satisfied every condition verified above on the date of submission,",
        "and no reason code accompanied the non-payment. Absent a stated ground, the",
        "facility cannot correct, cannot resubmit, and cannot concede.",
        "",
        "REQUESTED",
        "  1. The reason code and the rule relied upon for this specific claim.",
        "  2. If the ground is a missing document, its name — the attachments at",
        "     submission were: " + (", ".join(claim.get("docs") or []) or "none recorded") + ".",
        "  3. Failing a stated ground within the appeal window, settlement of "
        f"{kes(row['amount_cents'])}.",
        "",
        "Attached: the submission snapshot and the verification record, both timestamped",
        f"{row['submitted_at']}.",
    ]
    return "\n".join(lines)


def unexplained(con: sqlite3.Connection) -> list[dict]:
    return [r for r in reconcile(con) if r["outcome"] == UNEXPLAINED]


def adjudicate_against_store(con: sqlite3.Connection, claim: Claim) -> Verdict:
    """Adjudicate with duplicate detection wired to what has really been submitted."""
    return adjudicate(claim, ledger_from(con))


def findings_of(row: dict) -> list[Finding]:
    return [Finding(**f) for f in row["findings"]] if isinstance(row.get("findings"), list) else []

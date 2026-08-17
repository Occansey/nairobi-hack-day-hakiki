"""The engine: run every rule against a claim, before it is ever submitted.

Rules are ordinary functions in a registry. Each yields zero or more Findings. They
do not know about each other and they do not short-circuit -- a facility needs the
whole list in one pass, because the patient is in the room now and will not be
tomorrow.

Two directions, deliberately:

  downside   what the payer will refuse. Everyone builds this.
  upside     what the facility is entitled to and did not claim. Nobody builds this,
             and it is the half that makes a hospital CFO take the meeting.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator

from .catalogue import (
    ADDONS,
    LEVELS,
    PACKAGES,
    RETURN_DELAY_DAYS,
    SUBMISSION_WINDOW_DAYS,
    kes,
)
from .model import REJECT, RETURN, TRIM, UNDERCLAIM, Claim, Finding, Verdict

Rule = Callable[[Claim, "Ledger"], Iterator[Finding]]
REGISTRY: list[tuple[str, Rule]] = []


class Ledger:
    """What the engine is allowed to know about claims already submitted.

    Kept behind an interface so duplicate detection works the same against a live
    database and against nothing at all (a clinic's first day on the tool).
    """

    def __init__(self, seen: set[tuple[str, str, str]] | None = None) -> None:
        self.seen = seen or set()  # (member_id, package, visit_date)

    def already_claimed(self, c: Claim) -> bool:
        return (c.member_id, c.package, c.visit_date) in self.seen

    def add(self, c: Claim) -> None:
        self.seen.add((c.member_id, c.package, c.visit_date))


def rule(rule_id: str) -> Callable[[Rule], Rule]:
    def wrap(fn: Rule) -> Rule:
        REGISTRY.append((rule_id, fn))
        return fn

    return wrap


# ------------------------------------------------------------------ downside


@rule("SHA-MEM-01")
def member_not_active(c: Claim, _l: Ledger) -> Iterator[Finding]:
    if not c.contribution_active:
        yield Finding(
            "SHA-MEM-01", REJECT, "member_id",
            "Contribution not active on the date of service",
            f"{c.member_name} ({c.member_id}) was not in active contribution status on "
            f"{c.visit_date}. The whole claim is refused, not reduced.",
            "Verify status on the member portal before discharge. If the household is "
            "indigent, file under means-tested cover instead of contributory.",
            c.amount_claimed_cents,
            "MECHANISM", "Payment contingent on active contribution status",
        )


@rule("SHA-LVL-01")
def level_not_entitled(c: Claim, _l: Ledger) -> Iterator[Finding]:
    pkg = PACKAGES.get(c.package)
    if pkg and c.facility_level < pkg.min_level:
        yield Finding(
            "SHA-LVL-01", REJECT, "package",
            f"{pkg.code} is not payable at a Level {c.facility_level} facility",
            f"{pkg.name} requires Level {pkg.min_level} "
            f"({LEVELS.get(pkg.min_level, '?')}); this is Level {c.facility_level} "
            f"({LEVELS.get(c.facility_level, '?')}).",
            "Claim the package this level is entitled to, or bill the receiving "
            "facility's claim if the patient was referred.",
            c.amount_claimed_cents,
            "MECHANISM", "Benefit packages tied to KEPH facility level",
        )


@rule("SHA-CON-01")
def package_not_contracted(c: Claim, _l: Ledger) -> Iterator[Finding]:
    if c.package not in c.contracted:
        yield Finding(
            "SHA-CON-01", REJECT, "package",
            f"Facility is not contracted for {c.package}",
            f"{c.facility_name} has no active contract line for "
            f"{PACKAGES[c.package].name if c.package in PACKAGES else c.package}.",
            "Apply for the contract line, or refer. Submitting uncontracted work is "
            "unpaid work.",
            c.amount_claimed_cents,
            "MECHANISM", "Contracted-package scope per facility",
        )


@rule("SHA-PRE-01")
def preauth_missing(c: Claim, _l: Ledger) -> Iterator[Finding]:
    pkg = PACKAGES.get(c.package)
    if pkg and pkg.requires_preauth and not c.preauth_ref:
        yield Finding(
            "SHA-PRE-01", REJECT, "preauth_ref",
            "Pre-authorisation reference is missing",
            f"{pkg.name} requires pre-authorisation. No reference is recorded, so the "
            "claim is refused regardless of clinical merit.",
            "Obtain the reference now, while the patient is still admitted. After "
            "discharge it is an appeal, not a correction.",
            c.amount_claimed_cents,
            "MECHANISM", "Pre-authorisation required for specified packages",
        )


@rule("SHA-DOC-01")
def documents_missing(c: Claim, _l: Ledger) -> Iterator[Finding]:
    pkg = PACKAGES.get(c.package)
    if not pkg:
        return
    missing = sorted(pkg.required_docs - c.docs)
    if missing:
        delayed = c.amount_claimed_cents
        yield Finding(
            "SHA-DOC-01", RETURN, "documents",
            f"{len(missing)} required document(s) not attached",
            "Missing: " + ", ".join(m.replace("_", " ") for m in missing) + ". This is "
            f"the largest reported rejection bucket: returned for correction, roughly "
            f"{RETURN_DELAY_DAYS} days of delay on {kes(delayed)} before it is even "
            "re-queued.",
            "Attach before submission. A returned claim is not a refused claim, but a "
            "facility with 90% SHA income cannot fund a 45-day round trip.",
            delayed,
            "REPORTED", "Claims returned for correction / awaiting missing documentation",
        )


@rule("SHA-DX-01")
def diagnosis_package_mismatch(c: Claim, _l: Ledger) -> Iterator[Finding]:
    pkg = PACKAGES.get(c.package)
    if not pkg or not pkg.icd_prefixes:
        return
    if not any(c.icd10.upper().startswith(p) for p in sorted(pkg.icd_prefixes)):
        yield Finding(
            "SHA-DX-01", RETURN, "icd10",
            f"Diagnosis {c.icd10} does not support {pkg.code}",
            f"{pkg.name} expects a diagnosis in "
            f"{'/'.join(sorted(pkg.icd_prefixes))}; the claim carries {c.icd10}.",
            "Correct the coding if it is a coding error. If the diagnosis is right, the "
            "package is wrong, so change the package, not the diagnosis.",
            c.amount_claimed_cents,
            "MECHANISM", "Diagnosis-to-package consistency",
        )


@rule("SHA-DUP-01")
def duplicate_claim(c: Claim, ledger: Ledger) -> Iterator[Finding]:
    if ledger.already_claimed(c):
        yield Finding(
            "SHA-DUP-01", REJECT, "claim_id",
            "Duplicate of a claim already submitted",
            f"{c.member_id} already has a {c.package} claim for {c.visit_date}.",
            "If this is a genuine second episode, note the time and the distinct "
            "diagnosis. If it is a resubmission, use the appeal route instead, because a "
            "resubmission reads as fraud.",
            c.amount_claimed_cents,
            "MECHANISM", "One claim per member per package per encounter",
        )


@rule("SHA-WIN-01")
def outside_submission_window(c: Claim, _l: Ledger) -> Iterator[Finding]:
    if c.days_to_submit > SUBMISSION_WINDOW_DAYS:
        yield Finding(
            "SHA-WIN-01", REJECT, "submitted_date",
            f"Submitted {c.days_to_submit} days after discharge",
            f"The window is {SUBMISSION_WINDOW_DAYS} days. This claim is "
            f"{c.days_to_submit - SUBMISSION_WINDOW_DAYS} days late and is "
            "time-barred on arrival.",
            "Nothing repairs this at submission. It is an appeal with a documented "
            "reason for delay, or it is written off. Decide now, not in six months.",
            c.amount_claimed_cents,
            "ILLUSTRATIVE", f"{SUBMISSION_WINDOW_DAYS}-day submission window",
        )


@rule("SHA-REG-01")
def clinician_unregistered(c: Claim, _l: Ledger) -> Iterator[Finding]:
    reg = (c.clinician_reg or "").strip()
    if not reg:
        yield Finding(
            "SHA-REG-01", RETURN, "clinician_reg",
            "No practitioner registration number",
            "The attending practitioner's registration number is blank.",
            "Enter the KMPDC/NCK number. An unsigned claim is a compliance rejection, "
            "and compliance is the bucket that swallowed KES 3.4bn.",
            c.amount_claimed_cents,
            "REPORTED", "Claims rejected over compliance issues",
        )


@rule("SHA-TAR-01")
def tariff_exceeded(c: Claim, _l: Ledger) -> Iterator[Finding]:
    pkg = PACKAGES.get(c.package)
    if not pkg:
        return
    cap = pkg.tariff_cents * (c.los_days if pkg.per_diem else 1)
    if c.amount_claimed_cents > cap:
        excess = c.amount_claimed_cents - cap
        basis = f"{kes(pkg.tariff_cents)}/day x {c.los_days} days" if pkg.per_diem \
            else kes(pkg.tariff_cents)
        yield Finding(
            "SHA-TAR-01", TRIM, "amount_claimed",
            f"Claim exceeds the {pkg.code} tariff by {kes(excess)}",
            f"Claimed {kes(c.amount_claimed_cents)} against a cap of {basis}. The payer "
            "trims to the cap and pays the rest never.",
            "Either the amount is wrong or the bed-day count is understated. Check the "
            "discharge date before you accept the trim.",
            excess,
            "ILLUSTRATIVE", "Package tariff cap",
        )


# -------------------------------------------------------------------- upside


@rule("SHA-UND-01")
def unclaimed_payable_addons(c: Claim, _l: Ledger) -> Iterator[Finding]:
    """Work that was done, is separately payable, and was not billed."""
    pkg = PACKAGES.get(c.package)
    if not pkg:
        return
    for code in sorted(pkg.payable_addons & c.interventions - c.claimed_addons):
        name, worth = ADDONS[code]
        yield Finding(
            "SHA-UND-01", UNDERCLAIM, "interventions",
            f"{name} was performed and not claimed",
            f"{code} is separately payable alongside {pkg.code} and does not appear on "
            f"the claim. {kes(worth)} the facility is entitled to and did not ask for.",
            f"Add {code} to the claim lines. This is not upcoding, because the intervention is "
            "in the notes.",
            worth,
            "ILLUSTRATIVE", f"{code} separately payable with {pkg.code}",
        )


@rule("SHA-UND-02")
def understated_bed_days(c: Claim, _l: Ledger) -> Iterator[Finding]:
    """A per-diem package billed for fewer days than the patient was actually in."""
    pkg = PACKAGES.get(c.package)
    if not pkg or not pkg.per_diem:
        return
    from datetime import date

    actual = (date.fromisoformat(c.discharge_date) - date.fromisoformat(c.visit_date)).days
    actual = max(actual, 1)
    if actual > c.los_days:
        gap = actual - c.los_days
        yield Finding(
            "SHA-UND-02", UNDERCLAIM, "los_days",
            f"{gap} bed-day(s) not claimed",
            f"Admission {c.visit_date} to discharge {c.discharge_date} is {actual} days; "
            f"the claim states {c.los_days}. At {kes(pkg.tariff_cents)}/day that is "
            f"{kes(gap * pkg.tariff_cents)} left behind.",
            "Correct the bed-day count to match the discharge summary.",
            gap * pkg.tariff_cents,
            "ILLUSTRATIVE", f"{pkg.code} per-diem bed-day counting",
        )


# ---------------------------------------------------------------- the engine


def adjudicate(claim: Claim, ledger: Ledger | None = None) -> Verdict:
    """Run every rule. No short-circuit: a facility needs the whole list in one pass."""
    ledger = ledger if ledger is not None else Ledger()
    verdict = Verdict(claim)
    for _rule_id, fn in REGISTRY:
        verdict.findings.extend(fn(claim, ledger))
    return verdict


def rule_count() -> int:
    return len(REGISTRY)

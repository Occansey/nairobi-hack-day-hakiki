"""The claim, the finding, the verdict.

A Finding always answers four questions, because a finding that answers fewer is the
thing hospitals already get from SHA and cannot act on:

    where   which field on the form -- so it can be pinned to the paper
    why     the rule, named, with its grounding declared
    how     the specific repair, not "review and resubmit"
    what    the money, in shillings, at risk or left behind
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date

REJECT = "reject"          # payer pays nothing
RETURN = "return"          # payer sends it back; cash arrives months later, if ever
TRIM = "trim"              # payer pays less than claimed
UNDERCLAIM = "underclaim"  # facility is owed more than it asked for

SEVERITY = {REJECT: 3, RETURN: 2, TRIM: 1, UNDERCLAIM: 0}


@dataclass
class Claim:
    claim_id: str
    member_id: str
    member_name: str
    contribution_active: bool
    facility_name: str
    facility_level: int
    contracted: frozenset[str]
    package: str
    icd10: str
    visit_date: str
    discharge_date: str
    submitted_date: str
    amount_claimed_cents: int
    docs: frozenset[str] = frozenset()
    interventions: frozenset[str] = frozenset()   # what was actually done
    claimed_addons: frozenset[str] = frozenset()  # what was actually billed
    preauth_ref: str | None = None
    clinician_reg: str | None = None
    los_days: int = 1

    @property
    def days_to_submit(self) -> int:
        d0 = date.fromisoformat(self.discharge_date)
        d1 = date.fromisoformat(self.submitted_date)
        return (d1 - d0).days


@dataclass
class Finding:
    rule_id: str
    kind: str
    field: str          # the form field this mark is pinned to
    title: str
    detail: str
    fix: str
    money_cents: int
    grounding: str
    citation: str

    @property
    def rank(self) -> int:
        return SEVERITY[self.kind]


@dataclass
class Verdict:
    claim: Claim
    findings: list[Finding] = field(default_factory=list)

    @property
    def blocking(self) -> list[Finding]:
        return [f for f in self.findings if f.kind in (REJECT, RETURN)]

    @property
    def decision(self) -> str:
        kinds = {f.kind for f in self.findings}
        if REJECT in kinds:
            return "WOULD BE REJECTED"
        if RETURN in kinds:
            return "WOULD BE RETURNED"
        if TRIM in kinds:
            return "WOULD BE TRIMMED"
        return "CLEAN"

    @property
    def clean(self) -> bool:
        return not self.blocking

    @property
    def at_risk_cents(self) -> int:
        """Money the payer will not send if this is submitted as it stands.

        Counted once per claim, not once per reason. Three grounds for refusing the
        same caesarean do not put three caesareans at risk -- and a total that can
        exceed the amount billed is the kind of number that gets a tool thrown out of
        a finance meeting. Individual findings still carry the full exposure, because
        each one on its own is sufficient to lose it.
        """
        kinds = {f.kind for f in self.findings}
        if REJECT in kinds or RETURN in kinds:
            return self.claim.amount_claimed_cents
        return sum(f.money_cents for f in self.findings if f.kind == TRIM)

    @property
    def foregone_cents(self) -> int:
        """Money the facility is entitled to and did not ask for."""
        return sum(f.money_cents for f in self.findings if f.kind == UNDERCLAIM)

    def sorted_findings(self) -> list[Finding]:
        return sorted(self.findings, key=lambda f: (-f.rank, f.rule_id))

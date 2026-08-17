"""The rule pack — the only file that is payer-specific.

READ THIS BEFORE BELIEVING ANY NUMBER IN IT.

Hakiki's contribution is the engine and the appeal record, not this table. SHA does
not publish a machine-readable benefit catalogue or a rejection-reason codebook, so
every entry below carries an explicit `grounding`:

  REPORTED     the *category* is documented in public reporting on SHA rejections
               (rejected / returned for correction / awaiting missing documentation,
               and "compliance issues" as a rejection bucket).
  MECHANISM    the mechanism is how SHA is publicly described to work -- benefit
               packages tied to KEPH facility levels, pre-authorisation for some
               packages, payment contingent on an active contribution status.
  ILLUSTRATIVE the specific tariff, document list, or window is a placeholder chosen
               to be the right order of magnitude. It is NOT SHA's published figure.

Swapping in SHA's real catalogue is editing this file. No engine change, no
migration. That is deliberate: a rules engine whose rules are hard-coded into its
logic is a rewrite every time a payer changes a circular.
"""

from __future__ import annotations

from dataclasses import dataclass, field

# Kenya's KEPH tiers. A benefit payable at Level 4 is not payable at a dispensary,
# and claiming it there is a documented category of rejection.  [MECHANISM]
LEVELS = {
    2: "Dispensary",
    3: "Health centre",
    4: "Sub-county / county hospital",
    5: "County referral hospital",
    6: "National referral hospital",
}

# Days after discharge within which a claim must reach the payer.  [ILLUSTRATIVE]
SUBMISSION_WINDOW_DAYS = 90

# How long a returned claim realistically costs a facility in cash-flow terms, used
# to price a "return for correction" instead of treating it as free.  [ILLUSTRATIVE]
RETURN_DELAY_DAYS = 45


@dataclass(frozen=True)
class Package:
    code: str
    name: str
    tariff_cents: int              # cap per claim, or per day when per_diem
    min_level: int
    requires_preauth: bool
    required_docs: frozenset[str]
    icd_prefixes: frozenset[str]   # empty = any diagnosis
    per_diem: bool = False
    # Interventions that are separately payable alongside this package. The source
    # of under-claiming: a facility bundles them in and is paid for neither.
    payable_addons: frozenset[str] = field(default_factory=frozenset)
    grounding: str = "ILLUSTRATIVE"


PACKAGES: dict[str, Package] = {
    "OP-GEN": Package(
        "OP-GEN", "Outpatient general consultation",
        tariff_cents=150_000, min_level=2, requires_preauth=False,
        required_docs=frozenset({"invoice"}),
        icd_prefixes=frozenset(),
        payable_addons=frozenset({"LAB-BASIC", "IMG-XRAY"}),
    ),
    "MAT-NORM": Package(
        "MAT-NORM", "Normal delivery",
        tariff_cents=1_000_000, min_level=3, requires_preauth=False,
        required_docs=frozenset({"partograph", "discharge_summary", "invoice"}),
        icd_prefixes=frozenset({"O80"}),
        payable_addons=frozenset({"LAB-BASIC"}),
    ),
    "MAT-CS": Package(
        "MAT-CS", "Caesarean section",
        tariff_cents=3_000_000, min_level=4, requires_preauth=True,
        required_docs=frozenset({"theatre_notes", "discharge_summary", "invoice"}),
        icd_prefixes=frozenset({"O82"}),
        payable_addons=frozenset({"LAB-BASIC", "IMG-USS"}),
    ),
    "IP-MED": Package(
        "IP-MED", "Inpatient medical, per bed-day",
        tariff_cents=224_000, min_level=4, requires_preauth=False,
        required_docs=frozenset({"discharge_summary", "invoice"}),
        icd_prefixes=frozenset(),
        per_diem=True,
        payable_addons=frozenset({"LAB-BASIC", "IMG-XRAY"}),
    ),
    "SURG-MIN": Package(
        "SURG-MIN", "Minor surgical procedure",
        tariff_cents=1_500_000, min_level=4, requires_preauth=True,
        required_docs=frozenset({"theatre_notes", "invoice"}),
        icd_prefixes=frozenset(),
        payable_addons=frozenset({"LAB-BASIC"}),
    ),
    "DIAL-HD": Package(
        "DIAL-HD", "Haemodialysis session",
        tariff_cents=1_065_000, min_level=4, requires_preauth=True,
        required_docs=frozenset({"session_log", "invoice"}),
        icd_prefixes=frozenset({"N18"}),
    ),
}

# Separately payable interventions and what they are worth.  [ILLUSTRATIVE]
ADDONS: dict[str, tuple[str, int]] = {
    "LAB-BASIC": ("Basic laboratory panel", 60_000),
    "IMG-XRAY": ("Plain radiograph", 120_000),
    "IMG-USS": ("Obstetric ultrasound", 200_000),
}


def kes(cents: int) -> str:
    """KES 26,870,000.00 -- the way a Kenyan hospital finance officer writes it."""
    sign = "-" if cents < 0 else ""
    c = abs(cents)
    return f"{sign}KES {c // 100:,}.{c % 100:02d}"

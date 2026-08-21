# Hakiki

**SHA refuses roughly one claim in five and often does not say why. Hakiki marks the claim
before it is submitted, and keeps the record that turns a silent refusal into an appeal.**

*Hakiki* is Swahili *kuhakiki*: to scrutinise, to verify. Built for Nairobi Hack Day,
17 August 2026. **Health.**

---

## The problem, with the numbers

Kenya's Social Health Authority owed county health facilities **KSh 26.87bn as of
31 March 2026**, more than three times the KSh 8.29bn outstanding at the end of December
2025. Roughly **one claim in five by value** is rejected, returned for correction, or stuck
awaiting documentation. **KSh 3.4bn** was rejected outright on "compliance issues".
Faith-based hospitals report being owed about **KSh 4bn**, and some draw **90% of their
income** from SHA. Facilities have gone five months without a shilling.

Two failures compound, and they need different fixes:

1. **Claims are submitted broken.** A missing partograph, a package not payable at that
   facility level, a blank practitioner number. The facility learns this weeks later, when
   the patient is long gone and the record cannot be repaired.
2. **Rejections arrive bare.** Administrators describe a system that rejects with no
   explanation and no dispute route, *an information black hole*. **You cannot appeal a
   decision that was never explained.**

## What Hakiki does

**Before submission**, it runs the payer's rules against the claim while the patient is still
in the building, the only moment a missing pre-authorisation or an unsigned form can still
be fixed rather than appealed.

**At submission**, it writes down exactly which conditions the claim satisfied, timestamped.

**Months later**, when a refusal arrives with no reason code, the facility is not arguing from
memory. It holds a record saying: *these twelve conditions were verified on this date; no
ground was returned; here is the specific question we are owed an answer to.* Hakiki generates
that letter from the submission record.

```
REQUESTED
  1. The reason code and the rule relied upon for this specific claim.
  2. If the ground is a missing document, its name; the attachments at
     submission were: invoice, theatre_notes.
  3. Failing a stated ground within the appeal window, settlement of KES 15,000.00.
```

## The half nobody builds

Every compliance tool tells a hospital what it did wrong. Hakiki also tells it **what it is
owed and did not ask for**: an intervention performed and recorded in the notes but never
billed, or bed-days understated against the discharge date. That is not upcoding; the work is
in the file. In the demo batch it comes to **KSh 8,520** across eight claims, against
KSh 71,650 at risk.

A tool that only ever costs a clinician time gets switched off. One that finds money survives
the first budget meeting.

## Three pens, not a colour ramp

The surface is **not a dashboard.** A claims officer reads a form, field by field, and someone
senior marks it in the margin. So Hakiki renders the form they already know how to read, each
mark pinned by number to the field it condemns, and a rubber stamp as the only thing legible
from a metre away.

| Pen | Meaning | Consequence |
|---|---|---|
| **red** | the payer will refuse this | the money never comes |
| **amber** | the payer will send this back | the money comes ~45 days late, if at all |
| **blue** | you are owed more than you asked for | nobody writes this one in red |

A dashboard severity ramp cannot express these differences. A *trim* is still partly payable,
so it must not block a submission. A *return* is not a refusal, but a facility drawing 90% of
its income from SHA cannot fund the round trip. An *under-claim* is not a problem with the
claim at all.

Every mark answers four questions, because a finding that answers fewer is exactly what
hospitals already get from SHA and cannot act on: **where** (which field), **why** (the named
rule and its grounding), **how** (the specific repair), **what** (the shillings).

## Run it

No dependencies. Python 3.11+, stdlib only, SQLite.

```bash
python3 scripts/demo_desk.py                    # marks 8 claims -> app/desk.html
python3 -m unittest discover tests              # 35 tests
PYTHONPATH=src python3 -m hakiki.server         # http://localhost:8000
```

The integration surface is one endpoint. A hospital information system posts the claim it is
about to submit and gets the marks back:

```bash
curl -s -X POST localhost:8000/api/mark -H 'Content-Type: application/json' \
  -d '{"claim_id":"HMIS-9001","member_id":"SHA-777","member_name":"Test Mwangi",
       "contribution_active":true,"facility_name":"Dandora Health Centre","facility_level":3,
       "contracted":["OP-GEN","MAT-NORM"],"package":"MAT-CS","icd10":"O82.1",
       "visit_date":"2026-08-15","discharge_date":"2026-08-16","submitted_date":"2026-08-17",
       "amount_claimed_cents":3000000,"docs":["theatre_notes","invoice"],
       "interventions":["IMG-USS"],"clinician_reg":"KMPDC-9"}'
```

```
WOULD BE REJECTED | at_risk 3000000 | left_behind 200000 | checked 12
 - SHA-CON-01 reject     -> package      Facility is not contracted for MAT-CS
 - SHA-LVL-01 reject     -> package      MAT-CS is not payable at a Level 3 facility
 - SHA-PRE-01 reject     -> preauth_ref  Pre-authorisation reference is missing
 - SHA-DOC-01 return     -> documents    1 required document(s) not attached
 - SHA-UND-01 underclaim -> interventions Obstetric ultrasound performed and not claimed
```

## It grades itself, and publishes the number that looks worst

Every warning Hakiki raises that the payer then pays in full is a **false alarm**, counted and
reported in `/api/scorecard` alongside precision and recall. A compliance tool that hides its
own false-alarm rate is asking a hospital to take its word for the thing it is selling. In the
demo's settled claims that is **50% precision, 50% recall, 1 false alarm**, on four
deliberately mixed outcomes, so treat it as a wiring demonstration, not a performance claim.

The reconciliation distinguishes six outcomes, and the distinctions are the point:

| Outcome | Meaning |
|---|---|
| `clean_paid` | passed, paid in full. The boring correct case. |
| `agreed` | warned, and the payer refused. The tool was right. |
| `ignored_warning` | warned as a refusal, submitted anyway, refused. On the record. |
| `false_alarm` | warned, and the payer paid in full. **The tool was wrong.** |
| `unexplained` | passed every check, refused with no reason. **Appealable.** |
| `shortfall` | paid, but less than claimed, with no explanation. |

## Where the numbers come from (read this before believing any of them)

SHA publishes no machine-readable benefit catalogue and no rejection-reason codebook. Rather
than invent authority, every entry in [`catalogue.py`](src/hakiki/catalogue.py) declares its
grounding, and each finding carries it through to the page:

- **REPORTED**: the *category* is documented in public reporting on SHA rejections
  (rejected / returned for correction / awaiting documentation; "compliance issues").
- **MECHANISM**: how SHA is publicly described to work: benefit packages tied to KEPH
  facility levels, pre-authorisation for specified packages, payment contingent on active
  contribution status.
- **ILLUSTRATIVE**: the specific tariff, document list, or window is a placeholder of the
  right order of magnitude. **Not SHA's published figure.**

Swapping in SHA's real catalogue is editing one file. No engine change, no migration, which
is the achievability argument: a rules engine with its rules hard-coded into its logic is a
rewrite every time a payer issues a circular.

## What this does not claim

- **It cannot make SHA pay.** It removes the excuses SHA is documented to rely on and creates
  a paper trail for the rest. Where the arrears are a treasury cash-flow problem rather than a
  compliance problem, a better claim changes nothing.
- **The rule pack is not SHA's.** See above. The engine is the contribution.
- **The demo batch is adversarial, not representative.** Eight claims chosen so each rule
  fires; hence 74% of value at risk against the ~20% reported nationally.
- **No PHI design work yet.** Real deployment needs Data Protection Act 2019 review, access
  control, and audit logging on the claim snapshots. The prototype stores claims in plain
  SQLite. The demo patients are invented.
- **It does not read your HMIS.** `POST /api/mark` assumes something already knows the claim;
  wiring that to a specific hospital system is per-site integration work.

## Layout

| Path | What it is |
|---|---|
| [`src/hakiki/catalogue.py`](src/hakiki/catalogue.py) | the swappable rule pack, every entry's grounding declared |
| [`src/hakiki/rules.py`](src/hakiki/rules.py) | 12 conditions: 10 downside, 2 upside |
| [`src/hakiki/model.py`](src/hakiki/model.py) | Claim, Finding, Verdict; exposure counted once per claim |
| [`src/hakiki/store.py`](src/hakiki/store.py) | the submission record, reconciliation, appeal packets, the scorecard |
| [`src/hakiki/paper.py`](src/hakiki/paper.py) | the marked form: three pens and a stamp |
| [`src/hakiki/server.py`](src/hakiki/server.py) | `/api/mark`, `/api/appeals`, `/api/scorecard` |
| [`scripts/demo_desk.py`](scripts/demo_desk.py) | one morning at two Nairobi facilities |
| [`tests/test_hakiki.py`](tests/test_hakiki.py) | 35 tests, including one that fails if a rule is unreachable |

Judged on relevance and achievability: the relevance is KSh 26.87bn and a hospital that cannot
appeal what was never explained; the achievability is that the fix is twelve rules and a
timestamp, not a platform.

### Sources

- [SHA rejects one in five claims (The Star)](https://www.the-star.co.ke/news/2026-07-04-sha-rejects-one-in-five-claims-from-hospitals)
- [Counties grapple with Sh27bn SHA debt (Daily Nation)](https://nation.africa/kenya/news/counties-grapple-with-sh27bn-sha-debt--5513370)
- [Hospitals face closure over unpaid SHA claims (Daily Nation)](https://nation.africa/kenya/health/hospitals-face-closure-auction-over-unpaid-sha-claims-lobby-warns-5343966)
- [SHA clears Ksh.27bn, rejects Ksh.3.4bn over compliance (Citizen Digital)](https://citizen.digital/article/sha-clears-ksh27-billion-in-health-claims-rejects-ksh34b-over-compliance-issues-n385751)
- [Faith-based hospitals warn on unpaid SHA bills (Christian Daily)](https://www.christiandaily.com/news/faith-based-hospitals-in-kenya-warn-unpaid-social-health-authority-bills-threaten-care-for-most-vulnerable-patients)
- [Understanding SHA claim rejections: appeals and patient rights (AMG Advocates)](https://www.amgadvocates.com/post/understanding-sha-claim-rejections-in-kenya)

## The film

A self-contained explainer, generated from the engine rather than written by hand. The marks it
shows are the marks Hakiki actually produces for that claim, and the appeal letter is the letter
`store.appeal_packet()` actually emits, so if a rule changes the film changes with it.

```bash
python3 film/build_film.py        # -> film/hakiki-film.html, 14 scenes, 2:50
```

Open it in any browser: space plays, arrows seek. Captions are
[`film/narration.json`](film/narration.json) verbatim, written in the two-voice `a`/`b` format
the Remotion pipeline in `../../04-agents-for-humans/film-video` consumes, so the same script
drives both this page and an eventual narrated MP4.

### The narrated MP4

```bash
GOOGLE_CLOUD_PROJECT=<project> ./.venv-film/bin/python film/gen_vo.py   # 37 clips -> src/vo.ts
python3 film/export_scenes.py                                          # -> src/scenes.ts
cd film-video && npx remotion render src/index.ts Hakiki out/hakiki.mp4 --codec=h264 \
  --concurrency=1 --port=3333
```

4:27, 1920x1080, h264 with AAC stereo narration in two voices. The MP4 runs longer than the
HTML film because scene lengths are derived from the real audio duration of each line, while
the page uses hand-set timings. Clips are cached by content hash, so editing one line of
`narration.json` re-synthesises that line only.

Three things the page CSS does that a frame-by-frame renderer cannot honour, overridden in
`Film.tsx`: opacity transitions, the bar-chart keyframe animation, and the flex centring on
`body`. Remotion draws every frame from a cold start, so anything driven by elapsed wall time
sits frozen at t=0 and never appears.

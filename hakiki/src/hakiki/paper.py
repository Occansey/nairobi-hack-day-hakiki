"""The surface: a claim form marked up in red pen, with a stamp.

Deliberately not a dashboard. A claims officer in a Nairobi sub-county hospital does
not read cards and charts; they read a form, field by field, and someone senior marks
it. So Hakiki renders the thing they already know how to read -- the form, with the
marks in the margin, each pinned to the field it condemns.

Three pens, because three different things happen to a claim and a dashboard colour
ramp cannot say which:

    red     the payer will refuse this. The money does not come.
    amber   the payer will send this back. The money comes late, if at all.
    blue    the facility is owed more than it asked for. Nobody writes this in red.

The stamp is the summary. It is the only thing on the page you can read from a metre
away, which is the correct amount of summary.
"""

from __future__ import annotations

import html

from .catalogue import LEVELS, PACKAGES, kes
from .model import REJECT, RETURN, TRIM, UNDERCLAIM, Verdict

PEN = {REJECT: "red", RETURN: "amber", TRIM: "amber", UNDERCLAIM: "blue"}
KIND_WORD = {REJECT: "REFUSED", RETURN: "RETURNED", TRIM: "TRIMMED", UNDERCLAIM: "UNCLAIMED"}


def e(s: object) -> str:
    return html.escape(str(s if s is not None else ""))


def _field(label: str, value: str, marks: list[int], pen: str = "") -> str:
    pins = "".join(f'<b class="pin {pen}">{n}</b>' for n in marks)
    cls = f"val {pen}" if pen else "val"
    return (f'<div class="f"><span class="lab">{e(label)}</span>'
            f'<span class="{cls}">{e(value)}{pins}</span></div>')


def sheet(verdict: Verdict, *, index: int = 1) -> str:
    c = verdict.claim
    pkg = PACKAGES.get(c.package)
    findings = verdict.sorted_findings()

    # Number every mark, and remember which field each one is pinned to.
    marks: dict[str, list[int]] = {}
    pens: dict[str, str] = {}
    for n, f in enumerate(findings, start=1):
        marks.setdefault(f.field, []).append(n)
        # A field carrying several marks takes the loudest pen.
        if f.field not in pens or f.kind == REJECT:
            pens[f.field] = PEN[f.kind]

    def fld(label: str, value: str, key: str) -> str:
        return _field(label, value, marks.get(key, []), pens.get(key, ""))

    decision = verdict.decision
    stamp_pen = ("red" if decision == "WOULD BE REJECTED"
                 else "amber" if decision in ("WOULD BE RETURNED", "WOULD BE TRIMMED")
                 else "green")
    stamp_sub = (kes(verdict.at_risk_cents) + " at risk" if verdict.at_risk_cents
                 else "ready to submit")

    notes = []
    for n, f in enumerate(findings, start=1):
        notes.append(
            f'<li class="note {PEN[f.kind]}"><b>{n}</b>'
            f'<div><p class="nt">{e(f.title)}</p>'
            f'<p class="nd">{e(f.detail)}</p>'
            f'<p class="nf"><span>FIX</span> {e(f.fix)}</p>'
            f'<p class="nm">{e(KIND_WORD[f.kind])} {e(kes(f.money_cents))}'
            f'<span class="rid">{e(f.rule_id)} · {e(f.grounding)}</span></p></div></li>'
        )
    if not notes:
        notes.append('<li class="note green"><b>✓</b><div><p class="nt">Nothing to mark.</p>'
                     '<p class="nd">Every condition checked was satisfied. This is the '
                     'record that makes an unexplained rejection appealable.</p></div></li>')

    docs = ", ".join(sorted(d.replace("_", " ") for d in c.docs)) or "none attached"
    did = ", ".join(sorted(c.interventions)) or "none"
    billed = ", ".join(sorted(c.claimed_addons)) or "none"
    cap = (pkg.tariff_cents * (c.los_days if pkg.per_diem else 1)) if pkg else 0

    return f"""
<article class="sheet" id="c{index}">
  <div class="stamp {stamp_pen}"><i>{e(decision)}</i><u>{e(stamp_sub)}</u></div>
  <header class="ph">
    <div>
      <h3>CLAIM FOR REIMBURSEMENT</h3>
      <p class="fac">{e(c.facility_name)} · Level {e(c.facility_level)}
         {e(LEVELS.get(c.facility_level, ""))}</p>
      <p class="cid">{e(c.claim_id)}</p>
    </div>
  </header>

  <div class="body">
    <section class="form">
      <div class="grid">
        {fld("Member name", c.member_name, "member_name")}
        {fld("Member no.", c.member_id + ("  · ACTIVE" if c.contribution_active
                                          else "  · NOT ACTIVE"), "member_id")}
        {fld("Benefit package", f"{c.package}: {pkg.name if pkg else 'unknown'}", "package")}
        {fld("Diagnosis (ICD-10)", c.icd10, "icd10")}
        {fld("Encounter date", c.visit_date, "visit_date")}
        {fld("Discharge date", c.discharge_date, "discharge_date")}
        {fld("Bed-days claimed", str(c.los_days) if pkg and pkg.per_diem else "n/a",
             "los_days")}
        {fld("Pre-authorisation", c.preauth_ref or "(none)", "preauth_ref")}
        {fld("Practitioner reg.", c.clinician_reg or "(blank)", "clinician_reg")}
        {fld("Date submitted", f"{c.submitted_date}  ({c.days_to_submit}d after discharge)",
             "submitted_date")}
      </div>
      <div class="wide">
        {fld("Documents attached", docs, "documents")}
        {fld("Interventions performed", did, "interventions")}
        {_field("Interventions billed", billed, [])}
      </div>
      <div class="money">
        {fld("Amount claimed", kes(c.amount_claimed_cents), "amount_claimed")}
        {_field("Tariff cap", kes(cap) + ("/day × " + str(c.los_days)
                                          if pkg and pkg.per_diem else ""), [])}
      </div>
    </section>

    <aside class="margin">
      <p class="mh">MARKED {len(findings)}</p>
      <ol class="notes">{"".join(notes)}</ol>
    </aside>
  </div>

  <footer class="pf">
    <span class="{'red' if verdict.at_risk_cents else ''}">At risk
      <b>{e(kes(verdict.at_risk_cents))}</b></span>
    <span class="{'blue' if verdict.foregone_cents else ''}">Left behind
      <b>{e(kes(verdict.foregone_cents))}</b></span>
    <span>Checked against <b>{len(findings) and '' or ''}{e(_rules_n())}</b> conditions</span>
  </footer>
</article>"""


def _rules_n() -> int:
    from .rules import rule_count

    return rule_count()


def letter(text: str, *, title: str = "APPEAL") -> str:
    return (f'<article class="sheet letter"><pre class="typed">{e(text)}</pre>'
            f'<p class="lf">{e(title)}</p></article>')


CSS = r"""
*{box-sizing:border-box}
:root{
  --desk:#211d18; --desk2:#2b251e; --paper:#f8f4e9; --ink:#221f1a; --faint:#7d7566;
  --rule:#d8d0bd; --red:#b3261e; --amber:#9a6207; --blue:#12547e; --green:#186a3b;
  --type:ui-monospace,SFMono-Regular,"SF Mono",Menlo,Consolas,monospace;
}
body{margin:0;background:
  radial-gradient(120% 90% at 50% -10%,var(--desk2),var(--desk) 70%);
  color:var(--paper);font:15px/1.55 ui-sans-serif,system-ui,-apple-system,Segoe UI,sans-serif;
  padding:30px 20px 70px}
.masthead{max-width:1080px;margin:0 auto 26px;display:flex;gap:20px;align-items:flex-end;
  justify-content:space-between;flex-wrap:wrap;border-bottom:1px solid #423a2f;padding-bottom:16px}
.masthead h1{margin:0;font-size:27px;letter-spacing:-.015em;font-weight:650}
.masthead h1 em{font-style:normal;color:#c9a227}
.masthead p{margin:6px 0 0;color:#a49a88;font-size:13.5px;max-width:66ch}
.tally{display:flex;gap:9px;flex-wrap:wrap}
.tally div{background:#2f281f;border:1px solid #43392c;border-radius:3px;padding:8px 12px;
  min-width:112px}
.tally b{display:block;font-family:var(--type);font-size:16px;color:var(--paper)}
.tally span{font-size:10.5px;letter-spacing:.11em;color:#9b9080;text-transform:uppercase}
.tally .r b{color:#f08a80}.tally .b b{color:#7fc4ee}

.caveat{max-width:1080px;margin:0 auto 24px;border-left:3px solid #c9a227;
  background:#2b2519;padding:10px 14px;font-size:12.5px;color:#c4b89f;border-radius:0 3px 3px 0}
.caveat b{color:#e6d5ab}

.sheet{position:relative;max-width:1080px;margin:0 auto 34px;background:var(--paper);
  color:var(--ink);border-radius:2px;padding:26px 30px 0;
  box-shadow:0 1px 0 #fffbf0 inset,0 18px 40px -12px rgba(0,0,0,.6),0 2px 5px rgba(0,0,0,.4)}
/* the punched holes and the exercise-book margin rule */
.sheet:before{content:"";position:absolute;left:52px;top:0;bottom:0;width:1px;
  background:#e7b4ad}

.ph{border-bottom:2px solid var(--ink);padding:0 240px 10px 34px}
@media (max-width:640px){.ph{padding-right:34px}}
.ph h3{margin:0;font-size:13px;letter-spacing:.2em;font-weight:700}
.fac{margin:5px 0 0;font-size:13px;color:#4a443a}
.cid{margin:7px 0 0;font-family:var(--type);font-size:12px;color:#4a443a;
  display:inline-block;border:1px solid var(--rule);padding:3px 8px;white-space:nowrap}

.body{display:grid;grid-template-columns:1fr 340px;gap:0}
@media (max-width:900px){.body{grid-template-columns:1fr}}
.form{padding:16px 24px 18px 34px}
.grid{display:grid;grid-template-columns:1fr 1fr;gap:2px 22px}
@media (max-width:640px){.grid{grid-template-columns:1fr}}
.f{padding:7px 0 6px;border-bottom:1px dotted var(--rule);min-width:0}
.lab{display:block;font-size:9.5px;letter-spacing:.13em;text-transform:uppercase;
  color:var(--faint);margin-bottom:2px}
.val{font-family:var(--type);font-size:13.5px;word-break:break-word;display:block}
.val.red{color:var(--red);text-decoration:underline wavy var(--red);text-underline-offset:3px}
.val.amber{color:var(--amber);text-decoration:underline wavy var(--amber);
  text-underline-offset:3px}
.val.blue{color:var(--blue);text-decoration:underline wavy var(--blue);
  text-underline-offset:3px}
.wide,.money{margin-top:10px}
.money{display:grid;grid-template-columns:1fr 1fr;gap:2px 22px;margin-top:12px;
  border-top:2px solid var(--ink);padding-top:6px}
.money .val{font-size:15px}

/* the pinned numbers, drawn like a biro circle */
.pin{display:inline-flex;align-items:center;justify-content:center;width:16px;height:16px;
  border-radius:50%;font-size:10px;font-weight:700;font-family:ui-sans-serif,sans-serif;
  margin-left:6px;vertical-align:2px;color:#fff}
.pin.red{background:var(--red)}.pin.amber{background:var(--amber)}
.pin.blue{background:var(--blue)}

/* the marking margin */
.margin{border-left:1px solid var(--rule);background:#f3eee0;padding:16px 20px 18px;
  border-radius:0 2px 0 0}
.mh{margin:0 0 10px;font-size:9.5px;letter-spacing:.16em;color:var(--faint)}
.notes{list-style:none;margin:0;padding:0}
.note{display:flex;gap:9px;padding:0 0 13px;margin:0 0 13px;
  border-bottom:1px dotted var(--rule)}
.notes li:last-child{border-bottom:0;margin-bottom:0;padding-bottom:0}
.note>b{flex:0 0 17px;height:17px;border-radius:50%;color:#fff;font-size:10px;
  display:flex;align-items:center;justify-content:center;margin-top:2px}
.note.red>b{background:var(--red)}.note.amber>b{background:var(--amber)}
.note.blue>b{background:var(--blue)}.note.green>b{background:var(--green)}
.note>div{min-width:0}
.nt{margin:0;font-size:13px;font-weight:650;line-height:1.35}
.note.red .nt{color:var(--red)}.note.amber .nt{color:var(--amber)}
.note.blue .nt{color:var(--blue)}.note.green .nt{color:var(--green)}
.nd{margin:4px 0 0;font-size:12px;color:#4c463c;line-height:1.45}
.nf{margin:6px 0 0;font-size:12px;color:#2e2a23;line-height:1.45}
.nf span{font-size:9px;letter-spacing:.13em;color:var(--faint);border:1px solid var(--rule);
  padding:1px 4px;margin-right:5px;vertical-align:1px}
.nm{margin:6px 0 0;font-family:var(--type);font-size:11.5px;color:#3a352c;
  display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap}
.rid{color:var(--faint);font-size:10px}

/* the stamp: the only thing readable from a metre away */
.stamp{position:absolute;top:16px;right:26px;transform:rotate(-7deg);text-align:center;
  border:3px double currentColor;border-radius:4px;padding:7px 15px 6px;opacity:.86;
  pointer-events:none;background:rgba(248,244,233,.35)}
.stamp i{display:block;font-style:normal;font-weight:800;font-size:15px;letter-spacing:.13em}
.stamp u{display:block;text-decoration:none;font-family:var(--type);font-size:10px;
  letter-spacing:.06em;margin-top:2px;opacity:.85}
.stamp.red{color:var(--red)}.stamp.amber{color:var(--amber)}.stamp.green{color:var(--green)}

.pf{display:flex;gap:26px;flex-wrap:wrap;border-top:2px solid var(--ink);
  margin:0 0 0 34px;padding:11px 0 16px;font-size:11px;letter-spacing:.08em;
  text-transform:uppercase;color:var(--faint)}
.pf b{font-family:var(--type);font-size:14px;letter-spacing:0;text-transform:none;
  color:var(--ink);margin-left:7px}
.pf .red b{color:var(--red)}.pf .blue b{color:var(--blue)}

.letter{padding:34px 40px 30px 60px}
.typed{margin:0;font-family:var(--type);font-size:12.5px;line-height:1.62;
  white-space:pre-wrap;color:#26221c}
.lf{margin:18px 0 0;padding-top:10px;border-top:1px solid var(--rule);font-size:10px;
  letter-spacing:.16em;color:var(--faint)}
h2.band{max-width:1080px;margin:40px auto 18px;font-size:12px;letter-spacing:.2em;
  color:#9b9080;font-weight:600;border-bottom:1px solid #423a2f;padding-bottom:8px}
"""


def page(sections: str, *, title: str, lede: str, tally: str = "", caveat: str = "") -> str:
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><style>{CSS}</style></head><body>
<div class="masthead">
  <div><h1>Hakiki <em>·</em> the claim is marked before the payer sees it</h1>
  <p>{lede}</p></div>
  <div class="tally">{tally}</div>
</div>
{caveat}
{sections}
</body></html>"""


def tally_box(label: str, value: str, pen: str = "") -> str:
    return f'<div class="{pen}"><b>{e(value)}</b><span>{e(label)}</span></div>'

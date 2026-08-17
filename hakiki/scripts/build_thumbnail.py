"""Build the Devpost gallery thumbnail, 1200x675, from the engine's real output.

    python3 scripts/build_thumbnail.py      # -> site/thumbnail.html
    # then rendered to site/thumbnail.png by headless Chrome (see README)

A thumbnail is read at about 320px wide in a gallery of a hundred others, so it
carries exactly three things: the name, the one-line claim, and the single image
that says what the tool does. The stamp is that image. Everything else on the sheet
is texture and is allowed to be illegible at gallery size.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from hakiki.catalogue import kes  # noqa: E402
from hakiki.rules import Ledger, adjudicate, rule_count  # noqa: E402

import demo_desk  # noqa: E402

W, H = 1200, 675


def numbers() -> dict:
    ledger = Ledger()
    verdicts = []
    for c in demo_desk.claims():
        verdicts.append(adjudicate(c, ledger))
        ledger.add(c)
    return {
        "at_risk": sum(v.at_risk_cents for v in verdicts),
        "foregone": sum(v.foregone_cents for v in verdicts),
        "blocked": sum(1 for v in verdicts if not v.clean),
        "claims": len(verdicts),
        "conditions": rule_count(),
    }


def build() -> Path:
    n = numbers()
    html = f"""<!doctype html>
<html><head><meta charset="utf-8"><title>Hakiki thumbnail</title><style>
*{{box-sizing:border-box;margin:0}}
:root{{--desk:#17140f;--desk2:#241e16;--paper:#f8f4e9;--ink:#221f1a;--dim:#9c9284;
  --line:#3a3226;--red:#b3261e;--redl:#e4675c;--blue:#6fb7e4;--gold:#c9a227;
  --type:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  --sans:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}}
html,body{{width:{W}px;height:{H}px;overflow:hidden}}
body>*{{min-width:0}}
body{{background:radial-gradient(120% 110% at 22% -15%,var(--desk2),var(--desk) 70%);
  color:var(--paper);font-family:var(--sans);display:grid;
  grid-template-columns:1fr 540px;align-items:center;align-content:center;
  gap:44px;padding:40px 54px}}

h1{{font-size:134px;letter-spacing:-.035em;font-weight:660;line-height:.94}}
.sub{{margin-top:24px;font-size:35px;line-height:1.24;color:#ddd3c1;max-width:20ch}}
.rule{{width:100px;height:5px;background:var(--gold);margin:30px 0 26px}}
.tag{{font-size:17px;letter-spacing:.2em;text-transform:uppercase;color:var(--dim)}}
.stats{{display:flex;gap:30px;margin-top:38px;flex-wrap:nowrap}}
.stats b{{display:block;font-family:var(--type);font-size:26px;line-height:1;
  white-space:nowrap}}
.stats span{{display:block;margin-top:8px;font-size:13px;letter-spacing:.11em;
  text-transform:uppercase;color:var(--dim)}}
.stats .r b{{color:var(--redl)}}
.stats .b b{{color:var(--blue)}}

/* the sheet: texture at gallery size, detail at full size */
.sheetwrap{{position:relative;height:100%;display:flex;align-items:center}}
.sheet{{background:var(--paper);color:var(--ink);width:100%;border-radius:3px;
  padding:30px 32px 54px;transform:rotate(-1.3deg);
  box-shadow:0 30px 60px -18px rgba(0,0,0,.75),0 3px 10px rgba(0,0,0,.45)}}
.sheet:before{{content:"";position:absolute;left:44px;top:0;bottom:0;width:1px;
  background:#e7b4ad}}
.head{{font-size:12.5px;letter-spacing:.19em;text-transform:uppercase;font-weight:700;
  border-bottom:2px solid var(--ink);padding-bottom:9px}}
.row{{display:flex;justify-content:space-between;gap:16px;padding:11px 0;
  border-bottom:1px dotted #d8d0bd}}
.row i{{font-style:normal;font-size:11px;letter-spacing:.13em;text-transform:uppercase;
  color:#7d7566;flex:0 0 44%;padding-top:3px}}
.row b{{font-family:var(--type);font-size:16px;font-weight:500;text-align:right}}
.row b.bad{{color:var(--red);text-decoration:underline wavy var(--red);
  text-underline-offset:3px}}
.pin{{display:inline-flex;align-items:center;justify-content:center;width:19px;height:19px;
  border-radius:50%;background:var(--red);color:#fff;font-size:11px;font-weight:700;
  margin-left:8px;vertical-align:2px;font-family:var(--sans)}}
.stamp{{position:absolute;right:-4px;bottom:-14px;transform:rotate(-6deg);text-align:center;
  border:4px double var(--red);color:var(--red);border-radius:5px;padding:12px 24px 11px;
  background:rgba(248,244,233,.72)}}
.stamp i{{display:block;font-style:normal;font-weight:800;font-size:26px;letter-spacing:.1em;
  line-height:1}}
.stamp u{{display:block;text-decoration:none;font-family:var(--type);font-size:13.5px;
  margin-top:5px;letter-spacing:.04em}}
</style></head><body>

<div>
  <h1>Hakiki</h1>
  <p class="sub">The claim is marked before the payer sees it.</p>
  <div class="rule"></div>
  <p class="tag">Nairobi Hack Day &middot; Health</p>
  <div class="stats">
    <div><b>{n['conditions']}</b><span>conditions</span></div>
    <div class="r"><b>KES {n['at_risk'] // 100:,}</b><span>at risk</span></div>
    <div class="b"><b>KES {n['foregone'] // 100:,}</b><span>never claimed</span></div>
  </div>
</div>

<div class="sheetwrap">
  <div class="sheet">
    <p class="head">Claim for reimbursement</p>
    <div class="row"><i>Member no.</i><b>SHA-2288140</b></div>
    <div class="row"><i>Benefit package</i>
      <b class="bad">MAT-CS<span class="pin">1</span></b></div>
    <div class="row"><i>Facility level</i><b class="bad">Level 3<span class="pin">2</span></b></div>
    <div class="row"><i>Pre-authorisation</i>
      <b class="bad">(none)<span class="pin">3</span></b></div>
    <div class="row"><i>Amount claimed</i><b>KES 30,000.00</b></div>
    <div class="stamp"><i>WOULD BE REJECTED</i><u>KES 30,000.00 at risk</u></div>
  </div>
</div>

</body></html>"""

    out = Path(__file__).resolve().parents[1] / "site" / "thumbnail.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html)
    print(f"{W}x{H} thumbnail source -> {out}")
    print(f"  at risk {kes(n['at_risk'])}, never claimed {kes(n['foregone'])}, "
          f"{n['conditions']} conditions")
    return out


if __name__ == "__main__":
    build()

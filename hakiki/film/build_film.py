"""Build the explainer film as one self-contained HTML file.

    python3 film/build_film.py        # -> film/hakiki-film.html

The film is generated from the engine, not written by hand. The marks it shows are
the marks Hakiki actually produces for that claim, and the appeal letter is the
letter store.appeal_packet() actually emits. If a rule changes, the film changes.

Narration lives in film/narration.json in the two-voice format the Remotion
pipeline consumes, so the same script drives both this page and an eventual MP4.
Captions on screen are that narration, verbatim.
"""

from __future__ import annotations

import html
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
sys.path.insert(0, str(HERE.parent / "scripts"))

from hakiki import store  # noqa: E402
from hakiki.catalogue import kes  # noqa: E402
from hakiki.model import UNDERCLAIM  # noqa: E402
from hakiki.rules import Ledger, adjudicate, rule_count  # noqa: E402

import demo_desk  # noqa: E402

PEN_WORD = {"reject": "red", "return": "amber", "trim": "amber", "underclaim": "blue"}


def e(s: object) -> str:
    return html.escape(str(s))


def gather() -> dict:
    """Run the real engine over the real demo batch and keep what the film shows."""
    ledger = Ledger()
    verdicts = []
    for c in demo_desk.claims():
        verdicts.append(adjudicate(c, ledger))
        ledger.add(c)

    by_id = {v.claim.claim_id: v for v in verdicts}
    marked = by_id["KSH-26-08-0412"]          # the caesarean at a health centre
    underclaimed = by_id["KSH-26-08-0411"]    # clean, but leaving money behind

    con = store.connect()
    try:
        letter = ""
        rows = store.unexplained(con)
        if rows:
            letter = store.appeal_packet(con, rows[0]["claim_id"])
        card = store.scorecard(con)
    finally:
        con.close()

    return {
        "at_risk": sum(v.at_risk_cents for v in verdicts),
        "foregone": sum(v.foregone_cents for v in verdicts),
        "billed": sum(v.claim.amount_claimed_cents for v in verdicts),
        "claims": len(verdicts),
        "blocked": sum(1 for v in verdicts if not v.clean),
        "conditions": rule_count(),
        "marked": marked,
        "underclaimed": underclaimed,
        "letter": letter,
        "card": card,
    }


def _split_letter(text: str) -> tuple[str, str]:
    """Break the appeal at GROUNDS so it reads as two facing columns.

    A 30-line letter shrunk to fit one column of a 16:9 frame is unreadable, and an
    unreadable climax is a wasted scene.
    """
    marker = "\nGROUNDS"
    at = text.find(marker)
    return (text, "") if at == -1 else (text[:at].rstrip(), text[at:].lstrip("\n"))


def _letter_head(text: str) -> str:
    return _split_letter(text)[0]


def _letter_tail(text: str) -> str:
    return _split_letter(text)[1]


def pen(verdict, field: str) -> str:
    """The pen a field actually earned. Empty when the engine raised nothing on it."""
    pens = [PEN_WORD[f.kind] for f in verdict.sorted_findings() if f.field == field]
    return "red" if "red" in pens else (pens[0] if pens else "")


def marks_html(verdict) -> str:
    rows = []
    for n, f in enumerate(verdict.sorted_findings(), 1):
        rows.append(
            f'<li class="mk {PEN_WORD[f.kind]}"><b>{n}</b><div>'
            f'<span class="mkt">{e(f.title)}</span>'
            f'<span class="mkf">{e(f.field)}</span>'
            f'<span class="mkm">{e(f.kind.upper())} {e(kes(f.money_cents))}</span>'
            f"</div></li>"
        )
    return "".join(rows)


def scenes(d: dict, narr: dict) -> list[dict]:
    """Each scene: a stage of visual, plus the narration lines that go under it."""
    m = d["marked"]
    u = d["underclaimed"]
    und = next(f for f in u.findings if f.kind == UNDERCLAIM)
    card = d["card"]

    def cap(k: str) -> list[list[str]]:
        return narr.get(k, [])

    return [
        {"n": "1", "cls": "title", "dur": 7.5, "lines": cap("1"), "html": f"""
          <h1 class="big">Hakiki</h1>
          <p class="sub">the claim is marked before the payer sees it</p>
          <p class="tag">Nairobi Hack Day &middot; 17 August 2026 &middot; health</p>"""},

        {"n": "2", "cls": "stat", "dur": 11, "lines": cap("2"), "html": """
          <p class="lbl">Owed to county health facilities by SHA</p>
          <p class="num">KSh 26.87<span>bn</span></p>
          <p class="lbl2">as of 31 March 2026</p>
          <div class="bars">
            <div><i style="height:31%"></i><span>Dec 2025<br>8.29bn</span></div>
            <div><i style="height:100%" class="hot"></i><span>Mar 2026<br>26.87bn</span></div>
          </div>"""},

        {"n": "3", "cls": "stat", "dur": 10, "lines": cap("3"), "html": """
          <p class="lbl">Claims rejected, returned, or awaiting documents</p>
          <p class="num">1 <span>in</span> 5</p>
          <p class="lbl2">by value</p>
          <div class="dots">""" + "".join(
              f'<i class="{"hot" if i == 0 else ""}"></i>' for i in range(5)) + """</div>
          <p class="foot">Some faith-based hospitals draw 90% of income from SHA.
             Facilities have gone five months without payment.</p>"""},

        {"n": "4", "cls": "two", "dur": 13, "lines": cap("4"), "html": """
          <p class="lbl">Failure one</p>
          <h2>Claims are submitted broken.</h2>
          <ul class="plain">
            <li>a missing partograph</li>
            <li>a package that facility level cannot bill</li>
            <li>a blank practitioner number</li>
          </ul>
          <p class="foot">Discovered weeks later, when the patient is gone and the record
             can no longer be repaired.</p>"""},

        {"n": "5", "cls": "quote", "dur": 13, "lines": cap("5"), "html": """
          <p class="lbl">Failure two</p>
          <blockquote>a system that rejects claims without explanation, provides no
            mechanism for dispute resolution, and leaves facilities trapped in an
            information black hole</blockquote>
          <p class="attrib">hospital administrators, as reported</p>
          <h2 class="punch">You cannot appeal a decision that was never explained.</h2>"""},

        {"n": "6", "cls": "two", "dur": 9, "lines": cap("6"), "html": f"""
          <p class="lbl">What changes</p>
          <h2>The claim is checked before it is submitted.</h2>
          <p class="foot">{d['conditions']} conditions, run while the patient is still in
             the building. The only moment a missing pre-authorisation is a correction
             rather than an appeal.</p>"""},

        {"n": "7", "cls": "sheet", "dur": 14, "lines": cap("7"), "html": f"""
          <p class="lbl">One claim, marked</p>
          <div class="mini">
            <div class="minihead">
              <span>{e(m.claim.facility_name)} &middot; Level {m.claim.facility_level}</span>
              <span class="stampish">{e(m.decision)}</span>
            </div>
            <div class="minirow"><i>Benefit package</i>
              <b class="{pen(m, 'package')}">{e(m.claim.package)}: caesarean section</b></div>
            <div class="minirow"><i>Pre-authorisation</i>
              <b class="{pen(m, 'preauth_ref')}">(none)</b></div>
            <div class="minirow"><i>Documents attached</i>
              <b>theatre notes, discharge summary, invoice</b></div>
            <div class="minirow"><i>Amount claimed</i>
              <b>{e(kes(m.claim.amount_claimed_cents))}</b></div>
          </div>
          <ol class="marks">{marks_html(m)}</ol>"""},

        {"n": "8", "cls": "pens", "dur": 15, "lines": cap("8"), "html": """
          <p class="lbl">Three pens, not a colour ramp</p>
          <div class="pengrid">
            <div class="pen red"><b>red</b><span>the payer refuses it</span>
              <i>the money never comes</i></div>
            <div class="pen amber"><b>amber</b><span>the payer sends it back</span>
              <i>the money comes 45 days late, if at all</i></div>
            <div class="pen blue"><b>blue</b><span>you are owed more than you asked for</span>
              <i>nobody writes this one in red</i></div>
          </div>"""},

        {"n": "9", "cls": "two", "dur": 13, "lines": cap("9"), "html": f"""
          <p class="lbl">The half nobody builds</p>
          <h2 class="blue">{e(und.title)}</h2>
          <p class="foot">{e(und.detail)}</p>
          <p class="money blue">{e(kes(d['foregone']))} <span>never asked for, across
             {d['claims']} claims</span></p>
          <p class="foot">Not upcoding. The intervention is in the notes. A tool that only
             ever costs a clinician time gets switched off.</p>"""},

        {"n": "10", "cls": "two", "dur": 9, "lines": cap("10"), "html": f"""
          <p class="lbl">At submission</p>
          <h2>It writes down what it checked, and when.</h2>
          <p class="foot">{d['conditions']} conditions, the ones satisfied, the ones raised,
             and a timestamp. This is the part that matters months later.</p>"""},

        {"n": "11", "cls": "letter", "dur": 17, "lines": cap("11"), "html": f"""
          <p class="lbl">The letter the hospital could not previously write</p>
          <div class="letterwrap">
            <pre class="typed">{e(_letter_head(d['letter']))}</pre>
            <pre class="typed">{e(_letter_tail(d['letter']))}</pre>
          </div>"""},

        {"n": "12", "cls": "two", "dur": 14, "lines": cap("12"), "html": f"""
          <p class="lbl">It grades itself</p>
          <h2>Including the number that makes it look worst.</h2>
          <div class="score">
            <div><b>{card['precision']:.0%}</b><span>precision</span></div>
            <div><b>{card['recall']:.0%}</b><span>recall</span></div>
            <div class="bad"><b>{card['false_alarms']}</b><span>false alarm</span></div>
          </div>
          <p class="foot">A warning the payer then paid in full. Counted and published,
             because a compliance tool that hides its own false-alarm rate is asking a
             hospital to take its word for it. Four settled claims, so this is wiring
             shown working, not a performance claim.</p>"""},

        {"n": "13", "cls": "two", "dur": 14, "lines": cap("13"), "html": """
          <p class="lbl">Said plainly</p>
          <h2>SHA publishes no machine-readable catalogue.</h2>
          <p class="foot">So every tariff, document list and window declares its own
             grounding, and it renders on the mark:</p>
          <ul class="ground">
            <li><b>REPORTED</b> the category is documented in public reporting</li>
            <li><b>MECHANISM</b> how SHA is publicly described to work</li>
            <li><b>ILLUSTRATIVE</b> a placeholder of the right order of magnitude,
              not SHA's published figure</li>
          </ul>
          <p class="foot">The engine is the contribution, not the numbers.</p>"""},

        {"n": "14", "cls": "title", "dur": 11, "lines": cap("14"), "html": f"""
          <div class="closing">
            <div><b>{d['conditions']}</b><span>conditions</span></div>
            <div><b>1</b><span>swappable rule file</span></div>
            <div><b>0</b><span>dependencies</span></div>
            <div><b>35</b><span>tests</span></div>
          </div>
          <h1 class="big small">Hakiki</h1>
          <p class="sub">the claim is marked before the payer sees it</p>"""},
    ]


CSS = r"""
*{box-sizing:border-box}
:root{
  --desk:#17140f; --desk2:#221d16; --paper:#f8f4e9; --ink:#221f1a; --dim:#9c9284;
  --line:#3a3226; --red:#e4675c; --amber:#d9a13c; --blue:#6fb7e4; --green:#5fc48d;
  --gold:#c9a227;
  --type:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;
  --sans:ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
}
html,body{margin:0;height:100%;background:var(--desk);color:var(--paper);font-family:var(--sans)}
body{display:flex;align-items:center;justify-content:center;padding:18px}
.film{width:min(1180px,100%);aspect-ratio:16/9;position:relative;border:1px solid var(--line);
  border-radius:6px;overflow:hidden;background:
  radial-gradient(130% 100% at 50% -20%,var(--desk2),var(--desk) 72%)}
@media (max-aspect-ratio:1/1){.film{aspect-ratio:3/4}}

.scene{position:absolute;inset:0;padding:46px 54px 128px;opacity:0;
  transition:opacity .22s ease;pointer-events:none;overflow:hidden;
  display:flex;flex-direction:column;justify-content:center}
/* The incoming scene waits for the outgoing one to clear. Two different layouts
   dissolving through each other reads as a mistake, not as a transition. */
.scene.on{opacity:1;pointer-events:auto;transition:opacity .34s ease .2s}
.scene.title{align-items:center;text-align:center}

.lbl{margin:0 0 10px;font-size:11px;letter-spacing:.2em;text-transform:uppercase;
  color:var(--gold)}
.lbl2{margin:6px 0 0;font-size:12.5px;color:var(--dim);letter-spacing:.05em}
h1.big{margin:0;font-size:clamp(44px,7vw,86px);letter-spacing:-.03em;font-weight:660;
  line-height:1}
h1.big.small{font-size:clamp(32px,4.6vw,54px);margin-top:22px}
.sub{margin:12px 0 0;font-size:clamp(14px,1.7vw,20px);color:#cfc5b4}
.tag{margin:20px 0 0;font-size:11.5px;letter-spacing:.16em;text-transform:uppercase;
  color:var(--dim)}
h2{margin:0 0 14px;font-size:clamp(20px,2.7vw,33px);letter-spacing:-.015em;font-weight:600;
  line-height:1.18;max-width:26ch}
h2.punch{color:var(--red);margin-top:20px;max-width:30ch}
h2.blue{color:var(--blue)}
.foot{margin:12px 0 0;color:#b6ac9c;font-size:clamp(12.5px,1.4vw,15px);max-width:62ch;
  line-height:1.5}
.num{margin:2px 0 0;font-family:var(--type);font-size:clamp(52px,9vw,112px);line-height:.95;
  letter-spacing:-.03em}
.num span{font-size:.4em;color:var(--dim);letter-spacing:0}
.money{margin:16px 0 0;font-family:var(--type);font-size:clamp(26px,4vw,46px)}
.money span{display:block;font-family:var(--sans);font-size:13px;color:var(--dim);
  margin-top:6px;letter-spacing:.04em}
.red{color:var(--red)}.amber{color:var(--amber)}.blue{color:var(--blue)}

.bars{display:flex;gap:26px;align-items:flex-end;height:130px;margin-top:26px}
.bars div{display:flex;flex-direction:column;justify-content:flex-end;height:100%;width:96px}
.bars i{display:block;background:#4a4030;border-radius:2px 2px 0 0;
  animation:grow .9s cubic-bezier(.2,.8,.2,1) both}
.bars i.hot{background:linear-gradient(180deg,var(--red),#8e3a32)}
.bars span{font-size:11px;color:var(--dim);margin-top:8px;line-height:1.3}
@keyframes grow{from{height:0 !important}}

.dots{display:flex;gap:10px;margin-top:22px}
.dots i{width:34px;height:34px;border-radius:50%;border:1px solid var(--line);
  background:#2b2419}
.dots i.hot{background:var(--red);border-color:var(--red)}

ul.plain{margin:0;padding:0;list-style:none}
ul.plain li{padding:7px 0 7px 18px;border-bottom:1px dotted var(--line);position:relative;
  font-family:var(--type);font-size:clamp(12px,1.4vw,15px);color:#ddd4c4}
ul.plain li:before{content:"";position:absolute;left:0;top:16px;width:7px;height:1px;
  background:var(--red)}

blockquote{margin:0;font-size:clamp(17px,2.3vw,27px);line-height:1.34;font-style:italic;
  color:#e8e0d0;border-left:3px solid var(--gold);padding-left:20px;max-width:40ch}
.attrib{margin:10px 0 0 23px;font-size:11.5px;letter-spacing:.13em;text-transform:uppercase;
  color:var(--dim)}

/* the miniature marked form */
.mini{background:var(--paper);color:var(--ink);border-radius:3px;padding:14px 16px;
  max-width:560px;box-shadow:0 14px 30px -10px rgba(0,0,0,.6)}
.minihead{display:flex;justify-content:space-between;gap:12px;align-items:center;
  border-bottom:2px solid var(--ink);padding-bottom:7px;font-size:11px;letter-spacing:.04em}
.stampish{border:2px double #b3261e;color:#b3261e;font-weight:800;font-size:10px;
  letter-spacing:.12em;padding:3px 8px;transform:rotate(-4deg);white-space:nowrap}
.minirow{display:flex;justify-content:space-between;gap:14px;padding:6px 0;
  border-bottom:1px dotted #d8d0bd;font-size:12px}
.minirow i{font-style:normal;font-size:9.5px;letter-spacing:.12em;text-transform:uppercase;
  color:#7d7566;flex:0 0 42%}
.minirow b{font-family:var(--type);font-size:11.5px;font-weight:500;text-align:right}
.minirow b.red{color:#b3261e;text-decoration:underline wavy #b3261e;text-underline-offset:2px}
.minirow b.amber{color:#9a6207;text-decoration:underline wavy #9a6207;text-underline-offset:2px}

ol.marks{list-style:none;margin:16px 0 0;padding:0;display:grid;
  grid-template-columns:repeat(auto-fit,minmax(232px,1fr));gap:7px 16px}
.mk{display:flex;gap:8px;align-items:flex-start}
.mk>b{flex:0 0 16px;height:16px;border-radius:50%;font-size:9.5px;color:#12100c;
  display:flex;align-items:center;justify-content:center;margin-top:2px;font-weight:700}
.mk.red>b{background:var(--red)}.mk.amber>b{background:var(--amber)}
.mk.blue>b{background:var(--blue)}
.mk div{min-width:0;display:flex;flex-direction:column}
.mkt{font-size:12px;line-height:1.28;color:#e8e0d0}
.mkf{font-family:var(--type);font-size:9.5px;color:var(--dim);margin-top:2px}
.mkm{font-family:var(--type);font-size:9.5px;color:var(--gold);margin-top:1px}

.pengrid{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin-top:8px}
@media (max-width:720px){.pengrid{grid-template-columns:1fr}}
.pen{border:1px solid var(--line);border-top-width:4px;border-radius:3px;padding:15px 16px;
  background:#221d16}
.pen.red{border-top-color:var(--red)}.pen.amber{border-top-color:var(--amber)}
.pen.blue{border-top-color:var(--blue)}
.pen b{display:block;font-family:var(--type);font-size:15px;letter-spacing:.08em}
.pen.red b{color:var(--red)}.pen.amber b{color:var(--amber)}.pen.blue b{color:var(--blue)}
.pen span{display:block;margin-top:9px;font-size:13.5px;color:#e0d7c7;line-height:1.35}
.pen i{display:block;margin-top:8px;font-style:normal;font-size:12px;color:var(--dim);
  line-height:1.4}

.letterwrap{display:grid;grid-template-columns:1fr 1fr;gap:14px;align-items:start;
  min-height:0}
@media (max-width:760px){.letterwrap{grid-template-columns:1fr}
  .letterwrap pre:last-child{display:none}}
.typed{margin:0;background:var(--paper);color:#26221c;font-family:var(--type);
  font-size:clamp(9px,1.02vw,12px);line-height:1.52;padding:16px 18px;border-radius:3px;
  white-space:pre-wrap;overflow:hidden;
  box-shadow:0 14px 30px -10px rgba(0,0,0,.6)}

.score{display:flex;gap:14px;margin:6px 0 4px;flex-wrap:wrap}
.score div{border:1px solid var(--line);border-radius:3px;padding:12px 18px;min-width:104px;
  background:#221d16}
.score b{display:block;font-family:var(--type);font-size:28px}
.score span{font-size:10.5px;letter-spacing:.13em;text-transform:uppercase;color:var(--dim)}
.score .bad b{color:var(--red)}

ul.ground{list-style:none;margin:10px 0 0;padding:0}
ul.ground li{padding:6px 0;border-bottom:1px dotted var(--line);font-size:13px;color:#c8bfae}
ul.ground b{font-family:var(--type);font-size:10.5px;letter-spacing:.11em;color:var(--gold);
  margin-right:9px}

.closing{display:flex;gap:16px;flex-wrap:wrap;justify-content:center}
.closing div{border:1px solid var(--line);border-radius:3px;padding:13px 20px;min-width:112px;
  background:#221d16}
.closing b{display:block;font-family:var(--type);font-size:30px}
.closing span{font-size:10px;letter-spacing:.13em;text-transform:uppercase;color:var(--dim)}

/* captions and transport */
.cap{position:absolute;left:0;right:0;bottom:44px;padding:0 54px;pointer-events:none}
.capline{display:flex;gap:11px;align-items:baseline;margin-top:5px;opacity:0;
  transition:opacity .3s}
.capline.on{opacity:1}
.capline em{flex:0 0 auto;font-style:normal;font-family:var(--type);font-size:9.5px;
  letter-spacing:.14em;padding:2px 6px;border-radius:2px;margin-top:2px}
.capline.a em{background:#3a3226;color:var(--gold)}
.capline.b em{background:#243038;color:var(--blue)}
.capline span{font-size:clamp(12.5px,1.5vw,16px);line-height:1.4;color:#efe7d8}

.transport{position:absolute;left:0;right:0;bottom:0;height:38px;display:flex;
  align-items:center;gap:12px;padding:0 20px;background:rgba(12,10,8,.72);
  border-top:1px solid var(--line);font-size:11px;color:var(--dim)}
.transport button{background:none;border:1px solid var(--line);color:var(--paper);
  border-radius:3px;width:26px;height:22px;cursor:pointer;font-size:11px;line-height:1}
.transport button:hover{border-color:var(--dim)}
.track{flex:1;display:flex;gap:3px}
.track i{flex:1;height:3px;background:#3a3226;border-radius:2px;cursor:pointer;
  position:relative;overflow:hidden}
.track i b{position:absolute;inset:0;width:0;background:var(--gold);display:block}
.track i.done b{width:100%}
.clock{font-family:var(--type);font-size:10.5px;letter-spacing:.04em}
.hint{position:absolute;top:12px;right:16px;font-size:10px;letter-spacing:.12em;
  text-transform:uppercase;color:#5f584c}
"""

JS = r"""
const SCENES = __SCENES__;
const stage = document.getElementById('stage');
const capBox = document.getElementById('cap');
const track = document.getElementById('track');
const clock = document.getElementById('clock');
const playBtn = document.getElementById('play');

let i = 0, playing = true, t0 = 0, raf = null;
const total = SCENES.reduce((s, x) => s + x.dur, 0);

SCENES.forEach((s, n) => {
  const seg = document.createElement('i');
  seg.innerHTML = '<b></b>';
  seg.onclick = () => go(n);
  track.appendChild(seg);
});
const segs = [...track.children];

function fmt(sec){
  const m = Math.floor(sec / 60), s = Math.floor(sec % 60);
  return m + ':' + String(s).padStart(2, '0');
}

function paintCaptions(elapsed){
  const lines = SCENES[i].lines || [];
  if (!lines.length) { capBox.innerHTML = ''; return; }
  // Spread the lines evenly across the scene, and hold each once it has appeared.
  const per = SCENES[i].dur / lines.length;
  const shown = Math.min(lines.length, Math.floor(elapsed / per) + 1);
  if (capBox.dataset.scene !== String(i)) {
    capBox.dataset.scene = String(i);
    capBox.innerHTML = lines.map(([v, text]) =>
      `<p class="capline ${v}"><em>${v.toUpperCase()}</em><span>${text}</span></p>`).join('');
  }
  [...capBox.children].forEach((el, n) => el.classList.toggle('on', n < shown));
}

function go(n){
  i = (n + SCENES.length) % SCENES.length;
  [...stage.children].forEach((el, k) => el.classList.toggle('on', k === i));
  segs.forEach((s, k) => { s.classList.toggle('done', k < i); s.firstChild.style.width = k < i ? '100%' : '0'; });
  capBox.dataset.scene = '';
  t0 = performance.now();
  paintCaptions(0);
  // Restart any entrance animations inside the scene that is now visible.
  stage.children[i].querySelectorAll('.bars i').forEach(b => {
    const h = b.style.height; b.style.animation = 'none'; void b.offsetHeight;
    b.style.animation = ''; b.style.height = h;
  });
}

function tick(now){
  const el = (now - t0) / 1000;
  const dur = SCENES[i].dur;
  segs[i].firstChild.style.width = Math.min(100, (el / dur) * 100) + '%';
  const before = SCENES.slice(0, i).reduce((s, x) => s + x.dur, 0);
  clock.textContent = fmt(Math.min(total, before + el)) + ' / ' + fmt(total);
  paintCaptions(el);
  if (el >= dur) {
    if (i === SCENES.length - 1) { pause(); }
    else { go(i + 1); }
  }
  if (playing) raf = requestAnimationFrame(tick);
}

function play(){ playing = true; playBtn.textContent = '❙❙'; t0 = performance.now() - 0;
  cancelAnimationFrame(raf); raf = requestAnimationFrame(tick); }
function pause(){ playing = false; playBtn.textContent = '▶'; cancelAnimationFrame(raf); }

playBtn.onclick = () => playing ? pause() : play();
document.getElementById('prev').onclick = () => { go(i - 1); if (playing) play(); };
document.getElementById('next').onclick = () => { go(i + 1); if (playing) play(); };
addEventListener('keydown', ev => {
  if (ev.code === 'Space') { ev.preventDefault(); playing ? pause() : play(); }
  if (ev.code === 'ArrowRight') { go(i + 1); if (playing) play(); }
  if (ev.code === 'ArrowLeft') { go(i - 1); if (playing) play(); }
});

go(0); play();
"""


def build() -> Path:
    narr = json.loads((HERE / "narration.json").read_text())
    data = gather()
    sc = scenes(data, narr)

    stage = "".join(f'<section class="scene {s["cls"]}">{s["html"]}</section>' for s in sc)
    meta = json.dumps([{"dur": s["dur"], "lines": s["lines"]} for s in sc])
    runtime = sum(s["dur"] for s in sc)

    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Hakiki: the film</title><style>{CSS}</style></head><body>
<div class="film">
  <div id="stage">{stage}</div>
  <p class="hint">space plays &middot; arrows seek</p>
  <div class="cap" id="cap"></div>
  <div class="transport">
    <button id="prev">◀</button><button id="play">❙❙</button><button id="next">▶</button>
    <span class="track" id="track"></span>
    <span class="clock" id="clock">0:00</span>
  </div>
</div>
<script>{JS.replace("__SCENES__", meta)}</script>
</body></html>"""

    out = HERE / "hakiki-film.html"
    out.write_text(page)
    print(f"{len(sc)} scenes, {runtime:.0f}s runtime, {len(page):,} bytes")
    print(f"  at risk {kes(data['at_risk'])}   left behind {kes(data['foregone'])}")
    print(f"  appeal letter: {len(data['letter'].splitlines())} lines, pulled from the engine")
    print(f"wrote {out}")
    return out


if __name__ == "__main__":
    build()

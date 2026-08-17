"""The committee's desk — one self-contained page, no build step, no CDN.

Left: a feature phone that really dials the USSD endpoint (POST /ussd, the same
route a live Africa's Talking short code would hit). Right: the book, every row
tagged with whether the receipt in the farmer's pocket still agrees with it.

The three demo buttons let a sceptic break the ledger themselves. That is the
point of the page: nobody believes a tamper-evident claim they did not test.
"""

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Risiti — the co-op desk</title>
<style>
:root{
  --bg:#f6f4ef; --panel:#fffdf9; --ink:#1a1815; --dim:#6d675d; --line:#e0dad0;
  --ok:#1f7a4c; --bad:#b3261e; --warn:#8a5a00; --accent:#0f5c8c;
  --mono:ui-monospace,SFMono-Regular,Menlo,monospace;
}
@media (prefers-color-scheme:dark){:root{
  --bg:#15140f; --panel:#1d1c17; --ink:#eeeae2; --dim:#9a938a; --line:#332f28;
  --ok:#5fd39b; --bad:#ff8a80; --warn:#e0b050; --accent:#7ec8f0;}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
  font:15px/1.5 ui-sans-serif,system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{padding:22px 24px 14px;border-bottom:1px solid var(--line)}
h1{margin:0;font-size:22px;letter-spacing:-.01em}
h1 small{font-weight:400;color:var(--dim);font-size:14px;letter-spacing:0}
.sub{color:var(--dim);font-size:13.5px;margin-top:5px;max-width:76ch}
.wrap{display:grid;grid-template-columns:340px 1fr;gap:22px;padding:22px 24px 40px;
  align-items:start}
@media (max-width:860px){.wrap{grid-template-columns:1fr}}
.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:16px}
.card h2{margin:0 0 4px;font-size:12px;text-transform:uppercase;letter-spacing:.09em;
  color:var(--dim);font-weight:600}
.note{color:var(--dim);font-size:12.5px;margin:0 0 12px}

/* audit banner */
#banner{margin:0 24px;border-radius:12px;padding:13px 16px;border:1px solid var(--line);
  display:flex;gap:14px;align-items:baseline;flex-wrap:wrap;font-size:14px}
#banner.good{border-color:var(--ok);background:color-mix(in srgb,var(--ok) 9%,transparent)}
#banner.bad{border-color:var(--bad);background:color-mix(in srgb,var(--bad) 10%,transparent)}
#banner b{font-size:15px}
#banner span{color:var(--dim);font-size:13px}
code,.mono{font-family:var(--mono)}

/* phone */
.phone{background:#26241e;border-radius:22px;padding:14px;border:1px solid #3a362e;
  box-shadow:0 10px 26px rgba(0,0,0,.22)}
.screen{background:#c8d6a8;color:#1b2410;font-family:var(--mono);font-size:12.5px;
  line-height:1.42;border-radius:5px;padding:11px;min-height:172px;white-space:pre-wrap;
  word-break:break-word;box-shadow:inset 0 1px 6px rgba(0,0,0,.28)}
.screen.err{background:#e6b8ac}
.keys{display:grid;grid-template-columns:repeat(3,1fr);gap:7px;margin-top:11px}
.keys button{background:#3b372f;color:#f0ece3;border:1px solid #4c4740;border-radius:7px;
  padding:9px 0;font-family:var(--mono);font-size:14px;cursor:pointer}
.keys button:hover{background:#4a453c}
.keys button.wide{grid-column:span 3;font-family:inherit;font-size:12.5px}
select,input{width:100%;padding:8px 9px;border-radius:8px;border:1px solid var(--line);
  background:var(--bg);color:var(--ink);font:inherit;font-size:13px;margin-bottom:9px}
.entered{font-family:var(--mono);font-size:12px;color:var(--dim);margin:8px 0 0;
  min-height:16px;word-break:break-all}

/* table */
table{width:100%;border-collapse:collapse;font-size:13.5px}
th{text-align:left;font-weight:600;color:var(--dim);font-size:11px;text-transform:uppercase;
  letter-spacing:.07em;padding:0 8px 7px;border-bottom:1px solid var(--line)}
td{padding:7px 8px;border-bottom:1px solid var(--line)}
tbody tr:last-child td{border-bottom:0}
td.num{text-align:right;font-family:var(--mono);font-size:12.5px;white-space:nowrap}
.tag{font-family:var(--mono);font-size:11px;padding:2px 6px;border-radius:5px;
  border:1px solid var(--line);color:var(--dim)}
.tag.ok{color:var(--ok);border-color:color-mix(in srgb,var(--ok) 45%,transparent)}
.tag.bad{color:var(--bad);border-color:color-mix(in srgb,var(--bad) 50%,transparent);
  background:color-mix(in srgb,var(--bad) 10%,transparent);font-weight:600}
tr.alt td{background:color-mix(in srgb,var(--bad) 7%,transparent)}
.row2{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:16px}
.stat{flex:1 1 130px;background:var(--panel);border:1px solid var(--line);border-radius:10px;
  padding:11px 13px}
.stat b{display:block;font-size:17px;font-family:var(--mono)}
.stat span{color:var(--dim);font-size:11.5px;text-transform:uppercase;letter-spacing:.06em}
.danger{display:flex;gap:8px;flex-wrap:wrap;margin-top:6px}
.danger button{border:1px solid var(--line);background:var(--bg);color:var(--ink);
  border-radius:8px;padding:7px 11px;font:inherit;font-size:12.5px;cursor:pointer}
.danger button:hover{border-color:var(--dim)}
.danger button.red{color:var(--bad);border-color:color-mix(in srgb,var(--bad) 40%,transparent)}
.dispute{font-size:13px;color:var(--bad);margin-top:9px;font-family:var(--mono)}
footer{color:var(--dim);font-size:12.5px;padding:0 24px 30px;max-width:80ch}
</style></head><body>

<header>
  <h1>Risiti <small>— the book, spread across the handsets of the people it is about</small></h1>
  <p class="sub">A collection centre in the Nairobi milkshed. Every delivery mints an SMS
  receipt to the farmer at the moment of weighing, so the month-end payout is the sum of
  receipts she already holds. Dial the phone. Then try to cheat it.</p>
</header>

<div id="banner">loading…</div>

<div class="wrap">
  <div>
    <div class="card">
      <h2>Feature phone</h2>
      <p class="note">Really posts to <code>/ussd</code> — the Africa's Talking contract.</p>
      <select id="who"></select>
      <div class="phone">
        <div class="screen" id="screen">Pick a number, then press DIAL *384*7#</div>
        <div class="keys">
          <button data-k="1">1</button><button data-k="2">2</button><button data-k="3">3</button>
          <button data-k="4">4</button><button data-k="5">5</button><button data-k="6">6</button>
          <button data-k="7">7</button><button data-k="8">8</button><button data-k="9">9</button>
          <button data-k="." >.</button><button data-k="0">0</button>
          <button id="back">⌫</button>
          <button class="wide" id="send">SEND</button>
          <button class="wide" id="dial">DIAL *384*7#</button>
        </div>
        <p class="entered" id="entered"></p>
      </div>
    </div>
    <div class="card" style="margin-top:16px">
      <h2>Break it yourself</h2>
      <p class="note">Nobody believes a tamper-evident claim they did not test.</p>
      <div class="danger">
        <button class="red" data-do="skim">Clerk skims 1.5 from F-0142 ×10</button>
        <button class="red" data-do="rechain">Re-link every hash</button>
        <button data-do="reset">Reseed clean</button>
      </div>
      <div id="dispute"></div>
    </div>
  </div>

  <div>
    <div class="row2" id="stats"></div>
    <div class="card">
      <h2>The book — last 40 entries</h2>
      <p class="note">Receipt column is checked against what was sent to the handset,
      not against the book's own hash.</p>
      <table><thead><tr><th>#</th><th>Day</th><th>Farmer</th><th class="num">Qty</th>
      <th class="num">KES</th><th>Receipt</th></tr></thead><tbody id="rows"></tbody></table>
    </div>
  </div>
</div>

<footer>Chain head is a convenience, not the guarantee: whoever can edit a row can re-link
every row after it. Press “Re-link every hash” and watch the chain go clean while 120
farmers' receipts stay broken. The receipts are the audit.</footer>

<script>
let text = "", phone = "";

const el = id => document.getElementById(id);
const esc = s => String(s ?? "").replace(/[&<>]/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;"}[c]));

async function load(){
  const s = await (await fetch("/api/state")).json();
  const a = s.audit;

  el("banner").className = a.clean ? "good" : "bad";
  el("banner").innerHTML =
    "<b>" + (a.clean ? "Book clean" : "DISPUTE OPEN") + "</b>" +
    "<span>chain " + (a.chain_intact ? "intact" : a.breaks + " entries rewritten") + "</span>" +
    "<span>head <code>" + esc(a.head) + "</code></span>" +
    "<span>" + (a.receipts_checked - a.receipts_failing) + "/" + a.receipts_checked +
    " farmer receipts verify</span>" +
    (a.receipts_failing ? "<span><b>" + a.receipts_failing +
      " receipts no longer match the book</b></span>" : "");

  el("stats").innerHTML = s.coops.map(c =>
    '<div class="stat"><span>' + esc(c.name) + '</span><b>' + esc(c.qty) + " " + esc(c.unit) +
    '</b><span>' + c.deliveries + " deliveries · KES " + esc(c.price) + "/" + esc(c.unit) +
    "</span></div>").join("") +
    '<div class="stat"><span>Entries</span><b>' + a.entries +
    '</b><span>receipts ' + a.receipts_checked + "</span></div>";

  el("rows").innerHTML = s.entries.map(e =>
    '<tr class="' + (e.ok ? "" : "alt") + '"><td class="num">' + e.seq + "</td><td>" +
    esc(e.day) + "</td><td>" + esc(e.name) + " <span class=tag>" + esc(e.farmer_id) +
    "</span></td><td class=num>" + esc(e.qty) + " " + esc(e.unit) + "</td><td class=num>" +
    esc(e.amount) + '</td><td><span class="tag ' + (e.ok ? "ok" : "bad") + '">' +
    esc(e.code || "—") + (e.ok ? "" : " ALTERED") + "</span></td></tr>").join("");

  const d = Object.entries(s.disputes);
  el("dispute").innerHTML = d.length ? d.map(([fid, v]) =>
    '<div class="dispute">' + esc(fid) + " holds KES " + esc(v.held) + ", book says KES " +
    esc(v.book) + " — short KES " + esc(v.short) + "</div>").join("") : "";

  if (!el("who").options.length){
    el("who").innerHTML = s.identities.map(i =>
      '<option value="' + i.phone + '">' + esc(i.label) + " · " + esc(i.phone) +
      "</option>").join("");
  }
}

async function ussd(t){
  phone = el("who").value;
  const body = new URLSearchParams({sessionId:"demo-1", serviceCode:"*384*7#",
                                    phoneNumber:phone, text:t});
  const r = await fetch("/ussd", {method:"POST", body,
    headers:{"Content-Type":"application/x-www-form-urlencoded"}});
  const out = await r.text();
  const ended = out.startsWith("END");
  const shown = out.replace(/^(CON|END) /, "");
  el("screen").textContent = shown + (ended ? "\n\n— call ended —" : "\n\n> ");
  el("screen").className = "screen" + (/MISMATCH|CHANGED|PROBLEM|not in the book/.test(shown)
                                        ? " err" : "");
  if (ended){ text = ""; } // next SEND starts a new session
  el("entered").textContent = text ? "*384*7*" + text + "#" : "";
  load();
}

el("dial").onclick = () => { text = ""; ussd(""); };
el("send").onclick = () => ussd(text);
el("back").onclick = () => { text = text.slice(0, -1); el("entered").textContent = text; };
document.querySelectorAll(".keys button[data-k]").forEach(b => b.onclick = () => {
  text = text ? text + b.dataset.k : b.dataset.k;
  el("entered").textContent = "*384*7*" + text + "#";
});
document.querySelectorAll("[data-do]").forEach(b => b.onclick = async () => {
  b.disabled = true;
  await fetch("/api/demo/" + b.dataset.do, {method:"POST"});
  b.disabled = false;
  load();
});
el("who").onchange = () => { text = ""; el("entered").textContent = "";
  el("screen").className = "screen";
  el("screen").textContent = "Press DIAL *384*7#"; };

load();
</script></body></html>
"""

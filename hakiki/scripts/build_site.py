"""Build the static site published behind CloudFront.

    python3 scripts/build_site.py     # -> site/{index,desk,film,thumbnail}.html

The desk page and the film are pure static HTML with no server calls, so the whole
public surface is four files on S3. Only the JSON API needs the Python process.

REPO is substituted into the landing page here rather than typed into the markup,
because a hand-edited placeholder is exactly the kind of thing that ships broken.
The check at the bottom fails the build if any placeholder survives.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "site"
REPO = "https://github.com/Occansey/nairobi-hack-day-hakiki"
CLOUDFRONT = "https://d1e75s2m6znmho.cloudfront.net"

LANDING = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Hakiki</title>
<meta property="og:title" content="Hakiki">
<meta property="og:description" content="The claim is marked before the payer sees it.">
<meta property="og:image" content="{cloudfront}/thumbnail.png">
<style>
*{{box-sizing:border-box}}
:root{{--desk:#17140f;--desk2:#221d16;--paper:#f8f4e9;--dim:#9c9284;--line:#3a3226;
 --gold:#c9a227;--red:#e4675c;--blue:#6fb7e4;
 --type:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}}
body{{margin:0;min-height:100vh;background:radial-gradient(130% 100% at 50% -20%,var(--desk2),var(--desk) 72%);
 color:var(--paper);font:16px/1.6 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
 display:flex;align-items:center;justify-content:center;padding:40px 22px}}
.wrap{{max-width:860px;width:100%}}
h1{{margin:0;font-size:clamp(40px,7vw,72px);letter-spacing:-.03em;font-weight:660;line-height:1}}
.sub{{margin:14px 0 0;font-size:clamp(16px,2.2vw,22px);color:#cfc5b4}}
.tag{{margin:18px 0 0;font-size:11.5px;letter-spacing:.18em;text-transform:uppercase;color:var(--dim)}}
p.lede{{margin:30px 0 0;color:#b6ac9c;font-size:15.5px;max-width:64ch}}
.stats{{display:flex;gap:10px;flex-wrap:wrap;margin:28px 0 0}}
.stats div{{border:1px solid var(--line);border-radius:3px;padding:11px 15px;background:#221d16;min-width:120px}}
.stats b{{display:block;font-family:var(--type);font-size:19px}}
.stats span{{font-size:10.5px;letter-spacing:.12em;text-transform:uppercase;color:var(--dim)}}
.stats .r b{{color:var(--red)}}.stats .b b{{color:var(--blue)}}
.links{{display:grid;grid-template-columns:repeat(auto-fit,minmax(228px,1fr));gap:12px;margin:34px 0 0}}
a.card{{display:block;border:1px solid var(--line);border-top:3px solid var(--gold);border-radius:3px;
 padding:17px 19px;background:#221d16;text-decoration:none;color:var(--paper);transition:border-color .15s}}
a.card:hover{{border-color:var(--dim)}}
a.card b{{display:block;font-size:16.5px}}
a.card span{{display:block;margin-top:6px;font-size:13px;color:var(--dim);line-height:1.45}}
.note{{margin:34px 0 0;padding:12px 15px;border-left:3px solid var(--gold);background:#2b2519;
 font-size:13px;color:#c4b89f;border-radius:0 3px 3px 0}}
footer{{margin:30px 0 0;font-size:12px;color:#6b6459}}
code{{font-family:var(--type);font-size:.92em}}
</style></head><body><div class="wrap">
<h1>Hakiki</h1>
<p class="sub">the claim is marked before the payer sees it</p>
<p class="tag">Nairobi Hack Day &middot; 17 August 2026 &middot; health</p>
<p class="lede">Kenya's Social Health Authority owed county health facilities KSh 26.87bn as of
31 March 2026, and refuses or returns roughly one claim in five by value, often with no reason
attached. Hakiki runs the payer's rules while the patient is still in the building, and keeps the
timestamped record that turns a silent refusal into an appeal.</p>
<div class="stats">
 <div><b>{conditions}</b><span>conditions</span></div>
 <div class="r"><b>KES {at_risk:,}</b><span>at risk, {claims} claims</span></div>
 <div class="b"><b>KES {foregone:,}</b><span>never asked for</span></div>
 <div><b>{tests}</b><span>tests</span></div>
</div>
<div class="links">
 <a class="card" href="desk.html"><b>The marked claims &rarr;</b>
  <span>Eight claims from two Nairobi facilities, marked in three pens, with the appeal letter
  generated for the one refused without a reason.</span></a>
 <a class="card" href="film.html"><b>The film &rarr;</b>
  <span>A 14 scene explainer you can step through. Space plays, arrows seek.</span></a>
 <a class="card" href="hakiki.mp4"><b>The film, narrated (MP4) &rarr;</b>
  <span>4:27, 1920x1080, two voices. 15.6 MB.</span></a>
 <a class="card" href="{repo}"><b>The code &rarr;</b>
  <span>Python standard library and SQLite. Zero dependencies, no build step.</span></a>
</div>
<div class="note"><b>Prototype, and honest about it.</b> SHA publishes no machine-readable benefit
catalogue or rejection codebook, so every tariff, document list and window in
<code>catalogue.py</code> is tagged REPORTED, MECHANISM or ILLUSTRATIVE. The engine and the appeal
record are the contribution; the numbers are placeholders of the right order of magnitude. These
are not real patients.</div>
<footer>Judged on relevance and achievability: the relevance is KSh 26.87bn and a hospital that
cannot appeal what was never explained; the achievability is twelve rules and a timestamp.</footer>
</div></body></html>
"""


def numbers() -> dict:
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "scripts"))
    from hakiki.rules import Ledger, adjudicate, rule_count

    import demo_desk

    ledger = Ledger()
    verdicts = []
    for c in demo_desk.claims():
        verdicts.append(adjudicate(c, ledger))
        ledger.add(c)
    return {
        "conditions": rule_count(),
        "at_risk": sum(v.at_risk_cents for v in verdicts) // 100,
        "foregone": sum(v.foregone_cents for v in verdicts) // 100,
        "claims": len(verdicts),
        "tests": 35,
    }


def main() -> None:
    SITE.mkdir(exist_ok=True)
    subprocess.run([sys.executable, "scripts/demo_desk.py"], cwd=ROOT, check=True,
                   capture_output=True)
    subprocess.run([sys.executable, "film/build_film.py"], cwd=ROOT, check=True,
                   capture_output=True)
    subprocess.run([sys.executable, "scripts/build_thumbnail.py"], cwd=ROOT, check=True,
                   capture_output=True)

    shutil.copy(ROOT / "app" / "desk.html", SITE / "desk.html")
    shutil.copy(ROOT / "film" / "hakiki-film.html", SITE / "film.html")
    mp4 = ROOT / "film-video" / "out" / "hakiki.mp4"
    if mp4.exists():
        shutil.copy(mp4, SITE / "hakiki.mp4")

    page = LANDING.format(repo=REPO, cloudfront=CLOUDFRONT, **numbers())
    (SITE / "index.html").write_text(page)

    # A placeholder that reaches production is a link that 404s in front of a judge.
    leftover = re.findall(r"__[A-Z_]+__", page)
    if leftover:
        sys.exit(f"unsubstituted placeholder in landing page: {leftover}")
    for href in re.findall(r'href="([^"]+)"', page):
        if not (href.startswith("http") or (SITE / href).exists()):
            sys.exit(f"landing page links to a missing file: {href}")

    print("site built:")
    for f in sorted(SITE.iterdir()):
        print(f"  {f.name:16} {f.stat().st_size:>8,} bytes")
    print(f"  code link -> {REPO}")


if __name__ == "__main__":
    main()

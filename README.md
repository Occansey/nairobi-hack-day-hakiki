# Nairobi Hack Day — 17 August 2026

Two prototypes, same discipline: Python stdlib only, SQLite, no build step, no dependency a
Kenyan facility or co-op office would have to install. Each is judged on the hackathon's own
two criteria — **relevance** and **achievability** — and each states plainly what it does not
claim.

## [`hakiki/`](hakiki) — the claim is marked before the payer sees it · **health**

SHA owed county facilities **KSh 26.87bn as of 31 March 2026** and refuses or returns roughly
**one claim in five by value**, often with no reason attached. Hakiki runs the payer's rules
while the patient is still in the building, and keeps the timestamped record that turns a
silent refusal into an appeal. It also flags what the facility is **owed and did not ask for**.

The surface is a claim form marked in three pens with a rubber stamp — not a dashboard.

```bash
cd hakiki && python3 scripts/demo_desk.py && python3 -m unittest discover tests
```

## [`risiti/`](risiti) — the book, spread across the farmers' handsets · **agriculture + fintech**

A smallholder in Kiambu delivers milk against a clerk's paper book and is paid from a record
she holds no copy of. Risiti mints an SMS receipt to her handset at the moment of weighing, so
the payout is the sum of receipts she already holds. USSD on any feature phone, real Africa's
Talking contract.

Its demo **defeats its own hash chain** to show that the guarantee is distributional, not
cryptographic: re-link every hash and the chain audits clean while 121 farmers' receipts stay
broken.

```bash
cd risiti && python3 scripts/seed_demo.py && python3 scripts/demo_tamper.py
```

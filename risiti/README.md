# Risiti

**A ledger held by the party accused of editing it proves nothing. So Risiti puts the book
in the farmers' pockets: one SMS receipt per delivery, minted at the scale.**

*Risiti* is Swahili for *receipt*. Built for Nairobi Hack Day, 17 August 2026.
**Agriculture + fintech**, one mechanism.

---

## The problem, precisely

A smallholder in Kiambu delivers milk to the collection centre at 6.30am. The clerk reads the
scale and writes a number in a paper book. This repeats for thirty mornings. At month end the
farmer is paid an amount computed from that book.

The farmer cannot check it. She has no copy. She was there for every weighing and holds no
record of a single one. If the number is wrong (a clerk skimming 1.5 L a morning, KES 75 a
day, invisible in a herd's natural variation), she has nothing to argue with. Not a weak
argument. **No argument.** So the dispute is not lost, it is never held.

At 1.5 L a morning across thirty farmers, that is roughly **KES 270,000 a year** leaving one
collection centre in amounts too small for anyone to notice.

Kenya's dairy belt is the ring around Nairobi (Kiambu, Limuru, Githunguri, Nyandarua), and
Githunguri Dairy alone has ~30,000 smallholder members 35 km from the CBD. The same shape
governs a KTDA tea buying centre: ~600,000 smallholders paid monthly against a clerk's
weighing book, where green-leaf weight disputes are routine.

## The idea

Not "digitise the milk book." Digitising it leaves the book **in the co-op's hands**, which is
where the problem already was.

Risiti makes one structural change: **every delivery mints a receipt onto the farmer's own
handset, by SMS, at the moment of weighing.** The month-end payout is then not an assertion;
it is the sum of receipts she is already holding.

```
Kiambu Ridge Dairy
2026-08-17 06:42
F-0142 Jane Wanjiru
DELIVERED 12.5 L @ KES 50.00/L
= KES 625.00
Month to date: 186.4 L = KES 9,320.00
Receipt 3B133D. Keep this SMS.
```

She can check any one of them from a feature phone, over USSD, with no data and no app:

```
*384*7#  ->  3. What I am owed
             MISMATCH. Your receipts: KES 9,320.00. The co-op book: KES 8,570.00.
             You are short KES 750.00. Keep your SMSes.
```

## The part that is not the obvious version

There is a hash chain over the entries, and it catches a clerk who edits a row. That is table
stakes, and it is **not** what Risiti rests on, because a hash chain held by the accused is
security theatre. Whoever can edit one row can re-link every row after it.

So the demo defeats its own cryptography on purpose:

```bash
python3 scripts/demo_tamper.py
```

**Act 1.** A clerk skims 1.5 L from ten of Jane's mornings, editing the database directly.
`audit()` reports `chain_intact=False`, 10 entries rewritten. Caught.

**Act 2.** The clerk recomputes every hash forward, so the chain is internally flawless
again. `audit()` now reports `chain_intact=True, breaks=0`. **The cryptography has been
beaten,** and any project whose guarantee stopped at the chain is now telling the farmer her
book is fine.

**Act 3.** Jane dials `*384*7#`. Her own SMSes disagree with the co-op's book by exactly
KES 750, and no amount of rehashing reaches into her handset. 121 receipts across the centre
no longer verify, because re-linking to hide ten edits invalidates every receipt downstream.
**Tampering does not localise.** One skim lights up the whole month.

> The chain is a smoke alarm, and it can be unplugged by the person in the room. The 173
> SMSes already delivered cannot be. The guarantee is not cryptographic, it is
> **distributional**: the book is spread across the handsets of the people it is about.

This is why `receipts_total()` re-derives a farmer's month by **parsing the SMS bodies as
sent**, never from the entry rows. If the book and the receipts disagree, the receipts win.

## Run it

No dependencies. Python 3.11+, stdlib only, SQLite. A collection centre is a laptop in a
tin-roofed office with unreliable power; what survives that is one file and no build step.

```bash
python3 scripts/seed_demo.py                    # 173 deliveries, 17 mornings, 2 centres
python3 scripts/demo_tamper.py                  # the three acts above
python3 -m unittest discover tests              # 20 tests
PYTHONPATH=src python3 -m risiti.server         # http://localhost:8000
```

Open the server and you get the committee's desk. It holds three things: a feature phone that
really posts to `/ussd`, the book with every row tagged by whether the farmer's receipt still
agrees, and three buttons (**skim**, **re-link every hash**, **reseed clean**). The buttons let
a sceptic break the ledger themselves, because nobody believes a tamper-evident claim they did
not test.

## Achievability

This is not a prototype that needs a platform to exist first.

- **The channel is already universal.** USSD on any handset, no data, no app, no smartphone
  assumption. `POST /ussd` implements the Africa's Talking callback contract verbatim:
  `sessionId` / `phoneNumber` / `text` in, `CON `/`END ` out. Going live is pointing a rented
  short code at the URL. Nothing in the code changes.
- **Every USSD screen is length-checked at 182 characters** and the test suite fails if one
  overflows, including the post-tampering screens. USSD truncates silently on the handset; an
  overflowing screen is a lie told to a farmer.
- **SMS is one adapter away.** Receipts queue in `outbox`; swapping the stub for Africa's
  Talking SMS is one function. At Kenyan bulk rates (roughly KES 0.30 to 0.80 per SMS), a 30,000-member
  co-op costs on the order of KES 300k to 700k a year against the KES 270k a *single* centre
  currently leaks.
- **It is commodity-agnostic already.** The seed runs Kiambu Ridge Dairy (milk, L) and Kagwe
  Tea Buying Centre (green leaf, kg) through the same ~400 lines. Coffee cherry and avocado
  are rows in a table, not a rewrite.
- **Integer money throughout.** Quantities in tenths of a unit, money in KES cents; floats
  never enter a hash or a payout. Price is frozen per entry, so a price cut cannot silently
  reprice last week's milk (tested).

## What this does not claim

Stated plainly, because the gap is the interesting part:

- **A dishonest clerk can still under-read the scale.** Risiti fixes the record, not the
  weighing. It closes the gap between what was weighed and what was paid, not between the
  milk and the scale.
- **Receipts here live in a `receipts` table**, which in this prototype sits in the same
  database as the book. That table *stands in for* 900 SMS inboxes. In production the handsets
  are the security boundary, and the table is only a convenience for the audit view. Act 2 of
  the demo tampers with the book but leaves that table alone, which is exactly what an
  attacker who cannot reach 900 phones is stuck with.
- **No M-Pesa payout leg.** Risiti computes and evidences what is owed. Disbursing it is a
  Daraja B2C integration and a bank mandate, which is a business problem, not a code one.
- **Onboarding is real work.** Someone has to register 30,000 phone numbers, and a farmer who
  changes SIM loses her receipt history. Handled properly by re-issuing a month statement on
  request, which the ledger already supports.

## Layout

| Path | What it is |
|---|---|
| [`src/risiti/ledger.py`](src/risiti/ledger.py) | the chain, the receipts, `audit()`, `verify_receipt()` |
| [`src/risiti/ussd.py`](src/risiti/ussd.py) | the USSD state machine, 182-char screens |
| [`src/risiti/server.py`](src/risiti/server.py) | `/ussd` callback, `/api/*`, the desk |
| [`src/risiti/dashboard.py`](src/risiti/dashboard.py) | the committee's desk, one self-contained page |
| [`scripts/seed_demo.py`](scripts/seed_demo.py) | two real-shaped collection centres |
| [`scripts/demo_tamper.py`](scripts/demo_tamper.py) | the three acts: the argument, executable |
| [`tests/test_risiti.py`](tests/test_risiti.py) | 20 tests, one per claim above |

Judged on relevance and achievability: the relevance is that the farmer currently has no
argument, and the achievability is that giving her one costs an SMS.

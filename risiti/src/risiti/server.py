"""Stdlib HTTP server: the real USSD callback, plus a desk for the co-op committee.

    python3 -m risiti.server            # http://localhost:8000

Routes
    POST /ussd              Africa's Talking USSD callback. Form-encoded
                            sessionId/phoneNumber/text in, `CON `/`END ` text out.
                            Point a live short code here and nothing else changes.
    GET  /api/state         the book, the audit, the identities
    GET  /api/verify?code=  one receipt, checked
    POST /api/demo/*        skim | rechain | reset -- the tamper demo, on a button,
                            so a sceptic can break it themselves. Demo only.
    GET  /                  the committee's desk

No dependencies. Kenyan collection centres run on a laptop in a tin-roofed office
with intermittent power; the thing that survives that is a single file and SQLite.
"""

from __future__ import annotations

import json
import sqlite3
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from risiti import ledger, ussd  # noqa: E402
from risiti.dashboard import PAGE  # noqa: E402

SKIM_TENTHS = 15
VICTIM = "F-0142"


def db() -> sqlite3.Connection:
    return ledger.connect()


# ---------------------------------------------------------------- api pieces


def state() -> dict:
    con = db()
    coops = [dict(r) for r in con.execute("SELECT * FROM coop ORDER BY id")]
    for c in coops:
        row = con.execute(
            "SELECT COALESCE(SUM(qty_tenths),0) q, COUNT(*) n FROM entries WHERE coop_id = ?",
            (c["id"],),
        ).fetchone()
        c["qty"] = ledger.fmt_qty(row["q"])
        c["deliveries"] = row["n"]
        c["price"] = ledger.fmt_kes(c["price_cents"])

    report = ledger.audit(con)
    failing = {o["code"] for o in report["receipts_failing"]}

    entries = []
    for r in con.execute(
        "SELECT e.*, f.name, r.code, c.unit FROM entries e"
        " JOIN farmer f ON f.id = e.farmer_id"
        " JOIN coop c ON c.id = e.coop_id"
        " LEFT JOIN receipts r ON r.seq = e.seq ORDER BY e.seq DESC LIMIT 40"
    ):
        entries.append({
            "seq": r["seq"], "day": r["day"], "farmer_id": r["farmer_id"], "name": r["name"],
            "qty": ledger.fmt_qty(r["qty_tenths"]), "unit": r["unit"],
            "amount": ledger.fmt_kes(ledger.amount_cents(r["qty_tenths"], r["price_cents"])),
            "code": r["code"], "ok": r["code"] not in failing,
        })

    identities = []
    for r in con.execute("SELECT phone, name, coop_id FROM clerk ORDER BY phone"):
        identities.append({"phone": r["phone"], "label": f"{r['name']} — clerk", "role": "clerk"})
    for r in con.execute("SELECT phone, name, id FROM farmer ORDER BY id"):
        identities.append({"phone": r["phone"], "label": f"{r['name']} — {r['id']}",
                           "role": "farmer"})

    owed = {}
    for r in con.execute("SELECT DISTINCT farmer_id FROM entries"):
        fid = r["farmer_id"]
        b = ledger.month_total(con, fid, "2026-08")[1]
        h = ledger.receipts_total(con, fid, "2026-08")[1]
        if b != h:
            owed[fid] = {"book": ledger.fmt_kes(b), "held": ledger.fmt_kes(h),
                         "short": ledger.fmt_kes(h - b)}

    con.close()
    return {
        "coops": coops,
        "entries": entries,
        "identities": identities,
        "audit": {
            "entries": report["entries"],
            "head": report["head"][:12].upper(),
            "chain_intact": report["chain_intact"],
            "breaks": len(report["breaks"]),
            "receipts_checked": report["receipts_checked"],
            "receipts_failing": len(report["receipts_failing"]),
            "clean": report["clean"],
            "detail": [b["detail"] for b in report["breaks"][:4]],
        },
        "disputes": owed,
    }


def demo_skim() -> dict:
    """Edit the book behind the app's back, the way a clerk with the keys would."""
    con = db()
    rows = con.execute(
        "SELECT seq FROM entries WHERE farmer_id = ? ORDER BY seq DESC LIMIT 10", (VICTIM,)
    ).fetchall()
    for r in rows:
        con.execute("UPDATE entries SET qty_tenths = MAX(1, qty_tenths - ?) WHERE seq = ?",
                    (SKIM_TENTHS, r["seq"]))
    con.commit()
    con.close()
    return {"skimmed": len(rows), "farmer": VICTIM,
            "each": ledger.fmt_qty(SKIM_TENTHS)}


def demo_rechain() -> dict:
    """Re-link every hash so the chain is internally perfect again."""
    con = db()
    prev = ledger.GENESIS
    n = 0
    for row in con.execute("SELECT * FROM entries ORDER BY seq").fetchall():
        h = ledger.rehash(row, prev)
        con.execute("UPDATE entries SET prev_hash = ?, hash = ? WHERE seq = ?",
                    (prev, h, row["seq"]))
        prev = h
        n += 1
    con.commit()
    con.close()
    return {"rehashed": n}


def demo_reset() -> dict:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
    import importlib

    seed = importlib.import_module("seed_demo")
    importlib.reload(seed)
    seed.main()
    return {"reset": True}


# ------------------------------------------------------------------ handler


class Handler(BaseHTTPRequestHandler):
    server_version = "Risiti"

    def log_message(self, fmt, *args):  # quieter than the default
        if self.path == "/ussd":
            sys.stderr.write(f"  ussd {args[0].split()[1] if args else ''}\n")

    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200) -> None:
        self._send(code, json.dumps(obj, indent=1).encode(), "application/json")

    def do_GET(self) -> None:
        url = urllib.parse.urlparse(self.path)
        if url.path == "/":
            self._send(200, PAGE.encode(), "text/html; charset=utf-8")
        elif url.path == "/api/state":
            self._json(state())
        elif url.path == "/api/verify":
            code = urllib.parse.parse_qs(url.query).get("code", [""])[0]
            con = db()
            try:
                self._json(ledger.verify_receipt(con, code))
            finally:
                con.close()
        elif url.path == "/health":
            self._json({"ok": True})
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length).decode("utf-8", "replace")
        url = urllib.parse.urlparse(self.path)

        if url.path == "/ussd":
            form = urllib.parse.parse_qs(raw)
            phone = (form.get("phoneNumber") or [""])[0]
            text = (form.get("text") or [""])[0]
            con = db()
            try:
                reply = ussd.handle(con, phone, text)
            except ussd.TooLong as e:
                # Better a loud failure here than silent truncation on the handset.
                reply = "END Session error. Nothing was recorded."
                sys.stderr.write(f"  USSD SCREEN OVERFLOW: {e}\n")
            finally:
                con.close()
            self._send(200, reply.encode(), "text/plain; charset=utf-8")
            return

        if url.path == "/api/demo/skim":
            self._json(demo_skim())
        elif url.path == "/api/demo/rechain":
            self._json(demo_rechain())
        elif url.path == "/api/demo/reset":
            self._json(demo_reset())
        else:
            self._json({"error": "not found"}, 404)


def main(port: int = 8000) -> None:
    if not ledger.DB_PATH.exists():
        demo_reset()
    print(f"Risiti on http://localhost:{port}   (USSD callback: POST /ussd)")
    ThreadingHTTPServer(("", port), Handler).serve_forever()


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 8000)

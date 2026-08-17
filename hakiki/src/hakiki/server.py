"""Serve the marked desk, and expose the one endpoint an HMIS would actually call.

    PYTHONPATH=src python3 -m hakiki.server        # http://localhost:8000

    GET  /              the marked claims, regenerated on every request
    POST /api/mark      a claim as JSON in, its marks as JSON out. This is the whole
                        integration surface: a hospital information system posts the
                        claim it is about to submit and gets back the marks, before
                        the patient has left the building.
    GET  /api/appeals   the claims refused with no reason given
    GET  /api/scorecard Hakiki's own precision, recall, and false-alarm count

Stdlib only. A sub-county hospital's IT is one machine and no budget for a runtime.
"""

from __future__ import annotations

import json
import sys
import urllib.parse
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hakiki import store  # noqa: E402
from hakiki.model import Claim  # noqa: E402
from hakiki.rules import adjudicate, rule_count  # noqa: E402

DESK = Path(__file__).resolve().parents[2] / "app" / "desk.html"

FROZEN = ("contracted", "docs", "interventions", "claimed_addons")


def claim_from_json(payload: dict) -> Claim:
    """Accept lists where the model wants frozensets, so callers can send plain JSON."""
    data = dict(payload)
    for key in FROZEN:
        if key in data and data[key] is not None:
            data[key] = frozenset(data[key])
    return Claim(**data)


def mark(payload: dict) -> dict:
    con = store.connect()
    try:
        claim = claim_from_json(payload)
        v = adjudicate(claim, store.ledger_from(con))
    finally:
        con.close()
    return {
        "claim_id": claim.claim_id,
        "decision": v.decision,
        "submit_as_is": v.clean,
        "conditions_checked": rule_count(),
        "at_risk": v.at_risk_cents,
        "left_behind": v.foregone_cents,
        "marks": [asdict(f) for f in v.sorted_findings()],
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "Hakiki"

    def log_message(self, *a):
        pass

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
        path = urllib.parse.urlparse(self.path).path
        if path == "/":
            if not DESK.exists():
                self._rebuild()
            self._send(200, DESK.read_bytes(), "text/html; charset=utf-8")
        elif path == "/api/appeals":
            con = store.connect()
            try:
                rows = store.unexplained(con)
                self._json([{**r, "packet": store.appeal_packet(con, r["claim_id"])}
                            for r in rows])
            finally:
                con.close()
        elif path == "/api/scorecard":
            con = store.connect()
            try:
                self._json(store.scorecard(con))
            finally:
                con.close()
        elif path == "/health":
            self._json({"ok": True, "conditions": rule_count()})
        else:
            self._json({"error": "not found"}, 404)

    def do_POST(self) -> None:
        path = urllib.parse.urlparse(self.path).path
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if path != "/api/mark":
            self._json({"error": "not found"}, 404)
            return
        try:
            self._json(mark(json.loads(raw or b"{}")))
        except (TypeError, ValueError, KeyError) as e:
            # A malformed claim is a caller bug, not a reason to refuse to answer.
            self._json({"error": f"{type(e).__name__}: {e}"}, 400)

    def _rebuild(self) -> None:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
        import importlib

        demo = importlib.import_module("demo_desk")
        importlib.reload(demo)
        demo.main()


def main(port: int = 8000) -> None:
    print(f"Hakiki on http://0.0.0.0:{port}  ({rule_count()} conditions per claim)", flush=True)
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()


if __name__ == "__main__":
    # Cloud Run injects PORT; a local run just takes an argument.
    import os

    main(int(sys.argv[1]) if len(sys.argv) > 1 else int(os.environ.get("PORT", 8000)))

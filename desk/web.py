"""The dashboard: read only, on this computer only. It cannot run models or place orders."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import config as c, journal, market, results, run

PAGE = Path(__file__).with_name("dashboard.html")


def state():
    rows = journal.read()
    forecasts = [f for f in journal.of("forecast", rows) if f["protocol"] == c.PROTOCOL]
    live = [f for f in forecasts if f["phase"] != "replay"]
    outcomes = {(r["session"], r["horizon"]): r["open_close"] for r in journal.of("outcome", rows)}
    out = {"now": market.now().isoformat(timespec="seconds"), "chart": c.CHART,
           "study_start": c.STUDY_START.isoformat(), "forecast": None, "phases": {},
           "replay_left": len(run.replay_left(rows))}
    if live:
        f = max(live, key=lambda r: (r["session"], r["locked"]))
        out["forecast"] = {k: f[k] for k in ("session", "phase", "locked", "late", "forecasts")} | {
            "errors": f["meeting"]["errors"],
            "blind": f["meeting"]["blind"], "revised": f["meeting"]["revised"],
            "outcome": {h: outcomes.get((f["session"], h)) for h in c.HORIZONS}}
    for phase in c.PHASES:
        if any(f["phase"] == phase for f in forecasts):
            out["phases"][phase] = {
                "locked": sum(f["phase"] == phase and not f["late"] for f in forecasts),
                "late": sum(f["phase"] == phase and f["late"] for f in forecasts),
                "tables": {h: results.table(rows, phase, h) for h in c.HORIZONS},
                "paper": [results.paper(rows, phase, "final"), results.paper(rows, phase, "final", strong_only=True),
                          results.paper(rows, phase, "maths")],
                "nifty": results.holding(rows, phase)}
    return out


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if (self.headers.get("Host") or "").rsplit(":", 1)[0] not in ("localhost", "127.0.0.1"):
            return self.reply(403, b"Open this page as http://localhost", "text/plain")
        if self.path == "/":
            return self.reply(200, PAGE.read_bytes(), "text/html; charset=utf-8")
        if self.path == "/api/state":
            try:
                body = state()
            except (journal.JournalError, market.MarketError) as e:
                body = {"error": str(e)}
            return self.reply(200, json.dumps(body).encode(), "application/json")
        self.reply(404, b"Not found", "text/plain")

    def reply(self, code, body, kind):
        self.send_response(code)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))),
                     ("Cache-Control", "no-store"), ("X-Frame-Options", "DENY")):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def serve():
    try:
        server = ThreadingHTTPServer(("127.0.0.1", c.PORT), Handler)
    except OSError as e:
        raise market.MarketError(f"Port {c.PORT} is not free ({e}). Is the dashboard already open?") from None
    print(f"Dashboard: http://localhost:{c.PORT}   Chart: {c.CHART}   (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0

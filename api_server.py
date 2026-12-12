"""
Optional REST API server — exposes the portfolio as JSON endpoints.

Run on a separate port (default 8502) for programmatic access:
    python api_server.py

Endpoints:
    GET /                   — index
    GET /snapshot           — full portfolio snapshot (matches intelligence.portfolio_json_snapshot)
    GET /totals             — totals dict
    GET /holdings           — list of holdings
    GET /alerts             — current smart alerts
    GET /health             — health-check (200 OK if up)

⚠️ No auth. Bind to 127.0.0.1 by default — DO NOT expose to public internet.
"""
from __future__ import annotations

import json
import os
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

import intelligence as INTEL


PORT = int(os.environ.get("API_PORT", "8502"))
BIND = os.environ.get("API_BIND", "127.0.0.1")    # localhost only


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        return    # quiet

    def _json(self, code: int, data):
        body = json.dumps(data, default=str, indent=2).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path.rstrip("/")

        try:
            if path in ("", "/"):
                return self._json(200, {
                    "service": "Portfolio Tracker API",
                    "version": "1.0",
                    "endpoints": ["/snapshot", "/totals", "/holdings", "/alerts", "/health"],
                })
            elif path == "/health":
                return self._json(200, {"ok": True})
            elif path == "/snapshot":
                return self._json(200, INTEL.portfolio_json_snapshot())
            elif path == "/totals":
                import extras as EXTRAS
                return self._json(200, EXTRAS.portfolio_totals())
            elif path == "/holdings":
                import data as D
                snap = D.portfolio_snapshot()
                return self._json(200, snap.to_dict("records") if not snap.empty else [])
            elif path == "/alerts":
                alerts = INTEL.smart_alerts()
                return self._json(200, [
                    {"ticker": a.ticker, "severity": a.severity,
                     "headline": a.headline, "detail": a.detail,
                     "confluence": a.confluence}
                    for a in alerts
                ])
            else:
                return self._json(404, {"error": "Not found", "path": path})
        except Exception as e:
            return self._json(500, {"error": str(e)})


def serve():
    server = HTTPServer((BIND, PORT), Handler)
    print(f"REST API listening on http://{BIND}:{PORT}")
    print("Endpoints: / · /snapshot · /totals · /holdings · /alerts · /health")
    print("Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down.")
        server.shutdown()


if __name__ == "__main__":
    serve()

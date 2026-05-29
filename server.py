#!/usr/bin/env python3
"""Polymarket Trade Exporter — Python 3, npm gerektirmez."""

import json
import mimetypes
import os
import sys
import time
import urllib.error
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

from lib.polymarket import compute_slug_stats, fetch_wallet_trades

PORT = 8080
STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"[{datetime.now().strftime('%H:%M:%S')}] {args[0]}")

    def _send_json(self, data, status=200):
        body = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path, content_type):
        with open(path, "rb") as f:
            body = f.read()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", len(body))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/trades":
            self._handle_trades(parse_qs(parsed.query))
            return

        if path in ("/", "/index.html"):
            self._send_file(os.path.join(STATIC_DIR, "index.html"), "text/html; charset=utf-8")
            return

        if path.startswith("/static/"):
            rel = path[len("/static/"):]
            filepath = os.path.join(STATIC_DIR, rel)
            if os.path.isfile(filepath):
                ctype = mimetypes.guess_type(filepath)[0] or "application/octet-stream"
                self._send_file(filepath, ctype)
                return

        self.send_error(404)

    def _handle_trades(self, params):
        wallet = (params.get("wallet") or [""])[0]
        if not wallet:
            self._send_json({"error": "wallet parametresi gerekli"}, 400)
            return

        try:
            start_time = int((params.get("startTime") or ["0"])[0])
            end_time = int((params.get("endTime") or [str(int(time.time()))])[0])
            market_slug = (params.get("marketSlug") or [""])[0] or None
            side = (params.get("side") or [""])[0] or None

            filters = {
                "startTime": start_time,
                "endTime": end_time,
                "marketSlug": market_slug,
                "side": side,
            }

            trades = fetch_wallet_trades(wallet, filters)
            slug_stats = compute_slug_stats(trades)
            total_pnl = round(sum(s["pnl"] for s in slug_stats.values()), 4)

            self._send_json({
                "exportedAt": datetime.now(timezone.utc).isoformat(),
                "wallet": wallet.strip().lower(),
                "filters": filters,
                "totalCount": len(trades),
                "totalPnl": total_pnl,
                "slugStats": slug_stats,
                "trades": trades,
            })
        except urllib.error.HTTPError as e:
            self._send_json({"error": f"Polymarket API hatası: {e.code}"}, 502)
        except Exception as e:
            self._send_json({"error": str(e)}, 500)


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else PORT
    server = HTTPServer(("127.0.0.1", port), Handler)
    print(f"\n  Polymarket Trade Exporter")
    print(f"  http://127.0.0.1:{port}\n")
    print("  Durdurmak için Ctrl+C\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nSunucu kapatıldı.")
        server.server_close()


if __name__ == "__main__":
    main()

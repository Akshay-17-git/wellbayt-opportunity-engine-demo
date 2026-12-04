"""Minimal authenticated receiver for Instantly's JSON POST webhooks.

Run with: python -m engine.instantly_webhook_server
Expose this service at a separate HTTPS webhook URL; the Streamlit tunnel is a
different HTTP server and does not serve this route.
"""
from __future__ import annotations

import hmac
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .config import env, demo_mode
from .instantly import handle_webhook_event

MAX_BODY_BYTES = 256_000


class WebhookHandler(BaseHTTPRequestHandler):
    server_version = "WellbaytInstantlyWebhook/1.0"

    def _respond(self, status: int, body: dict) -> None:
        encoded = json.dumps(body, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def log_message(self, fmt, *args):
        # Avoid logging URLs, lead emails or webhook payload contents.
        print(f"webhook_http {self.command} {self.path.split('?')[0]} {args[1] if len(args) > 1 else ''}")

    def do_GET(self):
        if self.path == "/healthz":
            self._respond(200, {"status": "ok"})
        else:
            self._respond(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/webhooks/instantly":
            self._respond(404, {"error": "not found"})
            return
        secret = env("INSTANTLY_WEBHOOK_SECRET")
        if not secret:
            self._respond(503, {"error": "webhook authentication is not configured"})
            return
        provided = self.headers.get("X-Wellbayt-Webhook-Token", "")
        if not hmac.compare_digest(provided, secret):
            self._respond(401, {"error": "unauthorized"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._respond(400, {"error": "invalid content length"})
            return
        if length < 1 or length > MAX_BODY_BYTES:
            self._respond(413 if length > MAX_BODY_BYTES else 400, {"error": "invalid payload size"})
            return
        try:
            payload = json.loads(self.rfile.read(length))
            result = handle_webhook_event(payload)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            self._respond(400, {"error": str(exc)[:200]})
            return
        self._respond(200, {"received": True, **result})


def main() -> None:
    if demo_mode():
        raise RuntimeError("Instantly webhooks are disabled while DEMO_MODE=true.")
    port = int(env("INSTANTLY_WEBHOOK_PORT", "8502"))
    host = os.getenv("INSTANTLY_WEBHOOK_HOST", "0.0.0.0")
    server = ThreadingHTTPServer((host, port), WebhookHandler)
    print(f"Instantly webhook receiver listening on {host}:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()

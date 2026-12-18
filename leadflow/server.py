"""HTTP API using only the standard library.

Endpoints:
  POST /webhooks/instagram   capture an Instagram-style payload
  POST /webhooks/website     capture a website-form payload
  GET  /leads                deduplicated leads, highest score first
  GET  /leads/<id>           one lead
  GET  /actions              routed actions (pending / pending_approval / done)
  GET  /review-queue         human handovers waiting
  GET  /health

Set WEBHOOK_SECRET to require an ``X-Webhook-Secret`` header on POSTs.
"""
from __future__ import annotations

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .pipeline import Pipeline
from .store import Store

MAX_BODY_BYTES = 64 * 1024


def make_handler(pipeline: Pipeline, store: Store):
    lock = threading.Lock()  # sqlite writes are serialized; fine at MVP scale

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # keep demo output clean
            pass

        def _send(self, code: int, obj: dict):
            body = json.dumps(obj, indent=2).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/health":
                return self._send(200, {"status": "ok"})
            if self.path == "/leads":
                with lock:
                    return self._send(200, {"leads": store.list_leads()})
            if self.path.startswith("/leads/"):
                try:
                    with lock:
                        lead = store.get_lead(int(self.path.split("/")[2]))
                except (ValueError, IndexError):
                    lead = None
                return self._send(200 if lead else 404,
                                  {"lead": lead} if lead else {"error": "not found"})
            if self.path == "/actions":
                with lock:
                    return self._send(200, {"actions": store.list_actions()})
            if self.path == "/review-queue":
                with lock:
                    return self._send(200, {"review_queue": store.review_queue()})
            return self._send(404, {"error": "not found"})

        def do_POST(self):
            source = {"/webhooks/instagram": "instagram",
                      "/webhooks/website": "website"}.get(self.path)
            if not source:
                return self._send(404, {"error": "not found"})
            secret = os.environ.get("WEBHOOK_SECRET")
            if secret and self.headers.get("X-Webhook-Secret") != secret:
                return self._send(401, {"error": "bad webhook secret"})
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY_BYTES:
                return self._send(413, {"error": "payload too large"})
            try:
                payload = json.loads(self.rfile.read(length) or b"{}")
            except json.JSONDecodeError:
                return self._send(400, {"error": "invalid JSON"})
            try:
                with lock:
                    result = pipeline.process(source, payload)
            except ValueError as exc:
                return self._send(400, {"error": str(exc)})
            return self._send(200, result)

    return Handler


def serve(db_path: str = "data/leads.db", port: int = 8000):
    store = Store(db_path)
    pipeline = Pipeline(store)
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(pipeline, store))
    print(f"Lead automation MVP on http://127.0.0.1:{port}  (db: {db_path})")
    print("POST /webhooks/instagram   POST /webhooks/website   GET /leads")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass

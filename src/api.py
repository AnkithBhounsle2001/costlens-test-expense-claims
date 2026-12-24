"""Claims API: takes expense claims with a receipt, stores the claim, and queues the receipt for the worker."""
import json
import logging
import re
import socket
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import claims
import store as store_module

CLAIM_PATH = re.compile(r"^/claims/(\d{1,18})$")
STATUSES = ("pending", "approved", "flagged")
SERVER_NAME = socket.gethostname()
MAX_BODY = 8192


def handle(store, storage, method, path, body):
    """Answer one request: returns (status, JSON-ready answer). Kept apart from the HTTP server for testing."""
    url = urllib.parse.urlsplit(path)
    try:
        if method == "GET" and url.path == "/health":
            return 200, {"status": "ok", "database": store.ping()}
        if method == "POST" and url.path == "/claims":
            claim, receipt = claims.new_claim(body)
            row = store.create(claim)
            created = store_module.public(row)
            storage.put_receipt(created["id"], receipt)
            storage.enqueue(created["id"])
            return 202, created
        if method == "GET" and url.path == "/claims":
            status = urllib.parse.parse_qs(url.query).get("status", ["pending"])[0]
            if status not in STATUSES:
                raise claims.Invalid(f"status must be one of {', '.join(STATUSES)}")
            return 200, {"claims": [store_module.public(r) for r in store.list(status, claims.LIST_LIMIT)]}
        match = CLAIM_PATH.match(url.path)
        if method == "GET" and match:
            row = store.get(int(match.group(1)))
            return (200, store_module.public(row)) if row else (404, {"error": "no such claim"})
        return 404, {"error": "not found"}
    except claims.Invalid as error:
        return 400, {"error": str(error)}
    except Exception:
        logging.exception("request failed")
        return 503, {"error": "a backing service is unavailable"}


class Handler(BaseHTTPRequestHandler):
    store = storage = None

    def _answer(self, method):
        body = None
        if method == "POST":
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                return self._send(413, {"error": "request too large"})
            try:
                body = json.loads(self.rfile.read(length) or b"null")
            except ValueError:
                return self._send(400, {"error": "send valid JSON"})
        self._send(*handle(self.store, self.storage, method, self.path, body))

    def _send(self, status, answer):
        data = json.dumps(answer).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Served-By", SERVER_NAME)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self._answer("GET")

    def do_POST(self):
        self._answer("POST")

    def log_message(self, format, *args):
        logging.info("%s %s", self.address_string(), format % args)


def main():
    from storage import Storage

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    Handler.store, Handler.storage = store_module.Store(), Storage()
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()


if __name__ == "__main__":
    main()

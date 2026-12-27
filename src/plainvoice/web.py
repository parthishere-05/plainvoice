"""Local browser interface for Plainvoice; drafts are processed in this process only."""

from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import argparse

from .analyzer import review_text

_STATIC = Path(__file__).with_name("static")
_MAX_BODY_BYTES = 1_000_000


class PlainvoiceHandler(BaseHTTPRequestHandler):
    server_version = "Plainvoice/0.2.0"

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self'; script-src 'self'; connect-src 'self'; img-src 'self' data:; font-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        routes = {
            "/": ("index.html", "text/html; charset=utf-8"),
            "/styles.css": ("styles.css", "text/css; charset=utf-8"),
            "/app.js": ("app.js", "text/javascript; charset=utf-8"),
        }
        item = routes.get(self.path)
        if item is None:
            self._send(404, b"Not found", "text/plain; charset=utf-8")
            return
        filename, content_type = item
        try:
            content = (_STATIC / filename).read_bytes()
        except OSError:
            self._send(500, b"Plainvoice static files are missing.", "text/plain; charset=utf-8")
            return
        self._send(200, content, content_type)

    def do_POST(self) -> None:
        if self.path != "/api/review":
            self._send(404, b'{"error":"Not found"}', "application/json; charset=utf-8")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length < 1 or length > _MAX_BODY_BYTES:
            self._json(413, {"error": "Submit between 1 byte and 1 MB of text."})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict) or not isinstance(payload.get("text"), str):
                raise ValueError("A text field is required.")
            text = payload["text"]
            if not text.strip():
                self._json(400, {"error": "Paste some text before reviewing."})
                return
            report = review_text(text)
            self._json(200, report)
        except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
            self._json(400, {"error": str(exc) or "Invalid request."})

    def _json(self, status: int, value: dict) -> None:
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def log_message(self, format: str, *args) -> None:
        # Keep local draft content out of access logs.
        return


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the local Plainvoice writing editor.")
    parser.add_argument("--host", default="127.0.0.1", help="Bind address (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8000, help="Port (default: 8000)")
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), PlainvoiceHandler)
    print(f"Plainvoice is running at http://{args.host}:{args.port}")
    print("Drafts are reviewed locally by this process. Press Ctrl+C to stop.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Plainvoice.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

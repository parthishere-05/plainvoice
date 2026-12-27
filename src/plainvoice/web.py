"""HTTP interface for Plainvoice, usable locally and behind a trusted public host."""

from __future__ import annotations

import argparse
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
import os
from pathlib import Path
import threading
import time
from urllib.parse import urlsplit

from .analyzer import review_text
from .ai_editor import AIEditorError, is_configured, review_and_edit

_STATIC = Path(__file__).with_name("static")
_MAX_BODY_BYTES = 1_000_000
_MAX_TEXT_CHARS = 240_000
_MAX_LINES = 10_000
_REQUEST_TIMEOUT_SECONDS = 10
_RATE_LIMIT_WINDOW_SECONDS = 60
_RATE_LIMIT_MAX_REQUESTS = 120
_AI_RATE_LIMIT_MAX_REQUESTS = 12
_AI_REQUEST_TIMES: deque[float] = deque()
_AI_CONCURRENCY = threading.BoundedSemaphore(2)
_REVIEW_CONCURRENCY = threading.BoundedSemaphore(8)
_RATE_LOCK = threading.Lock()
_REQUEST_TIMES: deque[float] = deque()


def _port_number(value: str) -> int:
    """Argparse validator for a usable TCP port."""
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("port must be an integer") from exc
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return port


def _allowed_hosts() -> set[str]:
    """Read exact public hostnames; never accept wildcard host patterns."""
    return {
        item.strip().rstrip(".").lower()
        for item in os.environ.get("PLAINVOICE_ALLOWED_HOSTS", "").split(",")
        if item.strip()
    }


def _rate_limit_exceeded() -> bool:
    """Apply a deliberately conservative per-process request ceiling."""
    now = time.monotonic()
    with _RATE_LOCK:
        while _REQUEST_TIMES and now - _REQUEST_TIMES[0] >= _RATE_LIMIT_WINDOW_SECONDS:
            _REQUEST_TIMES.popleft()
        if len(_REQUEST_TIMES) >= _RATE_LIMIT_MAX_REQUESTS:
            return True
        _REQUEST_TIMES.append(now)
        return False


def _ai_rate_limit_exceeded() -> bool:
    """Apply a tighter per-process ceiling to paid AI requests."""
    now = time.monotonic()
    with _RATE_LOCK:
        while _AI_REQUEST_TIMES and now - _AI_REQUEST_TIMES[0] >= _RATE_LIMIT_WINDOW_SECONDS:
            _AI_REQUEST_TIMES.popleft()
        if len(_AI_REQUEST_TIMES) >= _AI_RATE_LIMIT_MAX_REQUESTS:
            return True
        _AI_REQUEST_TIMES.append(now)
        return False


class PlainvoiceHandler(BaseHTTPRequestHandler):
    server_version = "Plainvoice"
    sys_version = ""

    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(_REQUEST_TIMEOUT_SECONDS)

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; base-uri 'none'; object-src 'none'; "
            "frame-ancestors 'none'; form-action 'self'; "
            "script-src 'self'; style-src 'self'; connect-src 'self'; "
            "img-src 'self' data:; font-src 'self'",
        )
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _parse_authority(self, authority: str) -> tuple[str, int | None] | None:
        try:
            parsed = urlsplit(f"//{authority}")
            if (
                parsed.hostname is None
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path
                or parsed.query
                or parsed.fragment
            ):
                return None
            return parsed.hostname.rstrip(".").lower(), parsed.port
        except ValueError:
            return None

    def _request_is_allowed(self) -> bool:
        hosts = self.headers.get_all("Host", [])
        if len(hosts) != 1:
            return False
        authority = self._parse_authority(hosts[0])
        if authority is None:
            return False
        hostname, port = authority
        if port not in (None, self.server.server_port):
            return False

        configured_hosts = _allowed_hosts()
        if configured_hosts:
            if hostname not in configured_hosts:
                return False
            allowed_schemes = {"https"}
        else:
            # Local mode remains loopback-only unless an exact public host is configured.
            if port != self.server.server_port:
                return False
            if hostname == "localhost":
                pass
            else:
                try:
                    if not ipaddress.ip_address(hostname).is_loopback:
                        return False
                except ValueError:
                    return False
            allowed_schemes = {"http"}

        origins = self.headers.get_all("Origin", [])
        if len(origins) > 1:
            return False
        if not origins:
            return True
        try:
            parsed_origin = urlsplit(origins[0])
            origin_authority = self._parse_authority(parsed_origin.netloc)
        except ValueError:
            return False
        return (
            parsed_origin.scheme in allowed_schemes
            and parsed_origin.path == ""
            and parsed_origin.query == ""
            and parsed_origin.fragment == ""
            and origin_authority is not None
            and origin_authority[0] == hostname
            and origin_authority[1] in (None, self.server.server_port)
        )

    def do_GET(self) -> None:
        # Render's health probe is intentionally independent of the public Host header.
        if self.path == "/healthz":
            self._send(200, b"ok", "text/plain; charset=utf-8")
            return
        if not self._request_is_allowed():
            self._send(403, b"Forbidden", "text/plain; charset=utf-8")
            return
        if self.path == "/api/ai-status":
            self._json(200, {"configured": is_configured()})
            return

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
        if not self._request_is_allowed():
            self._json(403, {"error": "This request host or origin is not allowed."})
            return
        if self.path not in {"/api/review", "/api/ai-review"}:
            self._json(404, {"error": "Not found"})
            return
        is_ai_request = self.path == "/api/ai-review"
        if is_ai_request and not is_configured():
            self._json(503, {"error": "AI editing is not configured yet."})
            return
        if _rate_limit_exceeded():
            self._json(429, {"error": "The review service is busy. Wait a minute and try again."})
            return
        if self.headers.get("Transfer-Encoding") is not None:
            self._json(400, {"error": "Transfer-Encoding is not supported."})
            return

        content_types = self.headers.get_all("Content-Type", [])
        if len(content_types) != 1 or self.headers.get_content_type().lower() != "application/json":
            self._json(415, {"error": "Content-Type must be application/json."})
            return
        charset = self.headers.get_content_charset()
        if charset and charset.lower().replace("_", "-") not in {"utf-8", "utf8"}:
            self._json(415, {"error": "JSON requests must use UTF-8 encoding."})
            return

        content_lengths = self.headers.get_all("Content-Length", [])
        if not content_lengths:
            self._json(411, {"error": "A Content-Length header is required."})
            return
        if len(content_lengths) != 1:
            self._json(400, {"error": "Exactly one Content-Length header is required."})
            return
        raw_length = content_lengths[0].strip()
        if not raw_length.isascii() or not raw_length.isdecimal():
            self._json(400, {"error": "Content-Length must be a non-negative integer."})
            return
        normalized_length = raw_length.lstrip("0") or "0"
        if len(normalized_length) > 7:
            self._json(413, {"error": "Submit no more than 1 MB of text."})
            return
        length = int(normalized_length)
        if length == 0:
            self._json(400, {"error": "Request body is empty."})
            return
        if length > _MAX_BODY_BYTES:
            self._json(413, {"error": "Submit no more than 1 MB of text."})
            return

        try:
            body = self.rfile.read(length)
            if len(body) != length:
                self._json(400, {"error": "Request body is incomplete."})
                return
            payload = json.loads(body.decode("utf-8"))
            if (
                not isinstance(payload, dict)
                or set(payload) != {"text"}
                or not isinstance(payload.get("text"), str)
            ):
                self._json(400, {"error": "The request must contain only a string text field."})
                return
            draft = payload["text"]
            try:
                draft.encode("utf-8")
            except UnicodeEncodeError:
                self._json(400, {"error": "Text contains invalid Unicode."})
                return
            if not draft.strip():
                self._json(400, {"error": "Paste some text before reviewing."})
                return
            if len(draft) > _MAX_TEXT_CHARS:
                self._json(413, {"error": "Submit no more than 240,000 characters."})
                return
            if draft.count("\n") + 1 > _MAX_LINES:
                self._json(413, {"error": "Submit no more than 10,000 lines."})
                return
            if is_ai_request:
                if len(draft) > 30_000:
                    self._json(413, {"error": "AI editing currently supports drafts up to 30,000 characters."})
                    return
                if _ai_rate_limit_exceeded():
                    self._json(429, {"error": "AI editing is busy. Wait a minute before trying again."})
                    return
                if not _AI_CONCURRENCY.acquire(blocking=False):
                    self._json(503, {"error": "AI editing is at capacity. Try again shortly."})
                    return
                try:
                    self._json(200, review_and_edit(draft))
                except AIEditorError as exc:
                    self._json(502, {"error": str(exc)})
                finally:
                    _AI_CONCURRENCY.release()
            else:
                if not _REVIEW_CONCURRENCY.acquire(blocking=False):
                    self._json(503, {"error": "The review service is at capacity. Try again shortly."})
                    return
                try:
                    self._json(200, review_text(draft))
                finally:
                    _REVIEW_CONCURRENCY.release()
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
            self._json(400, {"error": "Request body must be valid UTF-8 JSON."})
        except TimeoutError:
            self._json(408, {"error": "The request body was not received in time."})

    def _json(self, status: int, value: dict[str, object]) -> None:
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def log_message(self, format: str, *args) -> None:
        # Drafts and request paths are deliberately excluded from application logs.
        return


def main() -> int:
    default_port = os.environ.get("PORT", "8000")
    parser = argparse.ArgumentParser(description="Run the Plainvoice writing editor.")
    parser.add_argument("--port", default=default_port, type=_port_number, help="TCP port (default: PORT or 8000)")
    args = parser.parse_args()
    host = os.environ.get("HOST", "127.0.0.1")
    try:
        server = ThreadingHTTPServer((host, args.port), PlainvoiceHandler)
    except OSError as exc:
        parser.exit(2, f"plainvoice-web: cannot start server: {exc}\n")

    mode = "public" if _allowed_hosts() else "local"
    print(f"Plainvoice ({mode} mode) is listening on {host}:{args.port}")
    print("Drafts are processed in memory and are not saved by the application.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Plainvoice.")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

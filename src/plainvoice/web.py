"""Local browser interface for Plainvoice; drafts are processed in this process only."""

from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
from pathlib import Path
from urllib.parse import urlsplit

from .analyzer import review_text

_STATIC = Path(__file__).with_name("static")
_MAX_BODY_BYTES = 1_000_000
_MAX_TEXT_CHARS = 240_000
_MAX_LINES = 10_000
_REQUEST_TIMEOUT_SECONDS = 10


def _port_number(value: str) -> int:
    """Argparse validator for a usable TCP port."""
    try:
        port = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("port must be an integer") from exc
    if not 1 <= port <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return port


class PlainvoiceHandler(BaseHTTPRequestHandler):
    # Avoid exposing the Python runtime version in the Server response header.
    server_version = "Plainvoice"
    sys_version = ""

    def setup(self) -> None:
        super().setup()
        # Bound slow/incomplete local requests so worker threads cannot wait forever.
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

    def _is_loopback_authority(self, authority: str) -> bool:
        """Accept only localhost/loopback authorities on this server's port."""
        try:
            parsed = urlsplit(f"//{authority}")
            hostname = parsed.hostname
            port = parsed.port
            if (
                hostname is None
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path
                or parsed.query
                or parsed.fragment
                or port != self.server.server_port
            ):
                return False
        except ValueError:
            return False

        hostname = hostname.rstrip(".").lower()
        if hostname == "localhost":
            return True
        try:
            return ipaddress.ip_address(hostname).is_loopback
        except ValueError:
            return False

    def _request_is_local(self) -> bool:
        # Reject ambiguous duplicate authority headers before validating either.
        hosts = self.headers.get_all("Host", [])
        if len(hosts) != 1 or not self._is_loopback_authority(hosts[0]):
            return False

        # Browsers send Origin on cross-origin POSTs. Reject remote origins even
        # though this server deliberately does not enable CORS.
        origins = self.headers.get_all("Origin", [])
        if len(origins) > 1:
            return False
        origin = origins[0] if origins else None
        if origin is None:
            return True
        try:
            parsed_origin = urlsplit(origin)
        except ValueError:
            return False
        return (
            parsed_origin.scheme == "http"
            and not parsed_origin.path
            and not parsed_origin.query
            and not parsed_origin.fragment
            and parsed_origin.username is None
            and parsed_origin.password is None
            and self._is_loopback_authority(parsed_origin.netloc)
        )

    def do_GET(self) -> None:
        if not self._request_is_local():
            self._send(403, b"Forbidden", "text/plain; charset=utf-8")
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
        if not self._request_is_local():
            self._json(403, {"error": "Requests must come from the local Plainvoice editor."})
            return
        if self.path != "/api/review":
            self._json(404, {"error": "Not found"})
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
            if draft.count("\\n") + 1 > _MAX_LINES:
                self._json(413, {"error": "Submit no more than 10,000 lines."})
                return
            self._json(200, review_text(draft))
        except (UnicodeDecodeError, json.JSONDecodeError, RecursionError):
            self._json(400, {"error": "Request body must be valid UTF-8 JSON."})
        except TimeoutError:
            self._json(408, {"error": "The request body was not received in time."})

    def _json(self, status: int, value: dict[str, object]) -> None:
        body = json.dumps(value, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def log_message(self, format: str, *args) -> None:
        # Keep local draft content out of access logs.
        return


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the local Plainvoice writing editor.")
    parser.add_argument("--port", default=8000, type=_port_number, help="Local port (default: 8000)")
    args = parser.parse_args()

    try:
        server = ThreadingHTTPServer(("127.0.0.1", args.port), PlainvoiceHandler)
    except OSError as exc:
        parser.exit(2, f"plainvoice-web: cannot start local server: {exc}\n")

    print(f"Plainvoice is running at http://127.0.0.1:{args.port}")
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

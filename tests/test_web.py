import json
import os
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

from plainvoice.web import PlainvoiceHandler


class WebServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), PlainvoiceHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def post(self, body, *, content_type="application/json", extra_headers=None, path="/api/review"):
        if not isinstance(body, bytes):
            body = json.dumps(body).encode("utf-8")
        headers = {"Content-Type": content_type}
        headers.update(extra_headers or {})
        request = Request(self.base + path, data=body, headers=headers)
        return urlopen(request)

    def assert_http_error(self, request_or_call, expected_status):
        with self.assertRaises(HTTPError) as context:
            if callable(request_or_call):
                request_or_call()
            else:
                urlopen(request_or_call)
        self.assertEqual(context.exception.code, expected_status)
        context.exception.close()

    def test_homepage_is_served_with_security_headers(self):
        with urlopen(self.base + "/") as response:
            body = response.read().decode("utf-8")
            self.assertEqual(response.status, 200)
            self.assertIn("Make the writing", body)
            self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
            self.assertIn("object-src 'none'", response.headers.get("Content-Security-Policy", ""))
            self.assertEqual(response.headers.get("Cross-Origin-Resource-Policy"), "same-origin")
            self.assertEqual(response.headers.get("Cache-Control"), "no-store")
            self.assertNotIn("Python", response.headers.get("Server", ""))

    def test_static_assets_are_served(self):
        for path, marker in (("/styles.css", ":root"), ("/app.js", "reviewDraft")):
            with self.subTest(path=path), urlopen(self.base + path) as response:
                self.assertEqual(response.status, 200)
                self.assertIn(marker, response.read().decode("utf-8"))

    def test_review_endpoint_returns_editorial_report(self):
        with self.post(
            {"text": "I am passionate about building tools."},
            extra_headers={"Origin": self.base},
        ) as response:
            report = json.loads(response.read())
        self.assertEqual(report["summary"]["words"], 6)
        self.assertGreater(report["summary"]["findings"], 0)
        self.assertIn("issues", report)

    def test_content_length_is_required(self):
        from http.client import HTTPConnection

        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=2)
        try:
            connection.putrequest("POST", "/api/review")
            connection.putheader("Content-Type", "application/json")
            connection.endheaders()
            response = connection.getresponse()
            self.assertEqual(response.status, 411)
            response.read()
        finally:
            connection.close()

    def test_extremely_long_content_length_is_rejected_without_integer_overflow(self):
        from http.client import HTTPConnection

        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=2)
        try:
            connection.putrequest("POST", "/api/review")
            connection.putheader("Content-Type", "application/json")
            connection.putheader("Content-Length", "9" * 5000)
            connection.endheaders()
            response = connection.getresponse()
            self.assertEqual(response.status, 413)
            response.read()
        finally:
            connection.close()

    def test_duplicate_host_headers_are_rejected(self):
        from http.client import HTTPConnection

        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=2)
        try:
            connection.putrequest("GET", "/")
            connection.putheader("Host", f"127.0.0.1:{self.server.server_port}")
            connection.putheader("Host", f"attacker.example:{self.server.server_port}")
            connection.endheaders()
            response = connection.getresponse()
            self.assertEqual(response.status, 403)
            response.read()
        finally:
            connection.close()

    def test_duplicate_origin_headers_are_rejected(self):
        from http.client import HTTPConnection

        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=2)
        try:
            connection.putrequest("POST", "/api/review")
            connection.putheader("Content-Type", "application/json")
            connection.putheader("Origin", self.base)
            connection.putheader("Origin", "http://attacker.example")
            body = b'{"text":"hello"}'
            connection.putheader("Content-Length", str(len(body)))
            connection.endheaders(body)
            response = connection.getresponse()
            self.assertEqual(response.status, 403)
            response.read()
        finally:
            connection.close()

    def test_extra_json_fields_are_rejected(self):
        self.assert_http_error(lambda: self.post({"text": "hello", "extra": "ignored"}), 400)

    def test_deeply_nested_json_is_rejected(self):
        body = b'{"text":"hello","extra":' + b"[" * 1100 + b"0" + b"]" * 1100 + b"}"
        self.assert_http_error(lambda: self.post(body), 400)

    def test_text_character_limit_is_enforced(self):
        self.assert_http_error(lambda: self.post({"text": "x" * 240_001}), 413)

    def test_text_line_limit_is_enforced(self):
        self.assert_http_error(lambda: self.post({"text": "x\n" * 10_000}), 413)

    def test_empty_text_is_rejected(self):
        self.assert_http_error(lambda: self.post({"text": "  "}), 400)

    def test_empty_request_body_is_rejected(self):
        self.assert_http_error(lambda: self.post(b""), 400)

    def test_invalid_json_is_rejected(self):
        self.assert_http_error(lambda: self.post(b"{"), 400)

    def test_missing_text_field_is_rejected(self):
        self.assert_http_error(lambda: self.post({"draft": "some text"}), 400)

    def test_non_json_content_type_is_rejected(self):
        self.assert_http_error(
            lambda: self.post(b'{"text":"hello"}', content_type="text/plain"),
            415,
        )

    def test_cross_site_origin_is_rejected(self):
        self.assert_http_error(
            lambda: self.post(
                {"text": "hello"},
                extra_headers={"Origin": "http://attacker.example"},
            ),
            403,
        )

    def test_untrusted_host_is_rejected(self):
        self.assert_http_error(
            lambda: self.post(
                {"text": "hello"},
                extra_headers={"Host": f"attacker.example:{self.server.server_port}"},
            ),
            403,
        )

    def test_transfer_encoding_is_rejected(self):
        from http.client import HTTPConnection

        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=2)
        try:
            connection.putrequest("POST", "/api/review")
            connection.putheader("Content-Type", "application/json")
            connection.putheader("Transfer-Encoding", "chunked")
            connection.endheaders()
            response = connection.getresponse()
            self.assertEqual(response.status, 400)
            response.read()
        finally:
            connection.close()

    def test_oversized_payload_is_rejected_before_body_is_read(self):
        from http.client import HTTPConnection

        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=2)
        try:
            connection.putrequest("POST", "/api/review")
            connection.putheader("Content-Type", "application/json")
            connection.putheader("Content-Length", "1000001")
            connection.endheaders()
            response = connection.getresponse()
            self.assertEqual(response.status, 413)
            response.read()
        finally:
            connection.close()

    def test_lone_unicode_surrogate_is_rejected(self):
        # JSON's \u escape can represent a lone UTF-16 surrogate even though
        # that value cannot be encoded as valid UTF-8 in the response.
        self.assert_http_error(lambda: self.post(b'{"text":"\\ud800"}'), 400)

    def test_unknown_route_is_not_found(self):
        self.assert_http_error(Request(self.base + "/missing"), 404)

    def test_ai_status_reports_unconfigured_without_exposing_secrets(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}):
            with urlopen(self.base + "/api/ai-status") as response:
                self.assertEqual(json.loads(response.read()), {"configured": False})

    def test_ai_review_requires_server_side_api_key(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}):
            self.assert_http_error(
                lambda: self.post(
                    {"text": "A short draft."},
                    path="/api/ai-review",
                ),
                503,
            )

    def test_ai_review_returns_structured_editorial_result(self):
        expected = {
            "overall_assessment": "Add evidence to the broad claim.",
            "priority_actions": ["Show one concrete example."],
            "findings": [],
            "revised_draft": "A revised draft with specific evidence.",
            "revision_notes": ["Added specificity."],
            "facts_to_verify": ["Check that the example is accurate."],
        }
        with patch("plainvoice.web.is_configured", return_value=True):
            with patch("plainvoice.web.review_and_edit", return_value=expected):
                with self.post({"text": "A short draft."}, path="/api/ai-review") as response:
                    self.assertEqual(response.status, 200)
                    self.assertEqual(json.loads(response.read()), expected)

    def test_ai_review_rejects_drafts_over_ai_limit(self):
        with patch("plainvoice.web.is_configured", return_value=True):
            self.assert_http_error(
                lambda: self.post({"text": "x" * 30_001}, path="/api/ai-review"),
                413,
            )

    def test_health_check_is_available_for_render_probes(self):
        with urlopen(self.base + "/healthz") as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.read(), b"ok")

    def test_public_host_allowlist_accepts_exact_https_host(self):
        with patch.dict(os.environ, {"PLAINVOICE_ALLOWED_HOSTS": "plainvoice-test.onrender.com"}):
            with self.post(
                {"text": "A concrete result from a real project."},
                extra_headers={
                    "Host": "plainvoice-test.onrender.com",
                    "Origin": "https://plainvoice-test.onrender.com",
                },
            ) as response:
                self.assertEqual(response.status, 200)
                self.assertIn("issues", json.loads(response.read()))

    def test_public_host_allowlist_rejects_unlisted_host(self):
        with patch.dict(os.environ, {"PLAINVOICE_ALLOWED_HOSTS": "plainvoice-test.onrender.com"}):
            self.assert_http_error(
                lambda: self.post(
                    {"text": "A concrete result from a real project."},
                    extra_headers={
                        "Host": "attacker.onrender.com",
                        "Origin": "https://attacker.onrender.com",
                    },
                ),
                403,
            )

    def test_rate_limit_returns_recoverable_429(self):
        with patch("plainvoice.web._rate_limit_exceeded", return_value=True):
            self.assert_http_error(lambda: self.post({"text": "A small draft."}), 429)


if __name__ == "__main__":
    unittest.main()

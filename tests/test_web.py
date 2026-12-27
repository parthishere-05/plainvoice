import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from urllib.request import Request, urlopen
from urllib.error import HTTPError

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

    def test_homepage_is_served(self):
        with urlopen(self.base + "/") as response:
            body = response.read().decode("utf-8")
            self.assertEqual(response.status, 200)
            self.assertIn("Make the writing", body)
            self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
            self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
            self.assertIn("default-src 'self'", response.headers.get("Content-Security-Policy", ""))

    def test_review_endpoint_returns_editorial_report(self):
        payload = json.dumps({"text": "I am passionate about building tools."}).encode()
        request = Request(self.base + "/api/review", data=payload, headers={"Content-Type": "application/json"})
        with urlopen(request) as response:
            report = json.loads(response.read())
        self.assertEqual(report["summary"]["words"], 6)
        self.assertGreater(report["summary"]["findings"], 0)
        self.assertIn("issues", report)

    def test_empty_text_is_rejected(self):
        payload = json.dumps({"text": "  "}).encode()
        request = Request(self.base + "/api/review", data=payload, headers={"Content-Type": "application/json"})
        with self.assertRaises(HTTPError) as context:
            urlopen(request)
        self.assertEqual(context.exception.code, 400)

    def test_oversized_payload_is_rejected(self):
        payload = json.dumps({"text": "x" * 1_000_001}).encode()
        request = Request(self.base + "/api/review", data=payload, headers={"Content-Type": "application/json"})
        with self.assertRaises(HTTPError) as context:
            urlopen(request)
        self.assertEqual(context.exception.code, 413)

    def test_unknown_route_is_not_found(self):
        with self.assertRaises(HTTPError) as context:
            urlopen(self.base + "/missing")
        self.assertEqual(context.exception.code, 404)


if __name__ == "__main__":
    unittest.main()

"""Real-browser regression tests for the Plainvoice local editor."""

from __future__ import annotations

import threading
import unittest
from http.server import ThreadingHTTPServer

from playwright.sync_api import sync_playwright

from plainvoice.web import PlainvoiceHandler


class BrowserEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), PlainvoiceHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.playwright.stop()
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        self.context = self.browser.new_context(
            permissions=["clipboard-read", "clipboard-write"]
        )
        self.page = self.context.new_page()
        self.page.goto(self.base, wait_until="networkidle")

    def tearDown(self):
        self.context.close()

    def load_and_review_sample(self):
        self.page.get_by_role("button", name="Load sample").click()
        self.assertGreater(
            int(self.page.locator("#word-count").inner_text().split()[0]), 0
        )
        self.page.get_by_role("button", name="Rule-based review").click()
        self.page.get_by_text("Reviewed", exact=True).wait_for()
        self.page.locator("#report").wait_for(state="visible")

    def test_sample_review_renders_findings_and_metrics(self):
        self.load_and_review_sample()
        self.assertRegex(self.page.locator("#finding-count").inner_text(), r"\d+ findings?")
        self.assertGreater(self.page.locator("#metrics .metric").count(), 0)
        self.assertGreater(self.page.locator("#findings").inner_text().__len__(), 0)

    def test_editing_after_review_invalidates_old_report(self):
        self.load_and_review_sample()
        self.page.get_by_label("Paste or write your draft").fill(
            "A new draft with a concrete result."
        )
        self.assertFalse(self.page.locator("#report").is_visible())
        self.assertTrue(self.page.locator("#empty-state").is_visible())
        self.assertEqual(self.page.locator("#status-pill").inner_text(), "Not reviewed")

    def test_clear_resets_editor_and_review_state(self):
        self.load_and_review_sample()
        self.page.get_by_role("button", name="Clear").click()
        self.assertEqual(self.page.get_by_label("Paste or write your draft").input_value(), "")
        self.assertEqual(self.page.locator("#word-count").inner_text(), "0 words")
        self.assertEqual(self.page.locator("#status-pill").inner_text(), "Waiting")
        self.assertFalse(self.page.locator("#report").is_visible())

    def test_copy_review_writes_report_to_clipboard(self):
        self.load_and_review_sample()
        self.page.get_by_role("button", name="Copy review").click()
        self.page.get_by_role("button", name="Copied").wait_for()
        copied = self.page.evaluate("navigator.clipboard.readText()")
        self.assertIn("PLAINVOICE EDITORIAL REVIEW", copied)
        self.assertIn("Limitations", copied)

    def test_slow_response_for_old_draft_is_not_rendered(self):
        self.page.get_by_label("Paste or write your draft").fill(
            "I am passionate about innovation and making an impact."
        )
        self.page.evaluate(
            """() => {
                const originalFetch = window.fetch.bind(window);
                window.fetch = async (...args) => {
                    await new Promise(resolve => setTimeout(resolve, 350));
                    return originalFetch(...args);
                };
            }"""
        )
        self.page.get_by_role("button", name="Rule-based review").click()
        self.page.get_by_label("Paste or write your draft").fill(
            "This is the replacement draft."
        )
        self.page.wait_for_timeout(450)
        self.assertEqual(self.page.locator("#status-pill").inner_text(), "Draft changed")
        self.assertFalse(self.page.locator("#report").is_visible())

    def test_api_failure_shows_recoverable_error(self):
        self.page.route("**/api/review", lambda route: route.abort())
        self.page.get_by_label("Paste or write your draft").fill(
            "A draft that will fail to submit."
        )
        self.page.get_by_role("button", name="Rule-based review").click()
        self.page.get_by_text("Could not review", exact=True).wait_for()
        self.assertTrue(self.page.get_by_text("Something went wrong.", exact=True).is_visible())
        self.assertTrue(self.page.get_by_role("button", name="Rule-based review").is_enabled())

    def test_editor_has_programmatic_label_and_keyboard_submission(self):
        editor = self.page.get_by_label("Paste or write your draft")
        self.assertTrue(editor.is_visible())
        editor.fill("I am passionate about creating useful systems.")
        editor.focus()
        self.page.keyboard.press("Tab")
        self.assertEqual(self.page.evaluate("document.activeElement.id"), "clear")
        self.page.keyboard.press("Tab")
        self.assertEqual(self.page.evaluate("document.activeElement.id"), "review")
        self.page.keyboard.press("Enter")
        self.page.get_by_text("Reviewed", exact=True).wait_for()
        self.assertTrue(self.page.locator("#report").is_visible())


    def test_mobile_layout_has_no_horizontal_overflow_and_usable_controls(self):
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.page.reload(wait_until="networkidle")
        self.assertLessEqual(
            self.page.evaluate("document.documentElement.scrollWidth"),
            self.page.evaluate("window.innerWidth"),
        )
        self.assertEqual(
            self.page.locator(".workspace").evaluate(
                "(node) => getComputedStyle(node).gridTemplateColumns.split(' ').length"
            ),
            1,
        )
        for selector in ("#load-sample", "#clear", "#review"):
            height = self.page.locator(selector).evaluate("(node) => node.getBoundingClientRect().height")
            self.assertGreaterEqual(height, 40, f"{selector} is too small for touch")

    def test_mobile_review_results_remain_readable(self):
        self.page.set_viewport_size({"width": 375, "height": 812})
        self.load_and_review_sample()
        self.assertTrue(self.page.locator("#report").is_visible())
        self.assertLessEqual(
            self.page.evaluate("document.documentElement.scrollWidth"),
            self.page.evaluate("window.innerWidth"),
        )
        self.assertTrue(self.page.get_by_role("button", name="Copy review").is_visible())


    def test_first_visit_guide_and_github_link_are_visible(self):
        self.assertTrue(self.page.get_by_role("heading", name="How to use Plainvoice").is_visible())
        self.assertTrue(self.page.get_by_role("heading", name="Specific beats impressive-sounding.").is_visible())
        self.assertTrue(self.page.get_by_role("button", name="Try the sample").is_visible())
        self.assertEqual(
            self.page.get_by_role("link", name="GitHub ↗", exact=True).get_attribute("href"),
            "https://github.com/parthishere-05/plainvoice",
        )

    def test_top_sample_button_loads_example_into_editor(self):
        self.page.get_by_role("button", name="Try the sample").click()
        self.assertIn("I am passionate about innovation", self.page.get_by_label("Paste or write your draft").input_value())
        self.assertGreater(int(self.page.locator("#word-count").inner_text().split()[0]), 0)

    def test_control_enter_submits_review(self):
        editor = self.page.get_by_label("Paste or write your draft")
        editor.fill("I am passionate about building practical systems.")
        editor.press("Control+Enter")
        self.page.get_by_text("Reviewed", exact=True).wait_for()
        self.assertTrue(self.page.locator("#report").is_visible())


    def test_ai_editor_is_disabled_when_server_has_no_provider_key(self):
        self.assertTrue(self.page.get_by_role("button", name="AI review + edit").is_disabled())
        self.assertIn("not configured", self.page.locator("#ai-config-note").inner_text())

    def test_ai_editor_renders_actionable_result_and_applies_only_on_click(self):
        ai_result = {
            "overall_assessment": "Your draft has a clear point but needs evidence.",
            "priority_actions": ["Replace the broad claim with one real example."],
            "findings": [{
                "severity": "medium",
                "excerpt": "I am a strong problem solver.",
                "issue": "Unsupported self-claim",
                "why_it_matters": "The reader cannot assess the claim.",
                "recommended_action": "Describe one problem you solved.",
                "example_edit": "I traced a timing fault to the interrupt handler.",
            }],
            "revised_draft": "I traced a timing fault to the interrupt handler.",
            "revision_notes": ["Replaced a broad claim with a concrete action."],
            "facts_to_verify": ["Confirm the example reflects your work."],
        }
        self.page.route(
            "**/api/ai-status",
            lambda route: route.fulfill(status=200, content_type="application/json", body='{"configured":true}'),
        )
        self.page.route(
            "**/api/ai-review",
            lambda route: route.fulfill(status=200, content_type="application/json", body=__import__("json").dumps(ai_result)),
        )
        self.page.reload(wait_until="networkidle")
        editor = self.page.get_by_label("Paste or write your draft")
        editor.fill("I am a strong problem solver.")
        self.page.get_by_role("button", name="AI review + edit").click()
        self.page.get_by_text("AI reviewed", exact=True).wait_for()
        self.assertTrue(self.page.get_by_text("Unsupported self-claim", exact=True).is_visible())
        self.assertEqual(editor.input_value(), "I am a strong problem solver.")
        self.page.get_by_role("button", name="Use this version").click()
        self.assertEqual(editor.input_value(), ai_result["revised_draft"])

if __name__ == "__main__":
    unittest.main()
